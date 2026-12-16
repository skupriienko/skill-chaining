# Universal Skill Workflows (4 Modalities)

`skill-chaining` organizes reusable multi-skill pipelines across four modalities:

1. **Universal (`universal`)**: High-frequency foundational loops (`Spec -> Build -> Critique -> Verify`, `Diagnose -> Reproduce -> Fix -> Regression Test`, `Deep Research -> Evidence Audit -> Eloquence Brief`, `Verify -> Security Gate -> Eloquence Notes -> Release`).
2. **Usual (`usual`)**: Everyday engineering, documentation, PR review, and postmortem workflows.
3. **Possible (`possible`)**: Exploratory, divergent, parallel-swarm, or legacy modernization paths.
4. **Desired (`desired`)**: Gold-standard formal TDD + StateFuzz + mutation + continuous Kaizen + publication-grade eloquence workflows.

## Mandatory Terminal Eloquence Rule

Whenever a workflow produces **public** or **human-facing** output (`human_facing=True`, `intent` in `{documentation, release, communication, publishing}`, or public/human cues), an eloquence/communication skill is placed in the last two steps (`chain[-2:]`) and verified by `SkillStateFuzzValidator` (`eloquence_gate_ok == True`).
