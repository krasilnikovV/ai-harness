---
name: handoff
description: Compact the current development session into a concise handoff document so a fresh agent can continue without replaying the full conversation.
disable-model-invocation: true
---

# Handoff

Create a compact handoff for a fresh agent.

The handoff is an index of the current state, not a transcript.

Do not duplicate information already stored in durable artifacts such as:

- specifications;
- ADRs;
- issues;
- commits;
- documentation;
- existing plans.

Reference those artifacts by path, identifier, or URL instead.

## Gather current state

When relevant, inspect:

- current branch;
- git status;
- relevant commits;
- uncommitted changes;
- files currently being worked on;
- tests and verification already run.

Do not include secrets, credentials, tokens, personal information, or large raw command outputs.

## Handoff format

Write:

# Goal

What the session is ultimately trying to achieve.

# Current state

What has already been implemented, investigated, or decided.

# Decisions made

Only decisions that the next agent should not reopen without new evidence.

# Relevant artifacts

Paths or references to:

- code;
- specs;
- ADRs;
- issues;
- documentation;
- important commits.

# Verification performed

Commands or checks already run and their relevant results.

# Known problems

Known bugs, failing tests, uncertainties, or constraints.

# Remaining work

Concrete work still required.

# Next action

The single best next action for a fresh agent.

# Suggested skills

Skills that are likely to help continue the work, if any.

## Destination

If the user specifies an output path, use it.

Otherwise save the handoff outside the repository in the operating system's temporary directory.

Use a descriptive file name such as:

`agent-handoff-<project>-<timestamp>.md`

Tell the user the exact resulting path.

Keep the handoff compact enough for a fresh agent to read immediately.
