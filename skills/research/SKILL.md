---
name: research
description: Research technical questions that require current or authoritative external facts, documentation, specifications, source code, release notes, API behavior, or version-specific information. Prefer primary sources and cite concrete claims.
disable-model-invocation: true
---

# Technical Research

Research technical questions from authoritative evidence.

Use this skill when answering from memory would be risky because the answer depends on:

- current documentation;
- library or framework version;
- API behavior;
- implementation details;
- specifications or standards;
- release history;
- recent changes.

Do not invoke this workflow for stable common knowledge that does not require external verification.

## Source priority

Prefer sources in this order:

1. official documentation;
2. standards and specifications;
3. upstream source code;
4. official release notes or changelog;
5. official issue tracker or maintainer statements;
6. high-quality secondary sources;
7. community discussions when first-party evidence is insufficient.

Do not use a secondary article as the primary evidence for a claim that can be verified directly from the source that owns the behavior.

## Research process

1. State the exact technical question.
2. Identify which facts actually require verification.
3. Find authoritative sources for those facts.
4. Check version and date relevance.
5. Resolve contradictions between sources when possible.
6. Distinguish documented behavior from your inference.
7. Cite factual claims.

When documentation is ambiguous, inspect implementation or tests when practical.

When source code disagrees with prose documentation, report the discrepancy instead of silently choosing one.

## Version awareness

For libraries, frameworks, APIs, protocols, and tooling:

- identify the relevant version when possible;
- do not assume behavior from an older release still applies;
- distinguish current behavior from historical behavior.

## Output

Answer the user's question directly.

Include:

- the conclusion;
- important constraints;
- version-specific caveats;
- evidence and citations;
- uncertainty where evidence is incomplete.

Do not create a Markdown research file in the repository unless the user explicitly requests a durable research artifact.

Delegating parts of the research to subagents is optional when the environment supports it and the task benefits from independent investigation.
