# Always-loaded Agent Instructions

AGENTS.md, CLAUDE.md, and similar project instructions are expensive because they may be loaded for ordinary requests.

Every rule should justify being present across the tasks to which the file applies.

## Good candidates

Keep information that the repository does not communicate reliably by itself:

- architectural constraints;
- important workflow conventions;
- unusual test strategy;
- tool-selection rules;
- required verification;
- safety or operational invariants;
- reasons behind non-obvious decisions.

## Poor candidates

Avoid restating:

- dependency versions visible in configuration;
- obvious directory structure;
- normal language conventions;
- generic coding best practices;
- commands trivially discoverable from package scripts or help output.

## One source of truth

Do not maintain the same rule independently in several files.

If detailed guidance applies only to some work, keep a short pointer in the always-loaded file and place the details in a separate document or skill.

The pointer must say when the referenced document should be read.

## Specificity

State actual constraints precisely.

Prefer:

"Use CLI tools for text/file operations; use the IDE semantic index when symbol or type information is required."

over:

"Use the right tool for the job."

Do not turn preferences into mandatory rules without a reason.

## Maintenance

When editing an existing instruction file:

1. preserve still-valid project decisions;
2. remove duplication;
3. remove stale facts;
4. merge overlapping rules;
5. shorten rules without weakening their meaning;
6. check for contradictions with nested instruction files.

The goal is not the shortest possible document.

The goal is the smallest document that still reliably changes agent behavior where necessary.
