# Integration points

AssessPro reaches every outside system through an adapter. In this build, each adapter has a local stand-in, so the system runs with no accounts, keys or network access.

The table says what each stand-in does, whether a live adapter already exists, and what to set to switch it on. Nothing here needs the college's credentials until go-live.

| System | Direction | Stand-in used locally | Live adapter | To go live |
|---|---|---|---|---|
| **Identity provider** (Keycloak/OIDC, platform core) | In | A development picker issues signed test tokens for any seeded person (`/dev/users`, `/dev/token`). | Built: OIDC login in all three apps, and JWT validation against JWKS in the API. | Set `AUTH_MODE=oidc`, `OIDC_ISSUER`, `OIDC_AUDIENCE` and `OIDC_JWKS_URL`, plus `VITE_OIDC_ISSUER` and `VITE_OIDC_CLIENT_ID` for the apps. Set `EXPOSE_DEV_ENDPOINTS=false`. |
| **Student information system** (via the integration hub) | In: entries. Out: results and corrections | `StubSis` reads entries from the `core.enrolment` stand-in table. It acknowledges every exported row except students whose number starts with "X", so the exception list can be tested. | Built: `HttpSis` in `integrations/sis.py`. | Set `SIS_API_URL`. Exports already retry, and failures appear on the assessment's results page. |
| **Policy decision point** (Cerbos) | Out | `LocalPolicyEngine` evaluates the YAML policies in `backend/policies` in-process. | Built: `CerbosPDP`. | Deploy the same policy files to Cerbos and set `CERBOS_URL`. Production refuses to start without it. |
| **Key management** (KMS or Vault Transit) | Out | `LocalKms` wraps each session's paper key with a local master key (AES-256-GCM). | Interface only (`KmsClient`). | Implement `KmsClient` for the chosen KMS (about 30 lines), and set `KMS_KEY_ID`. The master key must never sit in configuration in production, and startup refuses the local one. |
| **AI gateway** (platform core) | Out | `StubGateway` is deterministic and makes no network calls. It still redacts ID numbers, phone numbers, student numbers and e-mail addresses, and it still applies the two-of-three agreement rule. | Built: `HttpGateway`. | Set `AI_GATEWAY_URL`. AI suggestions stay off unless a head of department switches them on for an assessment (Q3). |
| **Notification service** (platform core) | Out | Every message is written to `core.notification`. This feeds the in-app bell and the developer inbox at `GET /dev/inbox`. | Not built (`integrations/notify.py`). | Add the HTTP call to `POST /core/notify/v1/messages`. Templates and parameters are already in the `assess.*` template ids. |
| **Document service** (S3-compatible storage, ClamAV) | Out | Files are stored under `FILE_STORAGE_DIR`, with metadata in `core.file`. A basic content check stands in for the virus scan. PDFs are generated locally with WeasyPrint. Download links are signed. | Not built. | Point `documents.py` at the core document service. Generated PDFs already carry a reference and a user and time watermark. |
| **Similarity provider** (licensed) | Out and in | An in-house 5-word n-gram comparison. It ignores question and memo wording and short shared runs. | Not built. | Add a provider adapter next to `integrations/similarity.py` and set `SIMILARITY_API_URL` (Q5). The in-house check stays as the fallback. |
| **Event broker** (RabbitMQ, platform core) | Out | A transactional outbox. The relay job appends CloudEvents to `backend/var/events.jsonl`, so other teams can see the payloads. | Not built. | Replace the file write in `workers/jobs.py::outbox_relay` with a publish to the broker. The outbox, retries and envelopes are already in place. |
| **Safe Exam Browser** | Client | Not enforced locally (`SEB_ENFORCE=false`). The lab client runs in any modern browser. | Built: request-hash and config-key verification in `exam/service.py`. Configs are managed under Administration › Grading › SEB configs. | Set `SEB_ENFORCE=true` and distribute the generated `.seb` config. Production refuses to start without enforcement. |
| **Learning management system** (LTI 1.3) | In and out | None. | Not built. The specification schedules it for R3. | Out of scope for R1. |
| **Rate limiting store** (Redis) | Internal | Token-exchange rate limits are kept in process memory. | Not built. | Move `_rate_limit` in `exam/service.py` to Redis (`REDIS_URL`) before running more than one API replica. |

## Payload references

- The OpenAPI 3.1 document is served at `http://localhost:8000/openapi.json`, and the typed web client is generated from it (`pnpm gen:api`).
- Event payloads appear in `backend/var/events.jsonl` after `make seed`.
- SIS exports and their acknowledgements are listed on each assessment's results page, where a failed export can be retried.
