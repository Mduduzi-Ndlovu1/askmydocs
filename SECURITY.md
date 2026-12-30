# Security Policy

## Reporting a vulnerability

Please do not open a public GitHub issue for security problems. Email
**Mduduzindlovu02@gmail.com** with a description, reproduction steps and any relevant
request/response details. You can expect an acknowledgement within a few days; please
allow time for a fix before any public disclosure.

## Secrets and credentials

- **No credentials are stored in source code or version control.** API keys, the admin
  key and `TYPESAFE_API_KEY` are read only from environment variables.
- For local development you may copy `.env.example` to `.env`; AskMyDocs loads `.env`
  automatically at startup (real environment variables always win). `.env`, `data/` and
  `*.log` are git-ignored.
- The test suite contains only obvious synthetic fixtures (e.g. `user-key-0123456789`
  passed via environment variables to test servers). `tests/test_secret_hygiene.py`
  guards the repository against accidentally committed credentials.
- If a key is ever exposed: revoke/rotate it at the source (workspace `ASKMYDOCS_API_KEYS`
  / `ASKMYDOCS_ADMIN_KEY` / TypeSafe), update the environment or secret store and restart
  the service. Old keys stop working immediately because keys are read at startup.

## Supported versions

| Version | Supported |
|---|---|
| 1.1.x | Yes |
| < 1.1 | No |

## Security model (summary)

See [`docs/ENTERPRISE.md`](docs/ENTERPRISE.md) for the full control matrix: API-key and
admin-key auth with constant-time comparison, rate limiting, security headers/CSP/HSTS,
hardened uploads, prompt-injection defence in depth, privacy-preserving audit/feedback
logs (no raw questions or keys), and the local-first data flow (documents never leave the
Ollama host; TypeSafe, when enabled, receives only the question text).

## Known limitations

- Pattern-based prompt-injection detection is defence in depth, not a guarantee.
- Rate limits and metrics are in-process (single worker) unless externalised.
- Docker recipes have not been executed in the build environment; verify them before
  exposing the service publicly.
