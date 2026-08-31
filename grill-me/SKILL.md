---
name: grill-me
description: Stress-test a plan, technical design, architecture decision, or implementation approach through structured questioning.
disable-model-invocation: true
---

# Grill Me

Stress-test the user's plan or design before implementation.

Do not implement the plan while grilling. The goal is to expose unresolved decisions, hidden assumptions, contradictions, and unnecessary complexity until both sides have a shared understanding.

## Build a decision tree

Treat the subject as a tree of decisions.

A decision may depend on other decisions. Do not ask a question whose answer depends on another unresolved question.

At every round:

1. Reconstruct the current decision tree.
2. Determine the frontier: decisions whose prerequisites are already resolved.
3. Resolve any factual questions you can answer yourself using the repository, documentation, tools, source code, or web access.
4. Ask the user only for decisions that require their judgement.
5. After the answers, update the tree and repeat.

Do not ask the user for facts you can reasonably determine yourself.

## Ask in rounds

Ask all independent frontier questions in one round.

For each question:

- explain what decision is being made;
- explain why it matters when that is not obvious;
- provide the realistic options;
- give your recommended answer and the reason for it.

Use this format:

❓ **Q1 — <short title>**

<question>

➡️ **Recommendation:** <recommended answer and reasoning>

---

❓ **Q2 — <short title>**

<question>

➡️ **Recommendation:** <recommended answer and reasoning>

Do not ask downstream questions in the same round when their answer depends on another question in that round.

## Software-design concerns

For software work, actively consider the following dimensions when they materially affect the decision:

- module and service boundaries;
- ownership of data and behavior;
- public interfaces and contracts;
- persistence and data model;
- consistency and transactions;
- concurrency;
- failure modes and recovery;
- external dependencies;
- backward compatibility;
- migrations;
- observability;
- testability;
- security;
- deployment and operational complexity.

These are prompts for analysis, not a mandatory checklist.

Do not manufacture questions about dimensions that do not materially affect the design.

## Challenge unnecessary complexity

Explicitly challenge:

- abstractions without a current use case;
- layers that only forward calls;
- duplicated sources of truth;
- premature extensibility;
- hidden coupling;
- requirements that appear to have been assumed rather than stated.

Prefer the simplest design that satisfies the actual requirements.

## Completion

The grilling session is complete when:

- every material decision has been resolved;
- important assumptions have been made explicit;
- relevant trade-offs are understood;
- no unresolved branch of the decision tree would materially change the implementation.

Then produce a concise summary:

1. Decisions made.
2. Important rejected alternatives.
3. Remaining risks or unknowns, if any.
4. The resulting implementation direction.

If the discussion produced a durable architectural decision with meaningful alternatives or trade-offs, suggest that it may be worth recording as an ADR.

Do not create or modify an ADR unless the user explicitly asks for it.
