# Skill-Chaining Specification

1. Scan `*/SKILL.md` directories and optional `packs.yaml` manifests into a DAG-safe `SkillMesh`.
2. Enforce all 7 StateFuzz invariants plus `Generator != Critic`, Two-Tier `MUTATION_GATE`, and $L_c \le L_d$ cost-capability bounds.
3. Accelerate cycle detection, Kahn topological sort, and seeded FSM fuzz walks via `#![forbid(unsafe_code)]` Rust (`skill-chain-rs`) with pure-Python fallback.
4. Bound CLI and MCP outputs to `<= 8,000` characters.

```yaml
states:
  - discover_s
  - plan_s
  - execute_s
  - critique_s
  - verify_s
  - synthesize_s
  - halt_s
start: discover_s
terminals:
  - synthesize_s
  - halt_s
transitions:
  - { from: discover_s, to: plan_s }
  - { from: plan_s, to: execute_s }
  - { from: execute_s, to: critique_s }
  - { from: critique_s, to: execute_s }
  - { from: critique_s, to: verify_s }
  - { from: verify_s, to: synthesize_s }
  - { from: discover_s, to: halt_s }
  - { from: plan_s, to: halt_s }
  - { from: execute_s, to: halt_s }
  - { from: critique_s, to: halt_s }
  - { from: verify_s, to: halt_s }
```
