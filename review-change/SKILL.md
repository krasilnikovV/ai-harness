---
name: review-change
description: Review a branch, diff, commit range, pull request change, or work-in-progress implementation for correctness, requirements compliance, design problems, and test quality.
disable-model-invocation: true
---

# Review Change

Review code changes as a reviewer. Do not modify the code unless the user explicitly asks to fix findings.

## Establish the review scope

If the user supplied a commit, branch, tag, merge-base, or other fixed point, use it.

Otherwise determine the repository's default branch and review the current work against its merge-base.

Report the chosen comparison point before presenting findings.

Inspect:

- the diff;
- relevant surrounding code;
- repository instructions;
- originating task, issue, specification, or ADR when available;
- relevant tests.

Do not review the changed lines in isolation when understanding surrounding behavior is necessary.

## Review axes

### Correctness

Look for concrete defects such as:

- wrong behavior;
- incorrect assumptions;
- edge cases that break the implementation;
- state-management errors;
- transaction problems;
- concurrency problems;
- error-handling defects;
- resource leaks;
- security-relevant mistakes.

### Requirements

Compare the implementation with the task or specification when one exists.

Look for:

- missing requirements;
- partially implemented requirements;
- behavior that contradicts the requirement;
- unnecessary scope;
- speculative features not requested.

Do not invent requirements.

### Design

Look for design problems introduced or exposed by the change:

- unnecessary coupling;
- duplicated logic;
- misplaced ownership;
- abstractions without a concrete need;
- interfaces that expose implementation details;
- layers that only forward calls;
- hard-to-test boundaries;
- surprising side effects.

Treat design findings as judgement calls unless they violate an explicit project rule.

Repository-specific architecture rules override generic preferences.

### Tests

Evaluate whether the tests provide useful confidence in the changed behavior.

Look for:

- missing regression coverage;
- tests at the wrong architectural boundary;
- assertions that do not actually verify the intended behavior;
- excessive mocking;
- implementation-coupled tests;
- duplicated tests;
- tests that add little or no independent confidence.

Do not demand a test merely because a line changed.

## Tooling

Use repository-defined linting, type checking, and test commands when they materially help verify a finding.

Do not manually report formatting or lint issues already enforced reliably by project tooling unless they indicate a deeper problem.

## Findings bar

Report only findings that are actionable and materially relevant.

Do not pad the review with compliments, summaries of obvious code, or stylistic preferences.

If no material findings exist, say so.

For each finding include:

- severity: critical, high, medium, or low;
- file and line or smallest relevant location;
- concrete problem;
- why it matters;
- suggested direction for fixing it.

Prefer this table:

| Severity | Location | Finding | Why it matters | Suggested fix |
|---|---|---|---|---|

After the table, include:

## Verification

What you inspected or ran.

## Uncertainty

Anything you could not verify.

Do not claim a finding as certain when the evidence is incomplete.
