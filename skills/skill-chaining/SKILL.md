---
name: skill-chaining
type: Skill
description: Use when composing large skill directories (200+ SKILL.md modules) into StateFuzz-verified multi-phase chains with Generator!=Critic separation and <=8000-char output compaction.
version: 0.1.0
status: stable
tags: [skill-chaining, statefuzz, fsm, dag, orchestration]
---

# Skill: Skill Chaining

Run `skill-chain --skills-dir ./skills run "<task>" --intent auto` to discover complementary and adversarial skills and verify execution via 200-trial StateFuzz walks.
