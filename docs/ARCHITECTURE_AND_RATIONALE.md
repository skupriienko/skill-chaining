# Architecture & Rationale

`skill-chaining` separates skill discovery (`scanner.py`), FTS5 persistence (`db.py`), graph topology (`mesh.py`), formal FSM verification (`statefuzz_engine.py`), SYN-TEX telemetry (`filament.py`), and pure-safe Rust acceleration (`rust_core/`).
