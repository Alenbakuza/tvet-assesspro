"""Simulate a computer lab writing the live demo session, for the invigilator monitor.

Run the API first, then: ``python -m assess.tools.simulate_lab [--api http://localhost:8000] [--minutes 30]``.

Every candidate who is writing sends heartbeats and saves answers now and then, as the exam client does.
One or two candidates drop off for a while or raise a hand, so the monitor has something to show.
Local development only: it signs exam tokens with the local secret.
"""
from __future__ import annotations

import argparse
import asyncio
import random
import time
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from assess.settings import get_settings
from assess.shared.auth import issue_exam_token
from assess.shared.clock import utcnow

BASE = "/api/v1/assess/exam"


async def load(engine: Any) -> list[dict[str, Any]]:
    async with engine.connect() as c:
        rows = (await c.execute(text(
            "SELECT at.id AS attempt_id, es.id AS session_id, at.client_id, es.paper_version_id, "
            "(SELECT coalesce(max(r.revision), 0) FROM assess.response r WHERE r.attempt_id = at.id) AS rev "
            "FROM assess.attempt at JOIN assess.session_candidate sc ON sc.id = at.session_candidate_id "
            "JOIN assess.exam_session es ON es.id = sc.session_id "
            "WHERE es.status = 'started' AND at.status IN ('in_progress', 'offline') AND at.client_id IS NOT NULL"))).mappings().all()
        out = []
        for r in rows:
            items = (await c.execute(text(
                "SELECT pi.id, q.item_type, (SELECT array_agg(o.label ORDER BY o.position) FROM assess.question_option o "
                "WHERE o.version_id = pi.question_version_id) AS labels FROM assess.paper_item pi "
                "JOIN assess.question_version v ON v.id = pi.question_version_id JOIN assess.question q ON q.id = v.question_id "
                "WHERE pi.paper_version_id = :pv ORDER BY pi.position"), {"pv": r["paper_version_id"]})).mappings().all()
            out.append({**dict(r), "items": [dict(i) for i in items]})
        return out


def answer_for(item: dict[str, Any], rng: random.Random) -> Any:
    labels = item["labels"] or ["A", "B", "C", "D"]
    t = item["item_type"]
    if t in ("mcq_single", "true_false"):
        return {"selected": [rng.choice(labels)]}
    if t == "numeric":
        return {"value": str(round(rng.uniform(1, 20), 2))}
    if t == "fill_blank":
        return {"blanks": ["2a", "discriminant"]}
    return {"html": "<p>" + " ".join(rng.choice(["Let", "x", "=", "the", "value", "so", "V", "dV/dx", "therefore", "1.57"])
                                     for _ in range(rng.randrange(20, 60))) + "</p>"}


async def candidate(client: httpx.AsyncClient, a: dict[str, Any], until: float, rng: random.Random) -> None:
    token = issue_exam_token(a["attempt_id"], a["session_id"], a["client_id"])
    h = {"Authorization": f"Bearer {token}"}
    aid, rev = a["attempt_id"], int(a["rev"])
    offline_until = 0.0
    while time.monotonic() < until:
        await asyncio.sleep(rng.uniform(4, 8))
        if time.monotonic() < offline_until:
            continue
        if rng.random() < 0.01:
            offline_until = time.monotonic() + rng.uniform(150, 300)  # lab network drop: the monitor flags it after two minutes
            continue
        try:
            r = await client.post(f"{BASE}/attempts/{aid}/heartbeat", headers=h,
                                  json={"client_time": utcnow().isoformat(), "online": True, "fullscreen": True})
            if r.status_code >= 400:
                return  # submitted, locked or ended: this candidate is done
            if rng.random() < 0.35 and a["items"]:
                rev += 1
                it = rng.choice(a["items"])
                await client.put(f"{BASE}/attempts/{aid}/responses", headers=h, json={"responses": [
                    {"paper_item_id": str(it["id"]), "revision": rev, "answer": answer_for(it, rng), "time_spent_sec": rng.randrange(20, 200)}]})
            if rng.random() < 0.004:
                await client.post(f"{BASE}/attempts/{aid}/hand", headers=h, json={})
        except httpx.HTTPError:
            await asyncio.sleep(2)


async def main(api: str, minutes: float) -> None:
    engine = create_async_engine(get_settings().migration_database_url)
    attempts = await load(engine)
    await engine.dispose()
    if not attempts:
        raise SystemExit("No live session with candidates writing. Run `python -m assess.tools.seed --reset` first.")
    print(f"Simulating {len(attempts)} candidates for {minutes:g} minutes against {api}. Ctrl+C to stop.")
    until = time.monotonic() + minutes * 60
    async with httpx.AsyncClient(base_url=api, timeout=10) as client:
        await asyncio.gather(*(candidate(client, a, until, random.Random(str(a["attempt_id"]))) for a in attempts))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--minutes", type=float, default=30)
    args = ap.parse_args()
    if get_settings().is_production:
        raise SystemExit("The lab simulator is for local development only.")
    try:
        asyncio.run(main(args.api, args.minutes))
    except KeyboardInterrupt:
        pass
