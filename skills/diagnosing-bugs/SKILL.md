---
name: diagnosing-bugs
description: Systematically diagnose hard, unclear, intermittent, or performance bugs using reproducible evidence, minimisation, falsifiable hypotheses, instrumentation, and regression verification. Do not use the full workflow for trivial failures with an obvious verified cause.
disable-model-invocation: true
---

# Diagnosing Bugs

Diagnose bugs from evidence rather than from the first plausible explanation.

Use the full workflow for bugs that are unclear, intermittent, cross-layer, performance-related, difficult to reproduce, or have already resisted a straightforward fix.

For simple failures with an obvious cause supported directly by evidence, use the shorter path described below.

## Read project context

Before changing code, inspect relevant repository instructions and architecture documentation when they exist, such as:

- AGENTS.md;
- CLAUDE.md;
- ADRs;
- architecture documentation;
- CONTEXT.md;
- nearby tests.

Do not read unrelated documentation.

## Short path for straightforward failures

If the failure has an obvious cause directly supported by evidence:

1. Reproduce or otherwise verify the failure.
2. Identify the concrete cause.
3. Apply the smallest correct fix.
4. Add or update a regression test when it provides useful protection.
5. Run the relevant verification.
6. Confirm that the original symptom is gone.

Do not construct an elaborate diagnostic harness merely to satisfy the process.

## Full diagnostic workflow

### 1. Build a feedback loop

Find the shortest practical way to observe the exact reported failure.

Prefer, roughly in this order:

1. an existing failing test;
2. a new focused test;
3. a CLI invocation;
4. an HTTP request;
5. a small reproduction script;
6. a captured/replayed input;
7. a minimal throwaway harness;
8. a repeat loop for intermittent failures;
9. a benchmark or profiler for performance problems.

The signal must represent the user's actual symptom, not merely a nearby exception.

Tighten the loop when possible:

- make it faster;
- make it deterministic;
- remove unrelated setup;
- assert the specific symptom.

For intermittent bugs, improve reproduction probability instead of demanding perfect determinism.

### 2. Reproduce and minimise

Reproduce the failure.

Then reduce the scenario while preserving the failure:

- input;
- configuration;
- participating modules;
- data;
- sequence of calls;
- environment assumptions.

Prefer the smallest scenario that still demonstrates the real bug.

### 3. Form hypotheses

Generate several plausible explanations before committing to one.

Rank them by:

- consistency with the evidence;
- simplicity;
- recent relevant changes;
- probability given the architecture.

Every serious hypothesis must be falsifiable.

State what observation would support or reject it.

Avoid changing multiple independent variables at once.

### 4. Instrument selectively

Collect only evidence that separates competing hypotheses.

Prefer:

1. debugger or REPL inspection;
2. targeted logging;
3. metrics, traces, query plans, or profilers when appropriate.

Do not add broad logging and then search for something interesting.

Temporary instrumentation must be easy to identify and remove.

### 5. Fix the cause

Fix the root cause rather than merely suppressing the observed symptom.

Keep the change as small as practical.

Do not perform unrelated refactoring while diagnosing the bug unless the architecture itself prevents a correct fix.

### 6. Lock in the regression

When a meaningful test seam exists:

1. create a regression test that demonstrates the real failure;
2. verify that it fails before the fix when practical;
3. verify that it passes after the fix.

Do not add a shallow or artificial regression test merely to claim coverage.

### 7. Verify and clean up

Before declaring the bug fixed:

- rerun the original reproduction;
- run the regression test;
- run relevant nearby tests;
- remove temporary instrumentation;
- remove throwaway artifacts;
- check the final diff for accidental changes.

State:

1. observed root cause;
2. evidence supporting it;
3. fix applied;
4. verification performed;
5. remaining uncertainty, if any.
