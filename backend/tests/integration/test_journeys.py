"""End-to-end journeys through the API: the lab exam, results and appeals, practice, and the
platform rules every endpoint shares (auth, problem+json, optimistic concurrency, audit)."""
from __future__ import annotations

import base64
import hashlib
import json
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .conftest import staff, student

pytestmark = __import__("pytest").mark.asyncio(loop_scope="session")


async def _live_session(client):
    r = await client.get("/sessions", headers=staff("lerato"))
    assert r.status_code == 200
    return next(s for s in r.json() if s["status"] == "started")


async def test_lab_exam_journey(client):
    sess = await _live_session(client)
    mon = (await client.get(f"/sessions/{sess['id']}/monitor", headers=staff("johan"))).json()
    seat = next(s for s in mon["seats"] if s["status"] is None)

    # The invigilator checks ID and admits the candidate, which issues a one-time token.
    r = await client.post(f"/sessions/{sess['id']}/candidates/{seat['candidate_id']}/present",
                          json={"method": "manual", "identity_checked": True}, headers=staff("johan"))
    assert r.status_code == 200, r.text
    token = r.json()["token"]

    client_id = str(uuid.uuid4())
    r = await client.post("/exam/auth/token", json={"token": token.lower().replace("-", " "), "client_id": client_id})
    assert r.status_code == 200, r.text
    adm = r.json()
    h = {"Authorization": f"Bearer {adm['exam_token']}"}
    aid = adm["attempt_id"]
    # A token works once.
    again = await client.post("/exam/auth/token", json={"token": token, "client_id": client_id})
    assert again.status_code == 401 and again.headers["content-type"].startswith("application/problem+json")

    # The package is encrypted, its hash is advertised, and the key decrypts it with the session id bound in.
    pkg = await client.get(f"/exam/sessions/{adm['session_id']}/package", headers=h)
    assert pkg.status_code == 200
    assert hashlib.sha256(pkg.content).hexdigest() == pkg.headers["x-package-sha256"].lower()
    env = pkg.json()
    k = await client.post(f"/exam/attempts/{aid}/key", headers=h)
    assert k.status_code == 200, k.text
    plain = AESGCM(base64.b64decode(k.json()["key"])).decrypt(
        base64.b64decode(env["nonce"]), base64.b64decode(env["ciphertext"]), env["aad"].encode())
    paper = json.loads(plain)
    assert paper["items"] and "is_correct" not in plain.decode() and '"key"' not in plain.decode()
    assert sorted(k.json()["item_order"]) == sorted(i["id"] for i in paper["items"])

    mcq = next(i for i in paper["items"] if i["item_type"] in ("mcq_single", "true_false"))
    first = {"paper_item_id": mcq["id"], "revision": 2, "answer": {"selected": [mcq["options"][0]["label"]]}, "flagged": True, "time_spent_sec": 30}
    r = await client.put(f"/exam/attempts/{aid}/responses", json={"responses": [first]}, headers=h)
    assert r.status_code == 200 and r.json()["saved"] == [mcq["id"]]
    # An older revision arriving late is ignored, never overwriting newer work.
    stale = {**first, "revision": 1, "answer": {"selected": [mcq["options"][1]["label"]]}}
    r = await client.put(f"/exam/attempts/{aid}/responses", json={"responses": [stale]}, headers=h)
    assert r.json()["stale"] == [mcq["id"]]
    st = (await client.get(f"/exam/attempts/{aid}/state", headers=h)).json()
    saved = next(x for x in st["responses"] if x["paper_item_id"] == mcq["id"])
    assert saved["revision"] == 2 and saved["answer"] == first["answer"] and saved["flagged"] is True

    hb = await client.post(f"/exam/attempts/{aid}/heartbeat", json={"online": True, "fullscreen": True}, headers=h)
    assert hb.status_code == 200 and hb.json()["remaining_sec"] > 0
    ev = await client.post(f"/exam/attempts/{aid}/events", json={"events": [{"event": "focus_lost"}, {"event": "not_a_real_event"}]}, headers=h)
    assert ev.status_code == 200

    r1 = await client.post(f"/exam/attempts/{aid}/submit", json={"confirm": True, "responses": []}, headers=h)
    assert r1.status_code == 200, r1.text
    receipt = r1.json()
    assert receipt["receipt_ref"].startswith("AP-") and receipt["items_answered"] == 1
    # Submitting again returns the same receipt; writing after submission is refused.
    r2 = await client.post(f"/exam/attempts/{aid}/submit", json={"confirm": True, "responses": []}, headers=h)
    assert r2.json()["receipt_ref"] == receipt["receipt_ref"]
    late = await client.put(f"/exam/attempts/{aid}/responses", json={"responses": [{**first, "revision": 9}]}, headers=h)
    assert late.status_code in (409, 423) and late.json()["code"] in ("ATTEMPT_LOCKED", "SESSION_CLOSED", "STATE_CONFLICT")


