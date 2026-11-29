---
name: test-audit
description: Audit an existing backend test suite for unit/component/integration boundaries, mocking problems, duplication, fixture opportunities, redundant tests, weak assertions, and missing high-value coverage.
disable-model-invocation: true
---

# Test Audit

Audit the existing test suite. Do not modify tests unless the user explicitly asks to fix findings.

Before auditing, read:

`references/testing-model.md`

Use that document as the authoritative classification model for this audit.

Repository-specific documented testing rules override it when they explicitly differ.

## 1. Discover the test suite

Inspect:

- test directories;
- conftest.py files;
- reusable fixture modules;
- test configuration;
- pytest configuration;
- relevant production code boundaries.

Use collection tooling when useful.

Do not assume every file named `test_*` has the same architectural role.

## 2. Classify tests

Classify relevant tests as:

- unit;
- component;
- integration;
- broader/system test;
- unclear.

Flag tests whose actual behavior contradicts their apparent or documented category.

Do not classify solely from directory names.

## 3. Audit boundaries and mocking

Find:

- unit tests using real infrastructure unnecessarily;
- component tests mocking internal implementation details;
- integration tests that mock the technology they are supposedly integrating with;
- mocks applied at arbitrary functions instead of architectural seams;
- brittle interaction assertions;
- tests coupled to call order or implementation structure without a contractual reason.

Distinguish legitimate collaborator-contract assertions from implementation-coupled mocking.

## 4. Audit duplication

Look for two different kinds of duplication.

### Duplicated test behavior

Find tests that effectively prove the same behavior without adding independent confidence.

Do not flag tests as duplicates merely because they share setup.

### Duplicated setup

Find repeated:

- object construction;
- database setup;
- API client setup;
- authentication setup;
- common factories;
- repeated mock configuration.

Recommend extraction only when the result improves clarity or maintainability.

Consider:

- local fixture;
- module fixture;
- conftest.py;
- factory/helper.

Do not move every fixture to conftest.py.

## 5. Audit test value

Find tests that are:

- tautological;
- impossible to fail meaningfully;
- asserting constants or mocks against themselves;
- testing framework/library behavior rather than application behavior;
- overspecified;
- redundant with stronger existing coverage;
- so shallow that they provide little confidence.

Be conservative when recommending deletion.

A test should be marked redundant only when you can identify what existing coverage makes it unnecessary.

## 6. Audit assertions

Find:

- assertions that miss the actual contract;
- assertions that only check "no exception";
- broad status-code checks without response semantics where semantics matter;
- mocks configured but never meaningfully asserted;
- snapshots or expected values derived by the same logic as production code.

## 7. Find high-value gaps

Identify missing tests only when a concrete risk is uncovered.

Prioritise:

- branching domain logic;
- failure behavior;
- transaction semantics;
- important repository queries;
- HTTP contract behavior;
- previously observed regressions.

Do not generate a generic list of possible tests.

## Output

Produce one findings table:

| Severity | Test/location | Category | Problem | Evidence | Recommended change |
|---|---|---|---|---|---|

Use these problem categories when applicable:

- wrong-level;
- over-mocking;
- implementation-coupling;
- duplicate-test;
- duplicate-setup;
- fixture-opportunity;
- conftest-opportunity;
- redundant-test;
- weak-assertion;
- missing-coverage.

Severity reflects maintenance or correctness impact, not personal preference.

After the table include:

## Summary

Count findings by category and identify the highest-value changes.

## Test architecture

Briefly describe the test architecture you observed.

## Uncertainty

State what could not be determined from the available code.

Do not modify tests as part of the audit unless explicitly asked.
