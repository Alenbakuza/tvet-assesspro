"""Item bank domain rules (FR-AP-QB, BR-AP-01, section 4.6 item lifecycle).

Pure Python: no framework or database imports.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import nh3

from assess.shared.statemachine import StateMachine

ITEM_TYPES = ("mcq_single", "mcq_multi", "true_false", "matching", "ordering", "numeric", "fill_blank", "short",
              "long", "calculation", "upload")
OBJECTIVE_TYPES = {"mcq_single", "mcq_multi", "true_false", "matching", "ordering", "numeric", "fill_blank"}
OPTION_TYPES = {"mcq_single", "mcq_multi", "true_false", "ordering"}
COGNITIVE_LEVELS = ("recall", "comprehension", "application", "analysis", "evaluation")

ITEM = StateMachine("item", {
    ("draft", "submit"): "in_review",
    ("in_review", "request_changes"): "draft",
    ("in_review", "approve"): "approved",
    ("approved", "use"): "in_use",
    ("in_use", "flag"): "under_review",
    ("approved", "flag"): "under_review",
    ("under_review", "supersede"): "retired",
    ("under_review", "clear"): "in_use",
    ("in_use", "supersede"): "retired",
    ("approved", "supersede"): "retired",
    ("approved", "withdraw"): "retired",
    ("draft", "withdraw"): "retired",
})

# Statuses whose current version is frozen: edits create version n+1 (FR-AP-QB-04, BR-AP-01).
FROZEN = {"approved", "in_use", "under_review", "retired"}

_ALLOWED_TAGS = {"p", "br", "strong", "em", "u", "sub", "sup", "ul", "ol", "li", "table", "thead", "tbody", "tr", "th",
                 "td", "img", "code", "pre", "span", "blockquote", "h3", "h4", "figure", "figcaption", "audio", "source"}
_ALLOWED_ATTRS = {"img": {"src", "alt", "width", "height", "data-decorative"}, "span": {"class", "data-latex"},
                  "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan", "scope"}, "audio": {"controls", "src"},
                  "source": {"src", "type"}, "code": {"class"}}


def sanitise_html(value: str) -> str:
    """Allow-list sanitiser for rich item content (section 9.2)."""
    return nh3.clean(value, tags=_ALLOWED_TAGS, attributes=_ALLOWED_ATTRS, url_schemes={"https", "data"},
                     link_rel=None)


def plain_text(value: str) -> str:
    textv = re.sub(r"<[^>]+>", " ", value)
    return " ".join(html.unescape(textv).split())


def images_missing_alt(stem_html: str) -> int:
    """FR-AP-QB-03: images need alt text unless marked decorative."""
    count = 0
    for tag in re.findall(r"<img\b[^>]*>", stem_html, flags=re.I):
        has_alt = re.search(r'\balt="([^"]+)"', tag)
        decorative = "data-decorative" in tag
        if not has_alt and not decorative:
            count += 1
    return count


@dataclass
class ItemDraft:
    item_type: str
    topic: str
    outcome_code: str | None
    cognitive_level: str
    stem_html: str
    marks: Decimal
    difficulty_est: Decimal | None
    time_est_sec: int | None
    language: str
    keywords: list[str]
    key: dict[str, Any] | None
    options: list[dict[str, Any]]
    explanation: str | None
    rubric_id: str | None


def missing_metadata(d: ItemDraft) -> list[tuple[str, str]]:
    """FR-AP-QB-02: an item cannot be approved (or submitted) with missing metadata."""
    out: list[tuple[str, str]] = []
    if not d.topic.strip():
        out.append(("topic", "Enter the topic."))
    if not d.outcome_code:
        out.append(("outcome_code", "Choose the learning outcome."))
    if d.difficulty_est is None:
        out.append(("difficulty_est", "Estimate the difficulty."))
    if not d.time_est_sec:
        out.append(("time_est_sec", "Estimate the time in seconds."))
    if not d.keywords:
        out.append(("keywords", "Add at least one keyword."))
    if not plain_text(d.stem_html):
        out.append(("stem_html", "Write the question."))
    if images_missing_alt(d.stem_html):
        out.append(("stem_html", "Add alt text to every image, or mark it decorative."))
    if d.item_type in OBJECTIVE_TYPES or d.item_type == "short":
        for f, m in validate_key(d.item_type, d.key, d.options):
            out.append((f, m))
    elif not (d.explanation or "").strip() and not d.rubric_id:
        out.append(("explanation", "Add a memorandum or link a rubric."))
    return out


def validate_key(item_type: str, key: dict[str, Any] | None, options: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Type-specific schema validation of the answer key (FR-AP-QB-01)."""
    errs: list[tuple[str, str]] = []
    key = key or {}
    if item_type in ("mcq_single", "true_false"):
        correct = [o for o in options if o.get("is_correct")]
        if len(options) < 2:
            errs.append(("options", "Add at least two options."))
        if len(correct) != 1:
            errs.append(("options", "Mark exactly one option as correct."))
    elif item_type == "mcq_multi":
        if len(options) < 3:
            errs.append(("options", "Add at least three options."))
        if not any(o.get("is_correct") for o in options):
            errs.append(("options", "Mark at least one option as correct."))
    elif item_type == "ordering":
        if len(options) < 3:
            errs.append(("options", "Add at least three items to order."))
    elif item_type == "matching":
        pairs = key.get("pairs") or []
        if len(pairs) < 2 or any(len(p) != 2 or not str(p[0]).strip() or not str(p[1]).strip() for p in pairs):
            errs.append(("key.pairs", "Add at least two complete pairs."))
    elif item_type == "numeric":
        try:
            Decimal(str(key["value"]))
            if Decimal(str(key.get("tolerance", 0))) < 0:
                raise ValueError
        except (KeyError, ValueError, ArithmeticError):
            errs.append(("key.value", "Enter the correct value and a tolerance of zero or more."))
    elif item_type == "fill_blank":
        blanks = key.get("blanks") or []
        if not blanks or any(not b for b in blanks):
            errs.append(("key.blanks", "Give at least one accepted answer for every blank."))
    elif item_type == "short":
        if not key.get("accepted") and not key.get("manual"):
            errs.append(("key.accepted", "List accepted answers, or mark the item for manual marking."))
    return errs


def content_hash(payload: dict[str, Any]) -> bytes:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).digest()


def is_auto_markable(item_type: str, key: dict[str, Any] | None) -> bool:
    if item_type in OBJECTIVE_TYPES:
        return True
    return item_type == "short" and bool((key or {}).get("accepted")) and not (key or {}).get("manual")


def similarity_warning(score: float, threshold: float) -> bool:
    """FR-AP-QB-07: similarity above the threshold shows a warning with links."""
    return score >= threshold