async def test_student_results_and_appeal(client):
    results = (await client.get("/me/results", headers=student(1))).json()
    r = next(x for x in results if x["can_appeal"])
    assert r["status"] == "released" and r["percentage"]
    bad = await client.post("/me/appeals", json={"result_id": r["id"], "kind": "query", "reason": "too short"}, headers=student(1))
    assert bad.status_code == 422 and bad.json()["errors"][0]["field"] == "reason"
    ok = await client.post("/me/appeals", json={"result_id": r["id"], "kind": "query", "reason": "Please check the addition on question 12, I think a sub-total was missed."}, headers=student(1))
    assert ok.status_code == 201, ok.text
    mine = (await client.get("/me/appeals", headers=student(1))).json()
    assert any(a["result_id"] == r["id"] for a in mine)
    # Another student cannot see it; staff can.
    assert all(a["result_id"] != r["id"] for a in (await client.get("/me/appeals", headers=student(2))).json())
    officer = (await client.get("/appeals", headers=staff("lerato"))).json()
    assert any(a["result_id"] == r["id"] for a in officer)


async def test_practice_is_marked_and_idempotent(client):
    tests = (await client.get("/exam/practice-tests", headers=student(1))).json()
    t = (await client.get(f"/exam/practice-tests/{tests[0]['id']}", headers=student(1))).json()
    assert all("is_correct" not in json.dumps(i) for i in t["items"])
    ref = str(uuid.uuid4())
    body = {"client_ref": ref, "answers": {t["items"][0]["id"]: {"selected": ["A"]}}}
    a = (await client.post(f"/exam/practice-tests/{t['id']}/results", json=body, headers=student(1))).json()
    b = (await client.post(f"/exam/practice-tests/{t['id']}/results", json=body, headers=student(1))).json()
    assert a["max_score"] == b["max_score"] and len(a["feedback"]) == len(t["items"])
    after = next(x for x in (await client.get("/exam/practice-tests", headers=student(1))).json() if x["id"] == t["id"])
    assert after["tries"] == tests[0]["tries"] + 1
    staff_try = await client.get("/exam/practice-tests", headers=staff("thandi"))
    assert staff_try.status_code == 403


async def test_auth_and_problem_details(client):
    r = await client.get("/assessments")
    assert r.status_code == 401 and r.json()["code"]
    r = await client.get("/assessments", headers=student(1))
    assert r.status_code == 403 and r.headers["content-type"].startswith("application/problem+json")
    r = await client.get("/me/results", headers={"Authorization": "Bearer not-a-token"})
    assert r.status_code == 401


async def test_item_edit_needs_current_version(client):
    items = (await client.get("/items", headers=staff("thandi"))).json()
    rows = items["items"] if isinstance(items, dict) else items
    draft = next(i for i in rows if i["status"] == "draft")
    it = (await client.get(f"/items/{draft['id']}", headers=staff("thandi"))).json()
    c = it.get("current") or it
    body = {"subject_id": it["subject_id"], "item_type": it["item_type"], "topic": it["topic"], "cognitive_level": it["cognitive_level"],
            "stem_html": c["stem_html"], "marks": str(c["marks"]), "key": c.get("key"),
            "options": [{"label": o["label"], "body_html": o["body_html"], "is_correct": bool(o.get("is_correct"))} for o in (c.get("options") or [])]}
    stale = await client.put(f"/items/{draft['id']}", json=body, headers={**staff("thandi"), "If-Match": f'"{it["row_version"] + 7}"'})
    assert stale.status_code == 412 and stale.json()["code"] == "PRECONDITION_FAILED"
    fresh = await client.put(f"/items/{draft['id']}", json=body, headers={**staff("thandi"), "If-Match": f'"{it["row_version"]}"'})
    assert fresh.status_code == 200, fresh.text
    assert fresh.headers["etag"].strip('"') == str(fresh.json()["row_version"])


async def test_audit_chain_verifies(client):
    r = await client.get("/admin/audit/verify", headers=staff("ruan"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get("ok", body.get("valid")) is True


async def test_session_filters_accept_browser_timestamps(client):
    # The consoles send ISO timestamps; date filters take the calendar date rather than failing.
    r = await client.get("/sessions", params={"mine": "true", "from_": "2026-01-01T06:00:00.000Z"}, headers=staff("johan"))
    assert r.status_code == 200 and any(s["status"] == "started" for s in r.json())
