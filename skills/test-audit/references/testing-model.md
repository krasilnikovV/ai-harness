# Testing Model

Use this classification when auditing backend tests.

The goal is not to maximise test count. The goal is to obtain high confidence from tests placed at useful architectural boundaries.

## Unit tests

Unit tests verify domain or application behavior through a narrow public interface.

Typical targets:

- domain objects;
- pure functions;
- application/use-case services;
- policy and decision logic.

Properties:

- fast;
- deterministic;
- no real database;
- no real network;
- no external service;
- no dependency on application startup.

Replace external ports or architectural boundaries with fakes, stubs, or mocks when necessary.

Mocking internal implementation details is a smell.

Prefer asserting observable behavior.

Interaction assertions are appropriate when the interaction itself is part of the contract, for example verifying that a use case invokes an output port with specific semantic data.

## Component tests

Component tests verify one application boundary in-process while replacing deeper architectural dependencies.

For a FastAPI backend, a typical component test may:

1. send a request through TestClient or AsyncClient;
2. exercise real routing;
3. exercise request parsing and validation;
4. exercise dependency wiring relevant to the endpoint;
5. exercise authentication/authorization when relevant;
6. exercise HTTP-to-application mapping;
7. replace the application/use-case boundary or external services;
8. assert status code and response contract;
9. optionally assert the semantic call made to the mocked boundary.

A component test does not need to run the real database merely to prove that HTTP routing and application wiring work.

Do not retest domain or use-case behavior exhaustively through HTTP when that behavior is already covered at the unit seam.

## Integration tests

Integration tests verify adapters against the real technology they integrate with.

Typical examples:

- repository against a real PostgreSQL test database;
- SQLAlchemy mappings and queries;
- database transactions and constraints;
- Redis adapter against real Redis when its real behavior matters;
- serialization or protocol adapters where the real library behavior is relevant.

The defining property is interaction with the real integration boundary, not whether the dependency happens to run inside a container.

Repository integration tests should verify behavior that mocks cannot reliably prove:

- mapping;
- queries;
- constraints;
- transaction semantics;
- database-specific behavior.

## End-to-end / system tests

Do not require end-to-end or full-system tests by default.

A backend can obtain strong confidence from the combination of:

- component tests for HTTP/application boundaries;
- unit tests for application and domain logic;
- integration tests for infrastructure adapters.

Recommend a broader end-to-end test only when there is a concrete risk that the existing seams cannot cover.

## General principles

Prefer testing behavior through stable interfaces.

Avoid tests coupled to private implementation details.

Do not duplicate the same behavior at every level without a concrete reason.

A higher-level test is justified when it covers meaningful integration behavior that lower-level tests cannot prove.

Mocks should replace architectural boundaries, not arbitrary internal functions.

Fixtures should represent reusable setup or domain vocabulary rather than hide the important part of a test.

Move broadly reusable fixtures to an appropriate conftest.py.

Keep narrowly scoped fixtures close to the tests that use them.

Do not extract a fixture merely because two lines happen to repeat.
