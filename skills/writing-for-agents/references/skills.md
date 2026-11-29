# Writing Skills

A skill should change the agent's behavior for a specific reusable task.

## Scope

Give each skill one clear job.

Do not create a catch-all workflow that activates for unrelated tasks.

## Description

The description is routing metadata.

It should explain:

- what the skill does;
- when it should activate;
- important boundaries when necessary.

Keep it concise and discriminating.

Do not stuff the full workflow into the description.

## Progressive disclosure

Keep the essential workflow in SKILL.md.

Move conditional or substantial detail into references.

Use scripts only when deterministic execution or repeated mechanical logic provides real value.

Do not create supporting directories merely because the format permits them.

## Invocation

Prefer automatic invocation when:

- the workflow safely improves ordinary work;
- timing does not require user judgement;
- accidental activation has low cost.

Prefer explicit-only invocation when:

- the user should control timing;
- the workflow is an audit, review, interview, deployment, mutation, or other deliberate operation;
- automatic activation would create excessive process.

For cross-agent explicit-only skills:

Claude Code:

`disable-model-invocation: true`

Codex:

`agents/openai.yaml` with:

policy:
  allow_implicit_invocation: false

## Context cost

Name and description may be available before invocation.

The full SKILL.md is loaded when invoked.

Keep the entry point concise.

A skill should contain non-obvious reusable guidance, not generic reminders.

## Completion criteria

When a workflow has multiple steps, define observable completion criteria.

Avoid vague instructions such as "be thorough" when a concrete condition can be stated.

## Maintenance

When a real use reveals a failure:

1. determine whether the failure is general;
2. fix the narrowest relevant instruction;
3. avoid accumulating special-case rules;
4. remove stale instructions when behavior changes.
