# skill-chaining

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](pyproject.toml)
[![MCP: stdio](https://img.shields.io/badge/MCP-stdio-10b981.svg)](README.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**`skill-chaining`** composes large agent skill libraries (`200+` `SKILL.md` modules and pack manifests) into StateFuzz-verified multi-phase DAG and FSM pipelines with enforced `Generator != Critic` separation, two-tier mutation gating, and compact `<= 8,000`-character outputs saving up to ~95% of context tokens.

## The Problem

Stuffing dozens of `SKILL.md` files into an agent prompt causes context rot, silent role collisions, and self-grading loops where the same skill both writes and approves a patch.

```text
  skills/*/SKILL.md (200+ modules)
        |
        +--> SkillChainOrchestrator.from_directory()
        |      |-- DAG/FSM compiler (Generator != Critic + 2-tier mutation gate)
        |      +-- StateFuzz walk verifier (e.g., 200-500 trials)
        |
        +--> compact execution plan (<= 8,000 chars) via CLI / Python / MCP
```

## Quickstart

```bash
# 1. Index a directory of */SKILL.md modules and packs
skill-chain --skills-dir ./skills summary --json

# 2. Compile and StateFuzz-verify a multi-skill workflow
skill-chain --skills-dir ./skills run "Audit auth security and refactor module" --intent refactoring

# 3. Fuzz an embedded Markdown plan FSM (500 walks)
skill-chain fuzz ./docs/spec.md --trials 500 --json

# 4. Run stdio MCP server
skill-chain-mcp --skills-dir ./skills
```

```python
from pathlib import Path
from skill_chaining import SkillChainOrchestrator

orch = SkillChainOrchestrator.from_directory(Path("./skills"))
result = orch.run("Research design patterns and verify implementation", intent="implementation")
assert result.status == "SUCCESS"
assert result.statefuzz.passed_trials == 200
```

## Installation

```bash
pip install skill-chaining
```

## CLI & MCP

| Interface | Command | Purpose |
| :--- | :--- | :--- |
| CLI Summary | `skill-chain --skills-dir ./skills summary --json` | Index `*/SKILL.md` modules and pack manifests |
| CLI Run | `skill-chain --skills-dir ./skills run "<task>" --intent <name>` | Compile and StateFuzz-verify a multi-skill workflow |
| CLI Fuzz | `skill-chain fuzz ./docs/spec.md --trials 500 --json` | Fuzz an embedded Markdown plan FSM |
| MCP Server | `skill-chain-mcp --skills-dir ./skills` | Expose skill-chaining tools over stdio MCP |

## Benchmarks

`skill-chaining` emits compact `<= 8,000`-character outputs, saving up to ~95% of context tokens compared to raw multi-skill prompt concatenation, and verifies compiled pipelines across 200–500 StateFuzz trials before execution.

## Competitive Comparison Matrix

| Capability | `skill-chaining` | `LangGraph` | `CrewAI` | `AutoGen` |
| :--- | :---: | :---: | :---: | :---: |
| Indexes `200+` `SKILL.md` modules directly | Yes | No | No | No |
| Enforced `Generator != Critic` separation | Yes | Manual | Manual | Manual |
| StateFuzz-verified DAG/FSM compilation | Yes | No | No | No |
| `<= 8,000`-char hook/context budget cap | Yes | No | No | No |

## When NOT to Use

- Single-skill or trivial one-shot prompts where chaining adds unnecessary latency.
- Workflows that explicitly disallow independent critique or verification stages.

## Docs & Verification

- [Architecture](docs/ARCHITECTURE.md)
- [Competitive Research](docs/COMPETITIVE_RESEARCH.md)

## License

MIT License. See [LICENSE](LICENSE) for full terms.
