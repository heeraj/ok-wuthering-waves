# Agent Instructions

## Python

- When running Python commands in this repository, use the local virtual environment if it exists.
- On Windows/PowerShell, prefer `.\.venv\Scripts\python.exe` when present.
- On POSIX shells, prefer `./.venv/bin/python` when present.
- Fall back to `python` only when no local `.venv` interpreter exists.
- Prefer invoking the interpreter directly, for example `.\.venv\Scripts\python.exe -m pytest`, instead of relying on shell activation.

## Endgame development record (feature/tower-of-adversity)

- For endgame-related code changes, update `docs/development/endgame-changelog.md` with the affected behavior, validation scope, known limits, and commit reference when known. Update the README summary for major capabilities.
- Record new sanitized live observations and changes to open issues in `docs/development/endgame-rotation-tracker.md`. Distinguish offline/mock validation, user-reported live evidence, and planned research; keep earlier observations and do not declare a fix validated without evidence.
- For rotation changes, capture the intended handoff and actual evidence; partial Concerto, a sent input, or uncertain HUD evidence must not be reported as a verified Intro, buff or result. Record interrupted/degraded paths separately.
- Keep account identifiers, credentials, personal build data, raw logs and screenshots out of public development records. Do not automatically alter repository visibility, upstream history, default branch, or release tags.
- Never skip a failed preview check. Record targeted versus complete test suites and any live testing not yet performed.
