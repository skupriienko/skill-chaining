# `skill-chaining` Architecture

`skill-chaining` compiles large libraries of agent skill modules (`200+` `*/SKILL.md` files and pack manifests) into StateFuzz-verified multi-phase DAG and FSM execution pipelines. It enforces `Generator != Critic` role separation, two-tier mutation gating, and a compact `<= 8,000`-character output ceiling to prevent context rot and self-grading loops.

## 1. Orchestration Pipeline

```text
  skills/*/SKILL.md (200+ modules) + pack manifests
        |
        v  1. Indexing (Level 1 progressive disclosure metadata)
  SkillChainOrchestrator.from_directory(Path("./skills"))
        |
        v  2. DAG / FSM Compilation & Safety Gates
  +----------------------------------------------------------+
  | - Enforce Generator != Critic separation                 |
  | - Apply two-tier mutation gate                           |
  | - Compile embedded Markdown plan FSM                     |
  +----------------------------------------------------------+
        |
        v  3. Pre-Execution Verification (StateFuzz)
  statefuzz walk verifier (e.g., 200-500 seeded trials)
        |
        v  4. Compact Delivery (<= 8,000 chars)
  skill-chain CLI  |  Python API  |  skill-chain-mcp (stdio)
```

## 2. Core Components & Real API Surface

| Surface | Symbol / Command | Purpose | Invariant |
| :--- | :--- | :--- | :--- |
| **Orchestrator** | `skill_chaining.SkillChainOrchestrator.from_directory()` | Discovers `*/SKILL.md` modules and compiles pipelines | Deterministic indexing from directory |
| **Execution API** | `orch.run(task, intent=...)` | Compiles and StateFuzz-verifies a multi-skill workflow | `result.statefuzz.passed_trials == 200` |
| **CLI Summary** | `skill-chain --skills-dir ./skills summary --json` | Emits indexed catalog summary | Compact JSON output |
| **CLI Run** | `skill-chain --skills-dir ./skills run "<task>" --intent <name>` | Compiles and verifies task pipeline | Enforces `Generator != Critic` |
| **CLI Fuzz** | `skill-chain fuzz ./docs/spec.md --trials 500 --json` | Fuzzes embedded Markdown plan FSM | Bounded step/trial budget |
| **MCP Server** | `skill-chain-mcp --skills-dir ./skills` | Exposes skill chaining over `stdio` JSON-RPC 2.0 | `<= 8,000`-char wire ceiling |

## 3. Progressive Disclosure & Context Budgeting

Loading dozens of full `SKILL.md` files into one prompt exhausts model attention and causes instruction collisions. `skill-chaining` follows the three-tier progressive disclosure pattern:

1. **Level 1 (Metadata Index):** Only skill names, descriptions, and pack manifests are scanned during `from_directory()`.
2. **Level 2 (Selected Skill Body):** Only the skills selected for the active DAG phase are bound into the execution plan.
3. **Level 3 (Compact Wire Projection):** Final outputs emitted via CLI or `skill-chain-mcp` are strictly bounded to `<= 8,000` characters, saving up to ~95% of context tokens relative to naive full-library stuffing.

## 4. Separation of Concerns (`Generator != Critic`)

A recurring failure mode in autonomous coding loops is self-grading—allowing the same skill that authored a patch to approve it. `skill-chaining` enforces structural separation between generation and critique phases, backed by a two-tier mutation gate that prevents unverified mutations from advancing.

## 5. Pre-Execution StateFuzz Verification

Every compiled pipeline invokes StateFuzz walk verification (default `200` trials, configurable to `500+` via `skill-chain fuzz`) before returning `result.status == "SUCCESS"`. This catches unreachable phases, missing terminals, and retry-loop cycles before the agent spends tokens executing the chain.

## 6. AIAG-VDA FMEA Controls

