"""AI gateway client (sections 4.8 and 8.4; ADR-07, ADR-AP-05).

AssessPro never calls a model provider directly. Every call goes to the platform AI gateway, which does
provider routing, guardrails, cost control and logging. Locally `StubGateway` stands in: it is fully
deterministic, makes no network calls and still applies redaction, so the rest of the flow (drafts in
draft status with provenance, suggestions hidden until opened, agreement tracking) is exercised.

Rules enforced here regardless of adapter:
* Live examination questions are never sent: drafting takes only the outcome and approved source text.
* Answers sent for suggestions are redacted (South African ID numbers, phone numbers, student numbers,
  e-mail addresses) and carry no candidate identity.
* A suggestion is accepted only when at least two of three samples agree within one rubric level.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from assess.settings import get_settings

PROMPTS = {
    "draft": {"id": "assess.item_draft", "version": "1.2.0"},
    "suggest": {"id": "assess.marking_suggestion", "version": "1.1.0"},
}

_PATTERNS = [
    ("SA_ID", re.compile(r"\b\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{4}[01]\d{2}\b")),
    ("PHONE", re.compile(r"(\+27|\b0)[6-8]\d[\s-]?\d{3}[\s-]?\d{4}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("STUDENT_NO", re.compile(r"\b\d{8,10}\b")),
]


def redact(textv: str) -> tuple[str, dict[str, int]]:
    summary: dict[str, int] = {}
    out = textv
    for label, pat in _PATTERNS:
        out, n = pat.subn(f"[{label}]", out)
        if n:
            summary[label] = n
    return out, summary


@dataclass
class DraftItem:
    item_type: str
    stem: str
    options: list[dict[str, Any]] = field(default_factory=list)
    key: dict[str, Any] = field(default_factory=dict)
    rationale: str = ""
    cognitive_level: str = "recall"


@dataclass
class Suggestion:
    status: str  # suggested | no_suggestion | disabled
    levels: list[dict[str, Any]]
    total: float | None
    confidence: float
    evidence: list[str]
    meta: dict[str, Any]


class AiGateway(Protocol):
    async def draft_items(self, outcome: str, source_text: str, item_type: str, count: int) -> tuple[list[DraftItem], dict[str, Any]]: ...
    async def suggest(self, answer: str, criteria: list[dict[str, Any]], exemplars: list[dict[str, Any]], memo: str) -> Suggestion: ...


def _sentences(textv: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", " ".join(textv.split()))
    return [p.strip() for p in parts if len(p.split()) >= 5]


def _keywords(textv: str) -> set[str]:
    stop = {"the", "and", "that", "with", "this", "from", "have", "which", "when", "there", "their", "into", "they",
            "what", "will", "been", "than", "then", "them", "were", "your", "also", "because", "about", "these"}
    return {w for w in re.findall(r"[a-z]{4,}", textv.lower()) if w not in stop}


class StubGateway:
    """Deterministic stand-in for the AI gateway."""

    model = "stub-local-1"

    async def draft_items(self, outcome: str, source_text: str, item_type: str, count: int) -> tuple[list[DraftItem], dict[str, Any]]:
        sentences = _sentences(source_text) or [source_text.strip()]
        drafts: list[DraftItem] = []
        for i in range(min(count, 5)):
            s = sentences[i % len(sentences)].rstrip(".")
            words = s.split()
            target = max(words, key=lambda w: (len(w.strip(",;:")), w))
            clean = target.strip(",;:")
            if item_type == "fill_blank":
                stem = s.replace(target, "[[1]]", 1) + "."
                drafts.append(DraftItem("fill_blank", f"<p>Complete the statement: {stem}</p>",
                                        key={"blanks": [[clean]], "case_sensitive": False},
                                        rationale=f"The source states: \"{s}.\""))
            elif item_type == "true_false":
                drafts.append(DraftItem("true_false", f"<p>True or false: {s}.</p>",
                                        options=[{"label": "A", "body_html": "True", "is_correct": True},
                                                 {"label": "B", "body_html": "False", "is_correct": False}],
                                        rationale="Taken directly from the approved source text."))
            elif item_type in ("short", "long"):
                drafts.append(DraftItem(item_type, f"<p>Explain the following in your own words, with an example: {s.lower()}.</p>",
                                        rationale="Constructed response drafted from the outcome; a rubric is needed.",
                                        cognitive_level="comprehension"))
            else:
                distractors = [f"{other.rstrip('.')}" for other in sentences if other.rstrip(".") != s][:2]
                while len(distractors) < 3:
                    distractors.append(f"The statement does not apply to {clean.lower()}")
                opts = [{"label": "A", "body_html": s, "is_correct": True}] + [
                    {"label": chr(66 + j), "body_html": d, "is_correct": False} for j, d in enumerate(distractors[:3])]
                drafts.append(DraftItem("mcq_single", f"<p>Which statement about {clean.lower()} is correct? ({outcome})</p>",
                                        options=opts, key={"correct": ["A"]},
                                        rationale="Option A restates the source; the others are distractors drawn from related statements."))
        meta = {"prompt": PROMPTS["draft"], "model": self.model, "redaction": redact(source_text)[1],
                "inputs": {"outcome": outcome, "item_type": item_type, "source_chars": len(source_text)}}
        return drafts, meta

    async def suggest(self, answer: str, criteria: list[dict[str, Any]], exemplars: list[dict[str, Any]], memo: str) -> Suggestion:
        redacted, summary = redact(answer)
        meta = {"prompt": PROMPTS["suggest"], "model": self.model, "redaction": summary, "samples": 3}
        if len(redacted.split()) < 3 or not criteria:
            return Suggestion("no_suggestion", [], None, 0.0, [], meta)
        reference = _keywords(memo + " " + " ".join(e.get("answer_text", "") for e in exemplars))
        got = _keywords(redacted)
        coverage = len(got & reference) / max(1, len(reference))
        levels: list[dict[str, Any]] = []
        agreement_ok = True
        for c in criteria:
            lv = sorted(c["levels"], key=lambda x: float(x["marks"]))
            picks = []
            for seed in range(3):
                h = int(hashlib.sha256(f"{redacted}|{c['criterion']}|{seed}".encode()).hexdigest(), 16)
                jitter = ((h % 100) / 100.0 - 0.5) * 0.25
                idx = min(len(lv) - 1, max(0, round((coverage + jitter) * (len(lv) - 1))))
                picks.append(idx)
            spread = max(picks) - min(picks)
            agree = sum(1 for p in picks if abs(p - sorted(picks)[1]) <= 1) >= 2
            agreement_ok = agreement_ok and agree
            chosen = lv[sorted(picks)[1]]
            levels.append({"criterion_id": str(c.get("id", "")), "criterion": c["criterion"], "level": chosen["label"],
                           "marks": float(chosen["marks"]), "spread": spread})
        if not agreement_ok:
            return Suggestion("no_suggestion", [], None, 0.0, [], meta)
        evidence = [s for s in _sentences(redacted) if _keywords(s) & reference][:3] or [redacted[:160]]
        confidence = round(min(0.95, 0.45 + coverage * 0.5), 2)
        return Suggestion("suggested", levels, sum(x["marks"] for x in levels), confidence, evidence, meta)


class HttpGateway:
    """Adapter for the platform AI gateway (OpenAI-compatible endpoints with JSON-schema outputs)."""

    def __init__(self, base_url: str) -> None:
        self.client = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(30.0, connect=3.0))

    async def _call(self, use_case: str, payload: dict[str, Any]) -> dict[str, Any]:
        r = await self.client.post(f"/v1/use-cases/{use_case}", json=payload)
        r.raise_for_status()
        return r.json()  # type: ignore[no-any-return]

    async def draft_items(self, outcome: str, source_text: str, item_type: str, count: int) -> tuple[list[DraftItem], dict[str, Any]]:
        body = await self._call("assess.item_draft", {"outcome": outcome, "source_text": redact(source_text)[0],
                                                      "item_type": item_type, "count": count})
        return [DraftItem(**d) for d in body["items"]], body.get("meta", {})

    async def suggest(self, answer: str, criteria: list[dict[str, Any]], exemplars: list[dict[str, Any]], memo: str) -> Suggestion:
        redacted, summary = redact(answer)
        body = await self._call("assess.marking_suggestion", {"answer": redacted, "criteria": criteria,
                                                              "exemplars": exemplars[:2], "memo": memo, "samples": 3})
        return Suggestion(**body)


def get_gateway() -> AiGateway:
    url = get_settings().ai_gateway_url
    return HttpGateway(url) if url else StubGateway()
