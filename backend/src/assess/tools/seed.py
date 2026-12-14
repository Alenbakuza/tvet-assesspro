"""Local demo data. Run: ``python -m assess.tools.seed --reset``.

Reference data (campuses, programmes, subjects, staff, students, enrolments) is written straight into the
core stand-in tables, as the student record service would. Everything after that goes through the real
HTTP API in-process, as the people involved would do it, with the application clock moved to the right
day. So the demo data is also an end-to-end run of every workflow:

* Engineering Science N4: authored, moderated (internal and external), approved, written 24 days ago,
  double marked with a discrepancy, moderated, results released, and one appeal under remark.
* Business English L3: written 8 days ago, marking under way, two near-identical essays flagged by the
  similarity check and an integrity case opened, plus an invigilator incident.
* Mathematics N4: a live session today, with candidates writing, one submitted, one hand raised, one
  offline, one locked, extra time for one candidate and four candidates not yet admitted.
* Computer Practice N4: paper in moderation, new items in review, a session next week, practice tests.

Dates are relative to the day you run it. Re-run with --reset for a fresh live session.
"""
from __future__ import annotations

import argparse
import asyncio
import random
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from assess.settings import get_settings
from assess.shared.auth import issue_dev_token
from assess.shared.clock import SAST, set_clock, utcnow
from assess.tools import content as C

NS = uuid.UUID("0b6f5a52-3e1c-4c55-9d7a-a55e55f00d01")
BASE = "/api/v1/assess"


def sid(name: str) -> uuid.UUID:
    return uuid.uuid5(NS, name)


class SeedError(RuntimeError):
    pass


@dataclass
class Person:
    key: str
    id: uuid.UUID
    kind: str
    roles: list[str] = field(default_factory=list)
    name: str = ""


# ------------------------------------------------------------------------------------------------
# Reference data
# ------------------------------------------------------------------------------------------------
CAMPUSES = [("CEN", "Central Campus"), ("NTH", "Northgate Campus")]
PROGRAMMES = [("ELEC-N4", "N4 Electrical Engineering", "Engineering Studies"),
              ("MGMT-N4", "N4 Management Assistant", "Business Studies")]
SUBJECTS = [  # code, name, level, department, programme, external moderation
    ("MATH-N4", "Mathematics N4", "N4", "Engineering Studies", "ELEC-N4", False),
    ("ESCI-N4", "Engineering Science N4", "N4", "Engineering Studies", "ELEC-N4", True),
    ("BENG-L3", "Business English L3", "NC(V) L3", "Business Studies", "MGMT-N4", False),
    ("COMP-N4", "Computer Practice N4", "N4", "Business Studies", "MGMT-N4", False),
]
ENG = ["MATH-N4", "ESCI-N4"]
BUS = ["BENG-L3", "COMP-N4"]
STAFF = [  # key, name, roles, department, subjects, external expiry
    ("thandi", "Thandiwe Mokoena", ["lecturer", "marker"], "Engineering Studies", ENG, None),
    ("kabelo", "Kabelo Sebola", ["marker", "lecturer"], "Engineering Studies", ENG, None),
    ("pieter", "Pieter van Wyk", ["moderator", "marker"], "Engineering Studies", ENG, None),
    ("nomvula", "Dr Nomvula Dlamini", ["external_moderator"], None, ["ESCI-N4"], datetime(2027, 3, 31, 22, 0, tzinfo=UTC)),
    ("sibusiso", "Sibusiso Ndlovu", ["hod"], "Engineering Studies", ENG, None),
    ("lerato", "Lerato Khumalo", ["exam_officer"], None, [], None),
    ("johan", "Johan Botha", ["invigilator"], None, [], None),
    ("ayanda", "Ayanda Zulu", ["invigilator"], None, [], None),
    ("sipho", "Sipho Mahlangu", ["lecturer", "marker"], "Business Studies", BUS, None),
    ("fatima", "Fatima Patel", ["marker"], "Business Studies", ["BENG-L3"], None),
    ("mpho", "Mpho Radebe", ["moderator"], "Business Studies", BUS, None),
    ("zanele", "Zanele Mabaso", ["hod"], "Business Studies", BUS, None),
    ("grace", "Grace Mthembu", ["accessibility_officer"], None, [], None),
    ("kagiso", "Kagiso Molefe", ["integrity_officer"], None, [], None),
    ("ruan", "Ruan Steyn", ["administrator"], None, [], None),
    ("naledi", "Naledi Sithole", ["analyst"], None, [], None),
    ("busi", "Busisiwe Nkosi", ["information_officer"], None, [], None),
]
N_ENG, N_BUS = 20, 16


def x_rng(i: int) -> random.Random:
    return random.Random(1000 + i)


def _rng_for(i: int) -> random.Random:
    r = random.Random(i)
    r.k = i  # type: ignore[attr-defined]  # content._pick rotates sentence choices by candidate
    return r


def tier_of(i: int) -> int:
    """Quality of a candidate's written answers: 0 weak, 1 fair, 2 strong."""
    return 2 if ability(i) > 0.75 else 1 if ability(i) > 0.5 else 0


def ability(i: int) -> float:
    """Deterministic spread of candidate ability between about 0.3 and 0.95."""
    return 0.3 + ((i * 37) % 23) / 22 * 0.65


