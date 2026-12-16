# Security Policy

- `skill-chaining` executes zero `shell=True` subprocesses.
- SQLite stores enforce `PRAGMA foreign_keys = ON`, `journal_mode = WAL`, and `0600` file permissions.
- Identifier lengths (`<= 128`), query lengths (`<= 65536`), finite weights (`0.0..100.0`), CWE-79 Mermaid escaping, CWE-117 telemetry sanitization, and `<= 8,000`-char stdout caps are strictly enforced.
