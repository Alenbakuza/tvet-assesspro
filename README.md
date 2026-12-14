# AssessPro

AssessPro covers a college's assessment work from question bank to released result. It is built for a South African TVET college from the solution architecture document ITS-SAD-AP.

It is a separate system with its own codebase, database schema and front ends. It does not share code with Campus Concierge, WIL Connect or the other Smart TVET applications. Like them, it only expects the shared platform core: identity, the student record, notifications, documents, audit and the integration hub. Locally, a stand-in replaces each of those, so it runs with no accounts or keys.

## What is in it

| Area | Who | What they do |
|---|---|---|
| Item bank | Lecturers, HoDs | Write questions of 11 types with rubrics and sets. A duplicate check runs while you type. Items go through review and approval, keep a version history, and show statistics. |
| Assessments and papers | Lecturers, HoDs, exam officer | Set blueprints with coverage bars. Assemble papers to the blueprint, edit and lock them, and get HoD approval against a content hash. Export watermarked PDFs. |
| Moderation | Internal and external moderators | Use the paper checklist and comments, then moderate a marked sample side by side with the scripts. |
| Sessions | Exam officer | Schedule sessions, allocate seats, print admission letters, sync entries from the SIS, check workstation readiness, and read the session log. |
| Invigilation | Invigilators | See a live seat grid (streamed): admit with a one-time token or QR code, pause, extend, lock and unlock, record incidents, and handle raised hands and alerts. |
| Lab exam client | Candidates | The paper is downloaded encrypted and checked against its hash. The key is released only at the start. Answers autosave with revisions and survive network drops. The client includes a server-timed clock, flags, a calculator, accommodations (text size, high contrast, extra time), review and submit, and a receipt. |
| Marking | Markers | A workbench with rubric levels, memo and exemplars. An optional AI suggestion stays hidden until the marker opens it. The workbench autosaves and supports keyboard shortcuts. |
| Batches | Exam officer, HoD | Track marker progress and second marking, resolve discrepancies or send them to a third marker, and draw moderation samples. |
| Results | HoD, exam officer | Reconcile, compute weighted results with caps, approve in two steps, release, export to the SIS with retry, and make corrections. |
| Appeals | Students, HoD | Students make a query or ask for a re-mark. A different marker re-marks, and the mark can go up or down. |
| Accommodations | Accessibility office, students | Students request support with private evidence. Approved support applies to every exam automatically. |
| Integrity | Integrity officer | Similarity checks with highlighted shared passages, attempt anomaly scoring, and cases with statements, a hearing and an outcome. Marks are held while a case is open. |
| Insights | Analysts, HoDs | A pipeline funnel, subject results with small groups suppressed, and item analysis (facility, discrimination, distractors, reliability). |
| Administration | Administrator, information officer | Venues and workstations, the calendar, grading scales, Safe Exam Browser configs, staff and roles, business parameters with effective dates, and an audit log with hash-chain verification. |

## Apps

| App | Port | For | Notes |
|---|---|---|---|
| `web/apps/staff-console` | 5181 | All staff roles | Full desktop web app. Navigation adapts to the signed-in user's roles. Works down to tablet width. |
| `web/apps/exam-client` | 5182 | Candidates in the lab | Desktop and lab machines only. No service worker. Uses the system font so it starts instantly. Includes the workstation check at `/check`. |
| `web/apps/student-assess` | 5183 | Students | Installable PWA. On a phone it shows bottom tabs; on a desktop browser it shows a full web app with a sidebar and two-column pages. Practice tests use the same answer controls as the lab exam. Available in English and isiZulu. |

All three use the shared packages in `web/packages`: `ui` (design system), `api-client` (typed client generated from OpenAPI), `auth`, `i18n` and `utils`.

## Run it locally

You need Python 3.13 with `uv`, Node 22 with `pnpm`, and Postgres 16. For Postgres, run `make db` to start one in Docker, or use your own on `localhost:5432` with user and password `postgres`.

```bash
make setup        # Python and Node dependencies
make seed         # create the schema and load a realistic period of demo data
make api          # API on http://localhost:8000 (OpenAPI at /docs)
make web          # the three apps on 5181, 5182 and 5183
make simulate     # optional: a busy computer lab in the live Maths session
```

Sign in with the development picker on any app. It lists every seeded staff member and student, with their roles. When `VITE_OIDC_ISSUER` is set, the picker is replaced by single sign-on.

To try the lab exam yourself:

1. In the staff console, sign in as an invigilator (Johan or Ayanda).
2. Open the live Maths N4 session and admit a candidate who has not started. This shows a one-time token.
3. Open http://localhost:5182 and enter the token.

### What the demo data contains

The seed drives the real API, so every record went through the same rules a user would.

- **Engineering Science N4:** the full cycle, from written to marked, moderated, approved and released. Results are visible to students, who can appeal them.
- **Business English:** marking in progress, second-marking discrepancies, and similarity flags with an open integrity case.
- **Mathematics N4:** a live session, started today, with candidates writing.
- **Computer Practice:** a paper waiting for moderation.
- **Supporting data:** item banks with statistics, accommodations, practice tests and notifications.

## Tests

```bash
make test         # everything
make test-backend # 26 unit tests plus API journeys on a fresh seeded database (assess_test)
make test-web     # front-end unit tests
```

- **Backend unit tests** cover the domain rules: auto-marking for every item type, allocation fairness (property-based), second marking, discrepancies, moderation samples, timing and extra time, revisions, results and caps, appeals, item statistics, anomaly rules, and per-candidate ordering.
- **Integration tests** run the API in-process against a fresh, migrated and seeded database. They cover:
  - the full lab exam: admit, token, package hash, key release, decryption, autosave with stale-revision replay, submit and receipt
  - student appeals with privacy between students
  - practice tests
  - authentication and problem+json errors
  - optimistic concurrency (If-Match)
  - the audit chain

  Set `TEST_DATABASE_URL` to use another database.

## Layout

```
backend/
  src/assess/modules/<area>/   api.py (routes), service.py (transactions), domain.py (pure rules)
  src/assess/integrations/     adapters with local stand-ins (see docs/integration-points.md)
  src/assess/workers/          scheduled jobs: auto-submit at time-up, disconnect alerts, auto-marking, outbox relay, SIS retry, item statistics, anomaly scoring, reminders, housekeeping
  policies/                    authorisation policies (Cerbos format; evaluated in-process locally)
  migrations/                  Alembic migrations with the schema in SQL
web/
  apps/                        staff-console, exam-client, student-assess
  packages/                    ui, api-client, auth, i18n, utils, config
docs/
  decisions.md                 defaults chosen for the open questions and other judgement calls
  spec-deviations.md           where the build differs from ITS-SAD-AP and why
  integration-points.md        every outside system, its stand-in, and what to set to go live
```

## Security notes

- Papers are encrypted per session (AES-256-GCM). The data key is wrapped by the key manager and released only when the session starts. The session id is bound as associated data, so a package cannot be replayed into another session.
- Exam tokens are single use and expire after 15 minutes. They are bound to one client and rate limited.
- Student tokens are refused by every staff route by default, so a staff endpoint that forgets its own role check still cannot leak to students.
- The audit log is append-only and HMAC hash-chained, and you can verify it from the admin console.
- All local secrets in `settings.py` are development values, and the API refuses to start in production with them.