class Seed:
    def __init__(self, conn: AsyncConnection, client: httpx.AsyncClient) -> None:
        self.conn, self.c = conn, client
        self.p: dict[str, Person] = {}
        self.students: list[Person] = []
        self.ids: dict[str, Any] = {}
        self.meta: dict[str, dict[str, Any]] = {}  # question_version_id -> content dict
        self.today = utcnow().astimezone(SAST).date()

    # -- plumbing ----------------------------------------------------------------------------------
    async def sql(self, q: str, params: dict[str, Any] | None = None) -> Any:
        return await self.conn.execute(text(q), params or {})

    async def one(self, q: str, params: dict[str, Any] | None = None) -> Any:
        return (await self.sql(q, params)).scalar()

    async def call(self, who: Person | str | None, method: str, path: str, body: Any = None, expect: tuple[int, ...] = (200, 201, 204),
                   raw: bool = False) -> Any:
        h: dict[str, str] = {}
        if isinstance(who, Person):
            h["Authorization"] = f"Bearer {issue_dev_token(who.id, who.kind, who.roles, minutes=600)}"
        elif isinstance(who, str):
            h["Authorization"] = f"Bearer {who}"
        r = await self.c.request(method, BASE + path, json=body, headers=h)
        if r.status_code not in expect:
            name = who.name if isinstance(who, Person) else "exam client"
            raise SeedError(f"{method} {path} as {name} -> {r.status_code}: {r.text[:1500]}")
        if raw:
            return r
        return r.json() if r.content else None

    def day(self, days_ago: int, hh: int = 9, mm: int = 0, weekday: bool = True) -> datetime:
        d = self.today - timedelta(days=days_ago)
        while weekday and d.weekday() >= 5:
            d -= timedelta(days=1)
        return datetime.combine(d, time(hh, mm), tzinfo=SAST).astimezone(UTC)

    @staticmethod
    def at(t: datetime) -> None:
        set_clock(t)

    # -- 1. reference data -------------------------------------------------------------------------
    async def reference(self) -> None:
        for code, name in CAMPUSES:
            await self.sql("INSERT INTO core.campus (id, code, name) VALUES (:i, :c, :n)", {"i": sid(code), "c": code, "n": name})
        for code, name, dept in PROGRAMMES:
            await self.sql("INSERT INTO core.programme (id, code, name, department) VALUES (:i, :c, :n, :d)",
                           {"i": sid(code), "c": code, "n": name, "d": dept})
        for code, name, level, dept, prog, ext in SUBJECTS:
            await self.sql("INSERT INTO core.subject (id, code, name, level, department, programme_id, requires_external_moderation) "
                           "VALUES (:i, :c, :n, :l, :d, :p, :e)",
                           {"i": sid(code), "c": code, "n": name, "l": level, "d": dept, "p": sid(prog), "e": ext})
        start = self.today - timedelta(days=150)
        await self.sql("INSERT INTO core.academic_period (id, name, starts_on, ends_on) VALUES (:i, :n, :s, :e)",
                       {"i": sid("period"), "n": f"{self.today.year} Semester 2", "s": start, "e": self.today + timedelta(days=25)})
        for n, (key, sname, roles, sdept, subs, expires) in enumerate(STAFF, start=1):
            name = str(sname)
            email = name.lower().replace("dr ", "").replace(" ", ".") + "@college.example"
            await self.sql(
                "INSERT INTO core.staff (id, staff_no, full_name, email, roles, campus_ids, department, subject_ids, access_expires_at) "
                "VALUES (:i, :no, :n, :e, :r, :c, :d, :s, :x)",
                {"i": sid(f"staff:{key}"), "no": f"ST{1000 + n}", "n": name, "e": email, "r": roles,
                 "c": [sid("CEN"), sid("NTH")], "d": sdept, "s": [sid(s) for s in subs], "x": expires})
            self.p[key] = Person(key, sid(f"staff:{key}"), "staff", roles, name)
        for i in range(N_ENG + N_BUS):
            eng = i < N_ENG
            first, last = C.FIRST_NAMES[i], C.LAST_NAMES[(i * 7) % len(C.LAST_NAMES)]
            pid = sid(f"student:{i}")
            await self.sql(
                "INSERT INTO core.student (id, student_no, first_name, last_name, campus_id, programme_id, mobile_e164) "
                "VALUES (:i, :no, :f, :l, :c, :p, :m)",
                {"i": pid, "no": f"2025{10001 + i * 3:05d}", "f": first, "l": last, "c": sid("CEN" if i % 3 else "NTH"),
                 "p": sid("ELEC-N4" if eng else "MGMT-N4"), "m": f"+2772{5550000 + i:07d}"})
            for code in (ENG if eng else BUS):
                await self.sql("INSERT INTO core.enrolment (student_id, subject_id, period_id) VALUES (:s, :j, :p)",
                               {"s": pid, "j": sid(code), "p": sid("period")})
            self.students.append(Person(f"s{i}", pid, "student", ["student"], f"{first} {last}"))

    # -- 2. administration -------------------------------------------------------------------------
    async def admin(self) -> None:
        ruan = self.p["ruan"]
        self.at(self.day(70))
        gs = await self.call(ruan, "POST", "/admin/grade-scales", {
            "name": "NATED N4 symbols", "effective_from": str(date(self.today.year, 1, 1)), "pass_pct": 50,
            "pass_symbols": ["7", "6", "5", "4"],
            "boundaries": [{"min": 80, "symbol": "7", "label": "Outstanding"}, {"min": 70, "symbol": "6", "label": "Meritorious"},
                           {"min": 60, "symbol": "5", "label": "Substantial"}, {"min": 50, "symbol": "4", "label": "Adequate"},
                           {"min": 40, "symbol": "3", "label": "Moderate"}, {"min": 30, "symbol": "2", "label": "Elementary"},
                           {"min": 0, "symbol": "1", "label": "Not achieved"}]})
        self.ids["grade_scale"] = gs["id"]
        venues = {}
        for key, campus, name, kind, cap, ws in [("labA", "CEN", "Computer Lab A", "computer_lab", 30, 30),
                                                 ("labB", "NTH", "Computer Lab B", "computer_lab", 24, 24),
                                                 ("hall", "CEN", "Main Hall", "hall", 120, 0)]:
            v = await self.call(ruan, "POST", "/admin/venues", {"campus_id": str(sid(campus)), "name": name, "kind": kind,
                                                                 "capacity": cap, "accessible": key != "labB", "layout_cols": 6})
            venues[key] = v["id"]
            if ws:
                await self.call(ruan, "POST", f"/admin/venues/{v['id']}/workstations", {"count": ws, "prefix": "A" if key == "labA" else "B"})
        self.ids["venues"] = venues
        seb = await self.call(ruan, "POST", "/admin/seb-configs", {"name": "Lab exam (calculator allowed)", "settings": {
            "allowQuit": False, "allowSpellChecking": False, "enableClipboard": False, "browserViewMode": 1, "allowedTools": ["calculator"]}})
        self.ids["seb"] = seb["id"]
        y = self.today.year
        for name, kind, s, e in [("November examinations", "exam_window", self.today - timedelta(days=30), self.today + timedelta(days=10)),
                                 ("Marking period", "marking", self.today - timedelta(days=22), self.today + timedelta(days=14)),
                                 ("Results release", "results_release", self.today + timedelta(days=15), self.today + timedelta(days=16)),
                                 ("Supplementary examinations", "supplementary", date(y + 1, 1, 19), date(y + 1, 1, 30))]:
            await self.call(ruan, "POST", "/admin/calendar", {"name": name, "kind": kind, "period_id": str(sid("period")),
                                                               "starts_on": str(s), "ends_on": str(e)})

    # -- 3. items ----------------------------------------------------------------------------------
    async def rubric(self, author: Person, subject: str, kind: str) -> str:
        spec = C.RUBRICS[kind]
        key = f"rubric:{subject}:{kind}"
        if key in self.ids:
            return str(self.ids[key])
        r = await self.call(author, "POST", "/rubrics", {
            "name": f"{spec['name']} · {subject}", "subject_id": str(sid(subject)), "kind": "analytic",
            "criteria": [{"criterion": c, "levels": [{"label": lbl, "marks": mk} for lbl, mk in levels]} for c, levels in spec["criteria"]]})
        self.ids[key] = r["id"]
        return str(r["id"])

    async def item(self, author: Person, subject: str, spec: dict[str, Any]) -> tuple[str, str]:
        body = {k: v for k, v in spec.items() if not k.startswith("_")}
        body["subject_id"] = str(sid(subject))
        if spec.get("_rubric"):
            rk = "writing" if spec["_rubric"].startswith("writing") else spec["_rubric"]
            body["rubric_id"] = await self.rubric(author, subject, rk)
        r = await self.call(author, "POST", "/items", body)
        qid = r["id"]
        vid = str(await self.one("SELECT current_version_id FROM assess.question WHERE id = :q", {"q": qid}))
        self.meta[vid] = spec
        return qid, vid

    async def author_bank(self, subject: str, items: list[dict[str, Any]], author: Person, approver: Person) -> list[str]:
        vids = []
        for spec in items:
            qid, vid = await self.item(author, subject, spec)
            await self.call(author, "POST", f"/items/{qid}/submit")
            await self.call(approver, "POST", f"/items/{qid}/review", {"decision": "approved", "comment": "Clear, aligned to the outcome."})
            vids.append(vid)
        return vids

    async def items(self) -> None:
        self.at(self.day(65, 10))
        t, s = self.p["thandi"], self.p["sipho"]
        self.ids["vids"] = {
            "MATH-N4": await self.author_bank("MATH-N4", C.MATHS, t, self.p["pieter"]),
            "ESCI-N4": await self.author_bank("ESCI-N4", C.ENGSCI, t, self.p["pieter"]),
            "BENG-L3": await self.author_bank("BENG-L3", C.BUSENG, s, self.p["mpho"]),
            "COMP-N4": await self.author_bank("COMP-N4", C.COMPRAC, s, self.p["mpho"]),
        }
        self.at(self.day(2, 11))
        # Work in progress for the author console: drafts and items waiting for review.
        extra_math = C.mcq("If f(x) = 2x² then f(−3) equals:", "18", "−18", "12", "36", topic="Functions and graphs", lo="MATH-N4-LO2",
                           kw="function notation")
        qid, _ = await self.item(t, "MATH-N4", extra_math)
        await self.call(t, "POST", f"/items/{qid}/submit")
        draft = C.numeric("A wheel of diameter 0.6 m turns at 300 r/min. Calculate the linear speed of a point on the rim in m/s.",
                          9.42, 0.01, unit="m/s", topic="Kinematics", lo="ES-N4-LO1", kw="angular velocity", expl="v = πDN/60 = 9.42 m/s",
                          wrong=3)
        await self.item(t, "ESCI-N4", draft)
        for spec in [C.mcq("Which chart type is best for showing parts of a whole?", "Pie chart", "Line chart", "Scatter chart",
                           "Area chart", topic="Spreadsheets", lo="CP-N4-LO3", kw="charts"),
                     C.tf("A PDF file can be edited as easily as a word-processing document.", False, topic="Operating systems",
                          lo="CP-N4-LO1", kw="file types"),
                     C.mcq("What does VLOOKUP return?", "A value from a column in the same row as the match", "The row number of a match",
                           "The largest value in a range", "A chart of the lookup range", topic="Spreadsheets", lo="CP-N4-LO3",
                           level="comprehension", kw="VLOOKUP")]:
            qid, _ = await self.item(s, "COMP-N4", spec)
            await self.call(s, "POST", f"/items/{qid}/submit")

    # -- 4. assessments and papers -----------------------------------------------------------------
    async def assessment(self, subject: str, name: str, total: int, duration: int, exam_on: date, author: Person) -> str:
        hod = self.p["sibusiso" if subject in ENG else "zanele"]
        a = await self.call(hod, "POST", "/assessments", {
            "subject_id": str(sid(subject)), "period_id": str(sid("period")), "name": name, "kind": "exam",
            "delivery": "computer_lab", "weight_pct": 60, "total_marks": total, "duration_min": duration, "pass_mark_pct": 50,
            "exam_on": str(exam_on), "grade_scale_id": self.ids["grade_scale"],
            "ai_suggestions_enabled": subject in ("BENG-L3", "ESCI-N4"),
            "config": {"permitted_tools": ["calculator_scientific"] if subject in ENG else [], "allow_paste": False,
                       "show_script_view": True, "appeal_fee": 0}})
        aid = str(a["id"])
        topics: dict[str, Decimal] = {}
        for vid in self.ids["vids"][subject]:
            spec = self.meta[vid]
            topics[spec["topic"]] = topics.get(spec["topic"], Decimal(0)) + Decimal(str(spec["marks"]))
        await self.call(author, "PUT", f"/assessments/{aid}/blueprint",
                        {"rules": [{"dimension": "topic", "value": k, "target_marks": float(v)} for k, v in topics.items()],
                         "tolerance_pct": 5, "exclusion_years": 2})
        res = await self.call(author, "POST", f"/assessments/{aid}/papers/assemble", {"form_code": "A", "seed": 7})
        pid = res["paper_id"]
        objective = {"mcq_single", "mcq_multi", "true_false", "matching", "ordering", "numeric", "fill_blank"}
        vids = sorted(self.ids["vids"][subject], key=lambda v: self.meta[v]["item_type"] not in objective)
        await self.call(author, "PUT", f"/papers/{pid}/items", {"items": [
            {"question_version_id": v, "section": "Section A: Objective" if self.meta[v]["item_type"] in objective else "Section B: Written"}
            for v in vids], "permitted_tools": ["calculator_scientific"] if subject in ENG else []})
        self.ids[f"assessment:{subject}"], self.ids[f"paper:{subject}"] = aid, pid
        return aid

    async def reviews_for(self, paper_id: str) -> list[tuple[str, uuid.UUID]]:
        rows = (await self.sql(
            "SELECT r.id, r.moderator_id FROM assess.moderation_review r JOIN assess.paper p ON p.current_version_id = r.target_id "
            "WHERE p.id = :p AND r.status <> 'completed' ORDER BY r.is_external", {"p": paper_id})).all()
        return [(str(r[0]), r[1]) for r in rows]

    def by_id(self, pid: uuid.UUID) -> Person:
        return next(p for p in self.p.values() if p.id == pid)

    async def moderate_paper(self, subject: str, author: Person, hod: Person, finish: bool = True) -> None:
        pid = self.ids[f"paper:{subject}"]
        await self.call(author, "POST", f"/papers/{pid}/submit-moderation", {"tolerance_reason": None})
        answers = [{"check_code": c, "answer": "yes"} for c in ("alignment", "level", "clarity", "fairness", "memo", "marks")]
        for rid, mod in await self.reviews_for(pid):
            who = self.by_id(mod)
            if not finish:
                await self.call(who, "PUT", f"/moderation-reviews/{rid}", {
                    "answers": answers[:3], "comments": [{"item_ref": "Q11", "comment": "Check that the ordering steps match the "
                                                                                        "2021 ribbon layout."}]})
                return
            await self.call(who, "PUT", f"/moderation-reviews/{rid}", {
                "answers": answers, "summary": "Well balanced paper. Memo is complete.", "decision": "approved",
                "comments": [{"item_ref": "Q3", "comment": "Consider a diagram for the vector question in a later version."}]})
        await self.call(hod, "POST", f"/papers/{pid}/approve", {"decision": "approved", "comment": "Approved for the November sitting."})

    # -- 5. sessions -------------------------------------------------------------------------------
    async def session(self, subject: str, venue: str, starts: datetime, chief: Person, inv: Person) -> str:
        lerato = self.p["lerato"]
        aid = self.ids[f"assessment:{subject}"]
        es = await self.call(lerato, "POST", "/sessions", {
            "assessment_id": aid, "venue_id": self.ids["venues"][venue], "starts_at": starts.isoformat(),
            "seb_config_id": self.ids["seb"], "invigilator_ids": [str(inv.id)], "chief_invigilator_id": str(chief.id)})
        es_id = str(es["id"])
        await self.call(lerato, "POST", f"/sessions/{es_id}/entries/import", {"apply_all": True})
        self.ids[f"session:{subject}"] = es_id
        return es_id

    async def candidates(self, es_id: str) -> list[dict[str, Any]]:
        rows = (await self.sql("SELECT sc.id, sc.student_id, sc.seat_no FROM assess.session_candidate sc WHERE sc.session_id = :s "
                               "ORDER BY sc.seat_no NULLS LAST, sc.candidate_code", {"s": es_id})).mappings().all()
        return [dict(r) for r in rows]

    async def paper_items(self, es_id: str) -> list[dict[str, Any]]:
        rows = (await self.sql(
            "SELECT pi.id, pi.position, pi.marks, q.item_type, v.id AS vid, v.key, v.rubric_id, "
            "(SELECT json_agg(json_build_object('label', o.label, 'is_correct', o.is_correct, 'position', o.position) ORDER BY o.position) "
            " FROM assess.question_option o WHERE o.version_id = v.id) AS options "
            "FROM assess.exam_session es JOIN assess.paper_item pi ON pi.paper_version_id = es.paper_version_id "
            "JOIN assess.question_version v ON v.id = pi.question_version_id JOIN assess.question q ON q.id = v.question_id "
            "WHERE es.id = :s ORDER BY pi.position", {"s": es_id})).mappings().all()
        return [dict(r) for r in rows]

    def answer(self, it: dict[str, Any], i: int, rng: random.Random, shared_essay: bool = False) -> Any:
        spec = self.meta[str(it["vid"])]
        right = rng.random() < ability(i)
        t = it["item_type"]
        opts = it["options"] or []
        if t in ("mcq_single", "true_false"):
            correct = [o["label"] for o in opts if o["is_correct"]]
            wrong = [o["label"] for o in opts if not o["is_correct"]]
            return {"selected": correct if right or not wrong else [rng.choice(wrong)]}
        if t == "ordering":
            order = [o["label"] for o in sorted(opts, key=lambda o: o["position"])]
            if not right:
                k = rng.randrange(len(order) - 1)
                order[k], order[k + 1] = order[k + 1], order[k]
            return {"order": order}
        if t == "matching":
            pairs = dict(spec["key"]["pairs"])
            if not right:
                ks = list(pairs)
                pairs[ks[0]], pairs[ks[1]] = pairs[ks[1]], pairs[ks[0]]
            return {"pairs": pairs}
        if t == "numeric":
            unit = (spec["key"].get("units") or [None])[0]
            v = spec["key"]["value"] if right else spec["_wrong"]
            return {"value": str(v), **({"unit": unit} if unit else {})}
        if t == "fill_blank":
            blanks = [b[0] for b in spec["key"]["blanks"]]
            if not right:
                blanks[-1] = "numerator"
            return {"blanks": blanks}
        if t == "short":
            return {"text": spec["_right"] if right else spec["_wrong"]}
        tier = tier_of(i)
        kind = spec["_rubric"]
        if kind == "writing":
            email = "email" in spec["stem_html"]
            if shared_essay and email:
                return {"html": C.SHARED_ESSAY}
            name = self.students[i].name
            return {"html": (C.compose_email if email else C.compose_complaint)(_rng_for(i), tier, name)}
        return {"html": C.ANSWERS[kind][tier]}

    async def sit(self, es_id: str, cand: dict[str, Any], i: int, items: list[dict[str, Any]], inv: Person, arrive: datetime,
                  key_at: datetime, submit_at: datetime | None, shared_essay: bool = False, answer_upto: int | None = None) -> str:
        from assess.modules.exam import service as exam_service

        self.at(arrive)
        admit = await self.call(inv, "POST", f"/sessions/{es_id}/candidates/{cand['id']}/present",
                                {"method": "qr" if i % 2 else "search", "identity_checked": True})
        self.at(arrive + timedelta(minutes=1))
        exam_service.reset_rate_limits()
        client_id = str(uuid.uuid5(NS, f"client:{es_id}:{i}"))
        tok = await self.call(None, "POST", "/exam/auth/token", {"token": admit["token"], "client_id": client_id})
        et, aid = tok["exam_token"], tok["attempt_id"]
        self.at(key_at)
        await self.call(et, "POST", f"/exam/attempts/{aid}/key")
        rng = x_rng(i)
        chosen = items if answer_upto is None else items[:answer_upto]
        mid = key_at + (((submit_at or key_at + timedelta(minutes=30)) - key_at) / 2)
        self.at(mid)
        await self.call(et, "PUT", f"/exam/attempts/{aid}/responses", {"responses": [
            {"paper_item_id": str(it["id"]), "revision": 1, "answer": self.answer(it, i, rng, shared_essay),
             "flagged": rng.random() < 0.08, "time_spent_sec": 40 + rng.randrange(300)} for it in chosen]})
        await self.call(et, "POST", f"/exam/attempts/{aid}/heartbeat", {"client_time": mid.isoformat(), "online": True, "fullscreen": True})
        if submit_at:
            self.at(submit_at)
            await self.call(et, "POST", f"/exam/attempts/{aid}/submit", {"confirm": True})
        self.ids.setdefault("exam_tokens", {})[aid] = et
        return str(aid)

    async def write_past_exam(self, subject: str, es_id: str, students: list[int], absent: set[int], inv: Person, chief: Person,
                              start: datetime, duration: int, shared: set[int] | None = None) -> dict[int, str]:
        lerato = self.p["lerato"]
        self.at(start - timedelta(days=1, hours=2))
        await self.call(lerato, "POST", f"/sessions/{es_id}/release", {})
        self.at(start - timedelta(minutes=30))
        await self.call(chief, "POST", f"/sessions/{es_id}/open")
        cands = {str(c["student_id"]): c for c in await self.candidates(es_id)}
        items = await self.paper_items(es_id)
        attempts: dict[int, str] = {}
        order = [i for i in students if i not in absent]
        # Everyone is admitted before the start; the session starts; then they write and submit.
        admits = []
        for n, i in enumerate(order):
            admits.append((i, start - timedelta(minutes=25) + timedelta(seconds=40 * n)))
        self.at(start)
        await self.call(chief, "POST", f"/sessions/{es_id}/start")
        for i, arrive in admits:
            c = cands[str(sid(f"student:{i}"))]
            # Admission happens before the start, so record it on the timeline by moving the clock back.
            submit = start + timedelta(minutes=int(duration * (0.6 + 0.35 * x_rng(i).random())))
            attempts[i] = await self.sit(es_id, c, i, items, inv, arrive if arrive < start else start, start + timedelta(minutes=2),
                                         submit, shared_essay=bool(shared and i in shared))
        self.at(start + timedelta(minutes=duration + 20))
        await self.call(chief, "POST", f"/sessions/{es_id}/close")
        return attempts

    # -- 6. marking --------------------------------------------------------------------------------
    async def rubric_levels(self, rubric_id: str, tier: int, bump: int = 0) -> tuple[list[dict[str, Any]], Decimal]:
        crit = (await self.sql("SELECT id, levels FROM assess.rubric_criterion WHERE rubric_id = :r ORDER BY position",
                               {"r": rubric_id})).all()
        out, total = [], Decimal(0)
        for n, (cid, levels) in enumerate(crit):
            idx = {0: 1, 1: len(levels) - 2, 2: len(levels) - 1}[tier]
            if n == 0:
                idx = max(0, min(len(levels) - 1, idx + bump))
            lv = levels[idx]
            out.append({"criterion_id": str(cid), "level": lv["label"], "marks": lv["marks"]})
            total += Decimal(str(lv["marks"]))
        return out, total

    async def mark_script(self, ma_id: str, marker: Person, attempt_id: str, complete: bool = True, bump: int = 0) -> None:
        student = await self.one("SELECT sc.student_id FROM assess.attempt at JOIN assess.session_candidate sc "
                                 "ON sc.id = at.session_candidate_id WHERE at.id = :a", {"a": attempt_id})
        index = {sid(f"student:{i}"): i for i in range(N_ENG + N_BUS)}
        rows = (await self.sql(
            "SELECT pi.id, q.item_type, v.rubric_id, r.answer FROM assess.attempt at "
            "JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id JOIN assess.exam_session es ON es.id = sc.session_id "
            "JOIN assess.paper_item pi ON pi.paper_version_id = es.paper_version_id JOIN assess.question_version v ON v.id = pi.question_version_id "
            "JOIN assess.question q ON q.id = v.question_id LEFT JOIN assess.response r ON r.attempt_id = at.id AND r.paper_item_id = pi.id "
            "WHERE at.id = :a AND q.item_type IN ('long', 'calculation', 'upload') ORDER BY pi.position", {"a": attempt_id})).all()
        marks = []
        for pid, _t, rubric_id, ans in rows:
            html = (ans or {}).get("html", "") if isinstance(ans, dict) else ""
            tier = tier_of(index[student]) if html else 0
            levels, total = await self.rubric_levels(str(rubric_id), tier, bump)
            marks.append({"paper_item_id": str(pid), "marks": str(total), "rubric_levels": levels,
                          "comment": ["Revise the key points and structure your answer.", "Good attempt; add more detail.",
                                      "Excellent, complete answer."][tier]})
        if marks:
            await self.call(marker, "PUT", f"/marking/assignments/{ma_id}/marks", {"marks": marks})
        if complete:
            await self.call(marker, "POST", f"/marking/assignments/{ma_id}/complete")

    async def assignments(self, aid: str, role: str = "first") -> list[tuple[str, uuid.UUID, str]]:
        rows = (await self.sql(
            "SELECT ma.id, ma.marker_id, ma.attempt_id FROM assess.marking_assignment ma JOIN assess.marking_batch b ON b.id = ma.batch_id "
            "WHERE b.assessment_id = :a AND ma.role = :r ORDER BY ma.attempt_id", {"a": aid, "r": role})).all()
        return [(str(r[0]), r[1], str(r[2])) for r in rows]

    # -- flows -------------------------------------------------------------------------------------
    async def engineering_science(self) -> None:
        t, hod, kabelo, pieter = self.p["thandi"], self.p["sibusiso"], self.p["kabelo"], self.p["pieter"]
        start = self.day(24, 9)
        self.at(self.day(45, 10))
        aid = await self.assessment("ESCI-N4", "Engineering Science N4 · November examination", 50, 90, start.astimezone(SAST).date(), t)
        self.at(self.day(42, 14))
        await self.moderate_paper("ESCI-N4", t, hod)
        self.at(self.day(35, 11))
        es = await self.session("ESCI-N4", "labA", start, self.p["johan"], self.p["ayanda"])
        att = await self.write_past_exam("ESCI-N4", es, list(range(N_ENG)), {19}, self.p["ayanda"], self.p["johan"], start, 90)
        self.ids["esci_attempts"] = att
        # Marking: two markers, a 20 percent second-marking sample.
        self.at(self.day(21, 8))
        b = await self.call(hod, "POST", f"/assessments/{aid}/marking-batches",
                            {"name": "ESCI N4 November", "marker_ids": [str(t.id), str(kabelo.id)], "second_marking_pct": 20, "seed": 4242})
        self.ids["esci_batch"] = b["id"]
        self.at(self.day(19, 10))
        for ma, marker, attempt in await self.assignments(aid, "first"):
            await self.mark_script(ma, self.by_id(marker), attempt)
        seconds = await self.assignments(aid, "second")
        self.at(self.day(18, 10))
        for n, (ma, marker, attempt) in enumerate(seconds):
            await self.mark_script(ma, self.by_id(marker), attempt, bump=-2 if n == 0 else 0)
        disc = (await self.sql("SELECT id FROM assess.discrepancy WHERE batch_id = :b AND status = 'open'", {"b": b["id"]})).scalars().all()
        self.at(self.day(17, 9))
        for d_id in disc:
            await self.call(hod, "POST", f"/discrepancies/{d_id}/resolve",
                            {"use": "first", "note": "First marker applied the rubric correctly; the sketch earns the marks."})
        self.at(self.day(16, 9))
        s = await self.call(hod, "POST", f"/marking-batches/{b['id']}/moderation-sample", {"moderator_id": str(pieter.id)})
        rid = s["review_id"]
        self.at(self.day(13, 11))
        samples = (await self.sql("SELECT id, attempt_id FROM assess.moderation_sample WHERE review_id = :r", {"r": rid})).all()
        for n, (sample_id, attempt) in enumerate(samples):
            total = await script_total(self, attempt)
            await self.call(pieter, "PUT", f"/moderation-reviews/{rid}/samples/{sample_id}",
                            {"moderator_mark": float(total + (Decimal(1) if n == 1 else 0))})
        await self.call(pieter, "PUT", f"/moderation-reviews/{rid}", {
            "answers": [{"check_code": "memo_applied", "answer": "yes"}, {"check_code": "totals", "answer": "yes"},
                        {"check_code": "feedback", "answer": "yes", "comment": "Comments are short but useful."}],
            "summary": "Marking is consistent with the memo. One script is a mark low but within tolerance.", "decision": "approved"})
        # Results: computed, approved by the head of department then the exam officer, released.
        self.at(self.day(7, 9))
        res = await self.call(self.p["lerato"], "POST", f"/assessments/{aid}/results/compute", {"dry_run": False})
        await self.call(hod, "POST", f"/result-batches/{res['batch_id']}/approve")
        self.at(self.day(6, 10))
        await self.call(self.p["lerato"], "POST", f"/result-batches/{res['batch_id']}/approve")
        await self.call(self.p["lerato"], "POST", f"/result-batches/{res['batch_id']}/release")
        # An appeal from the candidate closest to the pass mark, now with a re-marker.
        self.at(self.day(3, 15))
        row = (await self.sql("SELECT id, student_id FROM assess.result WHERE assessment_id = :a AND percentage < 50 "
                              "ORDER BY percentage DESC LIMIT 1", {"a": aid})).first()
        if row:
            st = next(p for p in self.students if p.id == row[1])
            ap = await self.call(st, "POST", "/me/appeals", {"result_id": str(row[0]), "kind": "appeal", "reason": (
                "I believe my answer to the thermostat question deserved more marks. I explained the bending of the strip and how "
                "the contacts open, and I labelled the sketch.")})
            self.at(self.day(2, 9))
            await self.call(self.p["lerato"], "POST", f"/appeals/{ap['id']}/triage", {"accept": True, "reason": "Within the window."})
            await self.call(hod, "POST", f"/appeals/{ap['id']}/assign-remark", {"marker_id": str(pieter.id)})

    async def business_english(self) -> None:
        s, zanele, fatima, kagiso = self.p["sipho"], self.p["zanele"], self.p["fatima"], self.p["kagiso"]
        start = self.day(8, 9)
        self.at(self.day(30, 10))
        aid = await self.assessment("BENG-L3", "Business English L3 · November examination", 40, 90, start.astimezone(SAST).date(), s)
        self.at(self.day(28, 10))
        await self.moderate_paper("BENG-L3", s, zanele)
        self.at(self.day(20, 10))
        es = await self.session("BENG-L3", "labB", start, self.p["ayanda"], self.p["johan"])
        bus = list(range(N_ENG, N_ENG + N_BUS))
        att = await self.write_past_exam("BENG-L3", es, bus, set(), self.p["johan"], self.p["ayanda"], start, 90,
                                         shared={N_ENG + 4, N_ENG + 11})
        # An incident logged during the sitting.
        cand = next(c for c in await self.candidates(es) if c["student_id"] == sid(f"student:{N_ENG + 7}"))
        self.at(start + timedelta(minutes=40))
        await self.call(self.p["johan"], "POST", f"/sessions/{es}/incidents", {
            "category": "misconduct", "session_candidate_id": str(cand["id"]),
            "description": "Cell phone seen on the candidate's lap at 09:40. Phone removed and placed at the front; candidate continued."})
        # Marking under way.
        self.at(self.day(6, 8))
        await self.call(zanele, "POST", f"/assessments/{aid}/marking-batches",
                            {"name": "BENG L3 November", "marker_ids": [str(s.id), str(fatima.id)], "second_marking_pct": 0, "seed": 99})
        self.at(self.day(4, 10))
        for n, (ma, marker, attempt) in enumerate(await self.assignments(aid, "first")):
            if n < 9:
                await self.mark_script(ma, self.by_id(marker), attempt)
            elif n < 11:
                await self.mark_script(ma, self.by_id(marker), attempt, complete=False)
        # Similarity check and an integrity case for the two near-identical emails.
        self.at(self.day(3, 11))
        await self.call(kagiso, "POST", "/similarity/checks", {"assessment_id": aid})
        row = (await self.sql(
            "SELECT r.id, r.attempt_id, sc.student_id FROM assess.similarity_report r JOIN assess.attempt at ON at.id = r.attempt_id "
            "JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id WHERE r.assessment_id = :a "
            "ORDER BY r.score_pct DESC LIMIT 1", {"a": aid})).first()
        if row:
            rep, st = row[0], row[2]
            case = await self.call(kagiso, "POST", "/integrity/cases", {
                "source": "similarity", "title": "Near-identical leave request emails", "similarity_report_id": str(rep),
                "student_id": str(st), "attempt_id": str(row[1]), "assessment_id": aid, "marks_hold": True,
                "summary": "Two candidates in Computer Lab B submitted almost the same email for question 6."})
            self.at(self.day(2, 14))
            await self.call(kagiso, "PUT", f"/integrity/cases/{case['id']}", {
                "status": "investigating", "statement": "Seats B05 and B12 are not adjacent; checking whether the text was "
                                                        "memorised from a shared study guide.", "party": "officer"})
        await self.call(kagiso, "POST", "/integrity/anomalies/score", {})
        self.ids["beng_attempts"] = att

    async def mathematics_live(self) -> None:
        t, hod, grace = self.p["thandi"], self.p["sibusiso"], self.p["grace"]
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        start = now - timedelta(minutes=40)
        self.at(self.day(40, 10))
        await self.assessment("MATH-N4", "Mathematics N4 · November examination", 60, 120, start.astimezone(SAST).date(), t)
        self.at(self.day(38, 10))
        await self.moderate_paper("MATH-N4", t, hod)
        # Accommodations before entries, so they apply to the session.
        self.at(self.day(33, 9))
        await self.call(grace, "POST", "/accommodations", {"student_id": str(sid("student:3")), "kind": "extra_time", "value": {"pct": 25},
                                                           "valid_from": str(self.today - timedelta(days=60)),
                                                           "valid_to": str(self.today + timedelta(days=300)),
                                                           "notes": "Dyslexia assessment by the college psychologist, 2025."})
        await self.call(grace, "POST", "/accommodations", {"student_id": str(sid("student:7")), "kind": "large_font", "value": {"scale": 1.5},
                                                           "valid_from": str(self.today - timedelta(days=60)),
                                                           "notes": "Low vision; optometrist letter on file."})
        self.at(self.day(5, 13))
        await self.call(self.students[12], "POST", "/me/accommodation-requests", {
            "kind": "reader", "notes": "I have a reading difficulty and was given a reader at school for my matric exams.",
            "valid_from": str(self.today + timedelta(days=1))})
        self.at(self.day(25, 11))
        es = await self.session("MATH-N4", "labA", start, self.p["johan"], self.p["ayanda"])
        self.at(start - timedelta(days=1))
        await self.call(self.p["lerato"], "POST", f"/sessions/{es}/release", {})
        chief, inv = self.p["johan"], self.p["ayanda"]
        self.at(start - timedelta(minutes=30))
        await self.call(chief, "POST", f"/sessions/{es}/open")
        cands = {str(c["student_id"]): c for c in await self.candidates(es)}
        items = await self.paper_items(es)
        waiting = {16, 17, 18, 19}
        writing = [i for i in range(N_ENG) if i not in waiting]
        tokens = {}
        self.at(start)
        await self.call(chief, "POST", f"/sessions/{es}/start")
        for n, i in enumerate(writing):
            arrive = start - timedelta(minutes=20) + timedelta(seconds=45 * n)
            submit = start + timedelta(minutes=36) if i == 9 else None
            upto = len(items) if i == 9 else 4 + (i % 7)
            aid = await self.sit(es, cands[str(sid(f"student:{i}"))], i, items, inv, min(arrive, start), start + timedelta(minutes=2),
                                 submit, answer_upto=upto)
            tokens[i] = aid
        et = self.ids["exam_tokens"]
        # Hand raised, a locked attempt, one candidate offline (no contact for ten minutes).
        self.at(now - timedelta(minutes=6))
        await self.call(et[tokens[5]], "POST", f"/exam/attempts/{tokens[5]}/hand", {})
        self.at(now - timedelta(minutes=12))
        await self.call(et[tokens[11]], "POST", f"/exam/attempts/{tokens[11]}/events", {"events": [
            {"event": "fullscreen_exit", "at": (now - timedelta(minutes=12)).isoformat()}]})
        await self.call(inv, "POST", f"/sessions/{es}/attempts/{tokens[11]}/lock",
                        {"reason": "Left full screen; checking the workstation before unlocking."})
        set_clock(None)
        for i, aid in tokens.items():
            if i in (9, 11, 14):
                continue
            await self.call(et[aid], "POST", f"/exam/attempts/{aid}/heartbeat", {"client_time": utcnow().isoformat(), "online": True,
                                                                                 "fullscreen": True})
        await self.sql("UPDATE assess.attempt SET last_seen_at = now() - interval '10 minutes' WHERE id = :a", {"a": tokens[14]})
        self.ids["math_session"] = es

    async def computer_practice(self) -> None:
        s = self.p["sipho"]
        start = self.today + timedelta(days=4)
        while start.weekday() >= 5:
            start += timedelta(days=1)
        starts = datetime.combine(start, time(13, 0), tzinfo=SAST).astimezone(UTC)
        self.at(self.day(6, 10))
        await self.assessment("COMP-N4", "Computer Practice N4 · November examination", 30, 60, start, s)
        self.at(self.day(3, 10))
        await self.moderate_paper("COMP-N4", s, self.p["zanele"], finish=False)
        self.at(self.day(2, 10))
        await self.session("COMP-N4", "labB", starts, self.p["ayanda"], self.p["johan"])
        # Practice tests (FR-AP-EX-15) for both programmes.
        for name, subject, n, mins in [("Computer Practice warm-up", "COMP-N4", 8, 15), ("Mathematics N4 practice", "MATH-N4", 6, 20)]:
            vids = [v for v in self.ids["vids"][subject] if self.meta[v]["item_type"] in ("mcq_single", "true_false", "ordering", "numeric")][:n]
            await self.sql("INSERT INTO assess.practice_test (name, subject_id, question_version_ids, duration_min) VALUES (:n, :s, :v, :d)",
                           {"n": name, "s": sid(subject), "v": [uuid.UUID(v) for v in vids], "d": mins})


