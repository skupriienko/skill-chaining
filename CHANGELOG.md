# Changelog

All notable changes to `skill-chaining` are documented in this file.

## [0.1.0] - 2026-12-15 (CalVer: 2026.12.15.1)

- Initial MIT release of `skill-chaining`:
  - Universal `SKILL.md` + `packs.yaml` scanner supporting `200+` skills with symlink cycle deduplication.
  - 7-invariant StateFuzz FSM validator + seeded path fuzzer (`SkillStateFuzzValidator`).
  - `Generator != Critic`, Two-Tier `MUTATION_GATE`, and Cost-Capability ($L_c \le L_d$) oracles.
  - Pure-safe `#![forbid(unsafe_code)]` Rust microkernel (`skill-chain-rs`) with pure-Python fallback.
  - CLI (`skill-chain`), stdio MCP (`skill-chain-mcp`), SQLite FTS5 store, and 5-tier test suite.
