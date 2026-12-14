# Decisions and defaults

The specification (ITS-SAD-AP, section 16.5) leaves seven questions open, and it gives a default for each one. The build uses those defaults so that the system is complete.

Other choices the specification left to the build are listed after the open questions. Each default is either a business parameter (changed in the staff console under **Administration › Settings**, with an effective date) or sits behind one interface. Please confirm or change any of them.

## Open questions from the specification

| # | Question | Default built | Where | How to change |
|---|---|---|---|---|
| Q1 | Which assessments are delivered on computer in R1, and in which labs? | Each assessment has a delivery mode (`computer_lab`, `paper`, `take_home` or `practical`). Any venue with registered workstations can host a computer session. The demo uses two labs. | `assessment.delivery`, Administration › Venues | Set the delivery per assessment, and register workstations per lab. |
| Q2 | College rules for result calculation, caps and supplementary exams | A weighted final mark across components. The weights must add up to 100 percent; otherwise the calculation stops and says why. A missing component counts as zero and is listed. Supplementary exams can carry a cap. Symbols come from the grading scale's boundaries. The pass mark is set per assessment (50% by default). | `results/domain.py` (`combine`, `apply_cap`, `symbol_for`), Administration › Grading | Change the grading scales and caps in the console. Once the Registrar supplies the rules, add golden tests to `tests/unit/test_rules.py`. |
| Q3 | Is AI suggestion for constructed responses permitted? | Off by default (`ai.suggestions_default = false`). Only a head of department can switch it on for one assessment, whether at creation or later (the creation check was added during testing). Suggestions stay hidden until the marker opens them. The AI never sees candidate identity, and a suggestion counts only when two of three samples agree. | `papers/service.py`, `marking/service.py`, `integrations/ai_gateway.py` | Use the parameter, plus the per-assessment switch. |
| Q4 | Paper fallback on exam day | The approved paper can be exported as a watermarked PDF for printing. Retrieving a paper in an emergency needs two people to approve, and each use alerts the head of department. The invigilator records a technical incident describing the switch, and it appears in the session log. | `papers/service.py` (emergency retrieval), Invigilation › Incident | This is a procedure, not code. The exams office confirms the runbook. |
| Q5 | Similarity provider and licence | A provider adapter, with an in-house n-gram check that is used today and also serves as the fallback. A pair is flagged at 25% shared text. Shared runs shorter than 40 common words are ignored, and wording from the question and memo is excluded. | `integrations/similarity.py`, `similarity.threshold_pct`, `similarity.min_common_words` | Set `SIMILARITY_API_URL` once the provider is licensed. |
| Q6 | Do external moderators need access to student scripts? | Yes. Scripts are shown under an anonymous code, never a name or student number. Access is limited to the moderator's subjects and ends on the expiry date set on their account. | `marking/service.py`, staff `expires_at` | Administration › Staff. |
| Q7 | Policy on recording exam telemetry | Only an allow-listed set of event types and times is stored: focus, full screen, connection, paste counts and navigation. No keystrokes, screenshots or camera are recorded. Events are kept for 24 months, and older ones are reported for deletion. | `exam/service.py` (`CLIENT_EVENTS`), `retention.attempt_events_months` | Use the parameter. Add an event type only with the information officer's agreement. |

## Defaults for business parameters

These are the specification's values where it gives them. Where it does not, a conservative value was chosen. All of them can be changed with an effective date in **Administration › Settings**.

| Parameter | Value | Note |
|---|---|---|
| `exam.autosave_seconds` | 15 | The exam client also saves 2.5 s after each change. |
| `exam.offline_max_minutes` | 30 | This is how long a candidate can keep writing without a connection. An invigilator can authorise longer for one seat. |
| `exam.grace_seconds` | 60 | This is the window after the end time in which late autosaves are still accepted. |
| `exam.extension_limit_minutes` | 30 | Above this, an extension needs the exam officer (BR-AP-04). |
| `token.ttl_minutes` | 15 | One-time exam tokens are 8 characters from an alphabet with no look-alike characters (no 0/O or 1/I/L), shown as `ABCD-EFGH`. |
| `marking.second_pct` | 10 | The second-marking sample, rounded up. |
| `marking.discrepancy_pct`, `marking.discrepancy_script_marks` | 10%, 5 marks | A difference above either threshold on an item, or on the script total, opens a discrepancy. |
| `moderation.sample_pct`, `moderation.sample_min`, `moderation.borderline_band_pct` | 10%, 10 scripts, ±5% | The sample always includes the highest, lowest, borderline and failing scripts. |
| `appeal.window_days`, `appeal.fee_cents` | 10 working days, R0 | Working days skip weekends and South African public holidays. |
| `reports.min_group_size` | 5 | Smaller groups are hidden in every report. |
| `item.duplicate_threshold` | 0.85 | The editor warns about near-duplicate questions in the bank. |
| `item.min_discrimination` | 0.1 | Items below this after two uses are flagged for review. |

## Other judgement calls

1. **Three front ends instead of six.** The specification lists six apps. The build merges the four staff apps into one console whose navigation follows the user's roles. See spec-deviations.md (D1).
2. **Practice tests live in the student app.** The specification places practice in the exam client. It is in the student app because students already sign in there, and it reuses the exam client's answer controls from the shared `ui` package, so practising is identical to the lab.
3. **Answers are cached on the lab machine until submission.** The exam client keeps every answer in local storage first, then sends it. The cache is cleared when the receipt arrives. The admission (exam token) lives in session storage, so a browser restart needs a new token from the invigilator, but a page reload resumes.
4. **Exam writes are sent one at a time.** Heartbeat, autosave, events and submit all update the same attempt row, and the server rejects concurrent changes to it. The client therefore queues these writes rather than relying on retries.
5. **Students are refused on staff routes by default.** Every staff route checks roles itself. On top of that, a student token is only accepted on `/me/*`, `/exam/practice-tests/*`, `/uploads`, `/files/*` and `/config`.
6. **The calculator is built in.** It is a basic four-function calculator with brackets and no memory. It appears when the paper permits `calculator_basic` or `calculator_scientific`. Scientific functions are not built yet, so a paper that needs them should allow a handheld calculator. It evaluates without `eval`.
7. **Languages.** The student app is in English and isiZulu, and any string not yet translated falls back to English. The staff console and exam client are in English. The isiZulu strings need review by the college's language unit before go-live.
8. **Demo dates are relative.** The seed places the live Maths session at the time you run it, so there is always something to invigilate.
