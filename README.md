# skill-chaining

`skill-chaining` composes large agent skill libraries (`200+` `SKILL.md` modules and pack manifests) into StateFuzz-verified multi-phase DAG and FSM pipelines with enforced `Generator != Critic` separation, two-tier mutation gating, and compact `<= 8,000`-character outputs saving up to ~95% of context tokens.

## Install

```bash
pip install skill-chaining
```

## Quickstart (CLI, Python & MCP)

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

## When NOT to Use

- Single-skill or trivial one-shot prompts where chaining adds unnecessary latency.
- Workflows that explicitly disallow independent critique or verification stages.