async def script_total(seed: Seed, attempt_id: uuid.UUID) -> Decimal:
    from sqlalchemy.ext.asyncio import AsyncSession

    from assess.modules.marking.service import script_scores

    async with AsyncSession(seed.conn) as s:
        return Decimal((await script_scores(s, [attempt_id]))[attempt_id]["total"])


async def reset(conn: AsyncConnection) -> None:
    tables = (await conn.execute(text(
        "SELECT schemaname || '.' || tablename FROM pg_tables WHERE schemaname IN ('assess', 'core') AND tablename <> 'audit_entry'"))).scalars().all()
    await conn.execute(text("TRUNCATE " + ", ".join(tables) + " CASCADE"))
    await conn.execute(text("ALTER TABLE core.audit_entry DISABLE TRIGGER trg_audit_entry_immutable"))
    await conn.execute(text("TRUNCATE core.audit_entry"))
    await conn.execute(text("ALTER TABLE core.audit_entry ENABLE TRIGGER trg_audit_entry_immutable"))


async def main(do_reset: bool) -> None:
    from assess.main import build_app

    s = get_settings()
    engine = create_async_engine(s.migration_database_url)
    async with engine.connect() as conn:
        await conn.execution_options(isolation_level="AUTOCOMMIT")
        if do_reset:
            await reset(conn)
        elif await conn.scalar(text("SELECT count(*) FROM core.staff")):
            print("Demo data is already loaded. Run with --reset to start again.")
            return
    app = build_app("AssessPro (seed)", include_staff=True, include_exam=True, scheduler=False)
    async with engine.connect() as conn, httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://seed",
                                                          timeout=60) as client:
        await conn.execution_options(isolation_level="AUTOCOMMIT")
        seed = Seed(conn, client)
        steps = [("reference data", seed.reference), ("administration", seed.admin), ("item banks", seed.items),
                 ("Engineering Science: full cycle to released results", seed.engineering_science),
                 ("Business English: marking and integrity", seed.business_english),
                 ("Mathematics: live session", seed.mathematics_live),
                 ("Computer Practice: paper in moderation", seed.computer_practice)]
        try:
            for label, fn in steps:
                print(f"· {label}", flush=True)
                await fn()
        finally:
            set_clock(None)
        from assess.workers.jobs import run_job

        for job in ("mark_disconnected", "outbox_relay", "item_stats"):
            await run_job(job)
    await engine.dispose()
    print("Done. Sign in from the dev picker on any console.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reset", action="store_true", help="Empty the assess and core stand-in tables first (local only)")
    args = ap.parse_args()
    if args.reset and get_settings().is_production:
        raise SystemExit("Refusing to reset in production.")
    asyncio.run(main(args.reset))