| Failure Mode | Potential Effect | Severity | Detection / Control | Mitigation |
| :--- | :--- | :-: | :--- | :--- |
| Context rot from stuffing `200+` skills | Ignored instructions, hallucinations | High | Level 1–3 progressive disclosure + `<= 8,000c` ceiling | Emit compact phase-scoped plan only |
| Self-grading loop (`Generator == Critic`) | Uncaught defects pass review | Critical | Structural role-separation check | Reject pipeline without distinct critic |
| Unverified mutating skill executes first | Corrupted workspace state | High | Two-tier mutation gate | Gate mutating phases behind checks |
| Cycle trap / unreachable FSM phase | Infinite agent loop or dead step | High | StateFuzz walk verifier (`200–500` trials) | Block execution before run starts |
| Oversized MCP response | Client hook silent truncation | Medium | Hard `<= 8,000`-char output bound | Compact summary formatting |
| Missing/malformed `SKILL.md` frontmatter | Incomplete skill discovery | Medium | Indexer validation during `from_directory()` | Report explicit path/parse error |
| Cross-skill instruction injection | Hijacked downstream step | High | Phase isolation & scoped handoffs | Restrict outputs to structured summaries |
| Ambiguous user intent routing | Wrong skill chain selected | Medium | Explicit `--intent` parameter | Support deterministic intent selection |

## 7. Design Trade-Offs

- **Why pair with `statefuzz` instead of ad-hoc Python loops?** Deterministic walk verification catches deadlocks and missing terminals before burning LLM tokens on multi-step execution.
- **Why enforce `<= 8,000` characters?** Coding-agent CLI harnesses frequently truncate hook and MCP tool outputs past ~8KB; capping output guarantees lossless handoffs.
- **Why filesystem-based `*/SKILL.md` discovery?** Keeps skills portable across editors and coding agents without locking definitions into a proprietary cloud database.

## 8. Operational Characteristics

- **Zero-daemon architecture:** Runs locally over a directory of Markdown skills with no vector DB or background server required.
- **Composable transport:** Usable directly as a Python library (`SkillChainOrchestrator`), CLI (`skill-chain`), or `stdio` MCP server (`skill-chain-mcp`).
- **Deterministic auditing:** JSON outputs (`--json`) integrate cleanly into CI/CD pipelines and automated agent evaluations.

## 9. Related Documentation

- [README.md](../README.md) — Quickstart, CLI, Python API, and MCP overview.
- [COMPETITIVE_RESEARCH.md](COMPETITIVE_RESEARCH.md) — Comparison vs `LangGraph`, `CrewAI`, `DSPy`, and Anthropic `SKILL.md` patterns.

## 10. Extension & Maintenance Guidelines

- Keep `SKILL.md` files lean and action-oriented so Level 1 indexing stays fast across `200+` modules.
- Always run `skill-chain fuzz` against newly added Markdown workflow specs before committing them to production packs.
- Preserve `Generator != Critic` invariants when introducing custom phase templates or pack manifests.
- Keep `skill-chain-mcp` responses strictly under `8,000` characters to maintain hook compatibility across all supported agent hosts.
- Validate `summary --json` output stability in CI whenever adding new metadata fields.
- Document any new intent categories alongside minimal runnable examples.
- Avoid introducing mandatory external network calls during indexing or StateFuzz verification.
- Track upstream `SKILL.md` frontmatter conventions to maintain seamless interoperability with Claude Code and other agent harnesses.
- Ensure every mutating phase passes through the two-tier mutation gate with explicit rollback/verification criteria.
- Re-check `result.statefuzz.passed_trials` assertions in integration tests after modifying FSM compiler rules.

## 11. Sample Workflow Verification Checklist

- Every skill folder contains a valid `*/SKILL.md` with frontmatter `name` and `description`.
- Level 1 indexing scans metadata only without reading full skill bodies.
- Level 2 phase compilation selects only skills relevant to the active `--intent`.
- `Generator != Critic` separation verified structurally on every compiled chain.
- Two-tier mutation gate blocks unverified mutating steps before review passes.
- StateFuzz walk verifier executes `>= 200` trials (`500` via `skill-chain fuzz`).
- CLI and `skill-chain-mcp` enforce the `<= 8,000`-character output ceiling.
- `--json` outputs remain parseable by downstream CI/CD and agent harnesses.
- `summary --json` reports accurate counts for `200+` skill libraries.
- `run()` returns `result.status == "SUCCESS"` only when all gates pass.
- `result.statefuzz.passed_trials` matches the configured trial count on success.
- Zero network egress during local directory indexing or FSM fuzzing.
- Zero mutation of source `SKILL.md` files during compilation.
- Compatible with Claude Code and other `SKILL.md`-aware coding agents.
- Graceful error reporting on malformed frontmatter or missing directories.
- Clear distinction between planning (`skill-chain`) and execution (host agent).
- Documentation stays synchronized with live CLI flags and MCP tool names.
