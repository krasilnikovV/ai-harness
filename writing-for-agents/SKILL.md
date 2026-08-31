---
name: writing-for-agents
description: Create, audit, or simplify instructions consumed by coding agents, including SKILL.md, AGENTS.md, CLAUDE.md, and agent-facing reference documents.
disable-model-invocation: true
---

# Writing for Agents

Create or improve instructions that another coding agent will consume.

First determine the target document type.

For a skill, read:

`references/skills.md`

For always-loaded project instructions such as AGENTS.md or CLAUDE.md, read:

`references/agent-instructions.md`

Read only the reference relevant to the current task.

## Shared principles

Keep one source of truth for each rule.

Remove instructions that merely restate behavior a capable coding agent already follows reliably.

Preserve project-specific constraints, architectural decisions, operational invariants, and non-obvious conventions.

Do not duplicate facts that the agent can cheaply discover from:

- configuration;
- package metadata;
- command help;
- obvious directory structure;
- source code.

Prefer instructions that describe the desired behavior rather than long lists of prohibited behavior.

Use conditional references for details that matter only to some tasks.

Keep frequently loaded text smaller than rarely loaded reference material.

Avoid universal rules created solely in response to one historical failure unless the underlying rule is actually general.

After editing, audit the result for:

- duplication;
- contradictions;
- stale facts;
- unnecessary detail;
- vague instructions;
- accidental expansion of scope;
- unnecessary context cost.

Do not make unrelated changes to the target repository.
