# Polars Workbench: Concepts and Roadmap

This document captures the working design established during the initial AST
parsing, editor diagnostics, fixture, and built-in I/O work. It distinguishes
the library that exists today from the direction proposed for subsequent
iterations.

## Product intent

Polars Workbench is a Python library for authoring inspectable Polars data
workflows. A workflow looks like ordinary Python, but its function body is a
small declarative language rather than arbitrary executable Python.

The intended authoring experience is:

1. Define ordinary typed Python functions as sources, transforms, and sinks.
2. Wire those operations together in a `@workflow` function.
3. Receive editor diagnostics for invalid workflow syntax before running it.
4. Validate typed context inputs and compile the selected path into an
   inspectable execution plan.
5. Eventually execute that plan with useful results, failures, and
   observability.

The restriction to a small Python subset is deliberate. It makes workflows
possible to inspect, lint, visualize, persist, and execute without running the
workflow function body.

## Mental model

```text
@workflow function
       │
       ▼
shared AST validation ──────► Flake8 diagnostics in the editor
       │
       ▼
validated BaseContext
       │
       ▼
selected conditional path
       │
       ▼
CompiledWorkflow / PlanNode graph
       │
       ▼
future workflow execution
```

Data computation belongs inside operations. The workflow body only describes
dataflow and context-controlled selection.

## Core concepts

### Operation

An operation owns an explicit module-qualified identity, name, kind, callable
signature, and executable implementation. Its identity does not depend on the
executor exposing Python function metadata. The operation decorators adapt
Python functions by extracting their module, name, and qualified name and
passing those values into the operation constructor.

There are three operation kinds:

- **Source**: creates a workflow value and cannot consume another workflow
  value.
- **Transform**: consumes at least one workflow value and produces another.
- **Sink**: consumes at least one workflow value and terminates a branch of the
  graph.

The `@source`, `@transform`, and `@sink` decorators declare these roles. Calling
an operation while ordinary Python is executing raises an authoring error;
calls inside a workflow are declarations interpreted from its AST. Execution
uses the operation's `execute(...)` method.

### Workflow

A workflow is a synchronous Python function decorated with `@workflow`. It
takes exactly one positional context parameter annotated with a `BaseContext`
subclass. Workflow definitions are conventionally annotated as returning
`None`; statements that return values are outside the supported grammar.

The workflow function body is never executed to discover the graph. Its source
is parsed and validated when the workflow is defined.

### Context

`BaseContext` is a Pydantic model with unknown fields forbidden. It is the sole
source of runtime configuration available to workflow wiring.

Context fields may supply operation arguments and choose conditional paths.
They should contain configuration and external values, not intermediate
dataframes.

### Workflow value

Assigning a source or transform call creates a named workflow value. During
compilation, a workflow value becomes a `NodeOutput` reference to the producing
plan node. Aliasing an earlier value is allowed and does not create a new node.

### Compiled workflow

`Workflow.compile(inputs)` validates context inputs and returns a
`CompiledWorkflow`. It contains:

- ordered `PlanNode` objects for the selected path;
- IDs of the selected sink nodes;
- bindings from operation IDs to executable operations;
- the validated context snapshot;
- source locations for every node.

Compilation does not execute any operation.

## Module seams

The design currently has four useful seams:

1. **Operation declaration** — decorators hide operation metadata, declarative
   authoring behavior, and eventual execution behind a small callable-like
   interface.
2. **AST validation** — `WorkflowAstValidator` owns the workflow grammar. Both
   runtime parsing and Flake8 use this implementation.
3. **Workflow compilation** — `Workflow.compile(...)` turns typed context plus
   source code into a selected plan.
4. **File operation adapters** — the built-in CSV, Parquet, and Excel sources
   and sinks provide a curated interface over Polars file I/O.

The shared validator is especially important for locality: a grammar rule is
implemented once and is enforced both in the editor and when the workflow is
defined.

## Supported workflow grammar

A workflow may contain an optional function docstring followed by these
statements:

- `name = operation(...)`
- `alias = earlier_workflow_value`
- a standalone sink call
- `if`/`else` blocks using supported context conditions

Operation calls must use direct names, normally imported with `from ... import
operation`. Method calls and module attribute calls are not part of the
workflow language.

Operation arguments may contain:

- earlier workflow values;
- direct context fields such as `ctx.input_path`;
- JSON-compatible constants: `None`, booleans, numbers, and strings;
- lists, tuples, and dictionaries composed from supported values;
- unary positive or negative numeric literals.

Conditions may contain:

- boolean literals;
- direct context fields;
- `not`, `and`, and `or`;
- comparisons between context fields and supported literals or containers;
- equality, ordering, membership, and identity comparison operators.

Names created in both sides of an `if`/`else` remain available afterward.
Names created in only one branch do not.

## Intentionally unsupported Python

The following constructs are rejected rather than executed implicitly:

- loops, `try`, `with`, `match`, `return`, `yield`, and arbitrary expression
  statements;
- arbitrary calls such as `print(...)`;
- method or module-attribute operation calls;
- nested calls inside operation arguments;
- starred positional arguments and expanded keyword arguments;
- comprehensions and arbitrary operators in argument values;
- indirect or chained context access;
- assigning the result of a sink;
- leaving a source or transform result unassigned;
- passing workflow values into sources;
- transforms or sinks with no workflow-value input.

This division keeps orchestration in the workflow and unrestricted computation
inside normal operation functions.

## Compilation semantics

The compiler interprets only the branch selected by the validated context. It
emits nodes in dependency-safe encounter order and replaces references to
earlier workflow values with `NodeOutput` objects.

Node IDs are based on assignment targets or operation names and receive numeric
suffixes when repeated. Each operation ID is based on its module and qualified
name. A selected path must contain at least one sink.

Arguments and keyword arguments are retained on the plan. Workflow values may
appear inside supported lists, tuples, and dictionaries, and `PlanNode.inputs`
recursively discovers those dependencies.

## Diagnostics

Every known AST failure is represented by a dedicated `WorkflowAstError`
subclass. Each concrete failure owns one unique, stable-looking diagnostic
code, its message construction, and its source AST node. The
`WORKFLOW_AST_FAILURES` catalog makes the complete set discoverable and tests
prevent omitted subclasses or duplicate codes.

Codes are grouped by concern:

| Range | Concern |
| --- | --- |
| `PWB1xx` | Workflow statements and assignment structure |
| `PWB2xx` | Operation calls and argument syntax |
| `PWB3xx` | Workflow-value and context references |
| `PWB4xx` | Operation placement and graph inputs |
| `PWB5xx` | Operation callable signatures |
| `PWB6xx` | Context conditions |
| `PWB7xx` | Workflow function definitions |

Runtime parsing converts these failures to `WorkflowSyntaxError` with an
absolute source location. The Flake8 adapter converts the same failures to
editor diagnostics.

## Editor feedback and static analysis

The packaged Flake8 plugin registers the `PWB` diagnostic family and reuses the
shared AST validator. It indexes local workflow decorators, operation
decorators, operation signatures, imports, and locally declared context fields.

Static analysis is intentionally conservative across module seams. An imported
name may be an operation, but a single-file Flake8 AST cannot prove its kind or
signature. Runtime validation has access to the function namespace and performs
the exact check.

The library repository uses Ruff as its linter. Flake8 is packaged as an
adapter for user projects and is installed in the separate example user
workspace for editor testing.

## Built-in Polars file operations

The library currently includes these ready-made adapters:

- sources: `read_csv`, `read_parquet`, and `read_excel`;
- sinks: `write_csv`, `write_parquet`, and `write_excel`.

They expose a curated set of common options in their retained callable
signatures rather than duplicating the entire Polars interface. CSV, Parquet,
and Excel round-trip tests exercise the real Polars implementation. Excel
support includes the required Calamine and XlsxWriter dependencies.

## Testing strategy

Workflow programs used by tests live as real Python files under
`tests/fixtures`, not as strings embedded in tests.

- `tests/fixtures/flake8` contains source-only examples with documented
  expected diagnostics.
- `tests/fixtures/workflow` contains importable valid workflows and modules
  expected to fail during decoration.
- Deliberately invalid fixtures are excluded from standalone Ruff, Pyright, and
  ty discovery because their errors are test inputs.
- Parser tests compile multiple context paths and assert nodes, inputs,
  bindings, sinks, and source behavior.
- Built-in I/O tests perform real CSV, Parquet, and Excel round trips.

The sibling `polars-workbench-user` workspace acts as an integration sandbox.
It contains passing and failing editor examples, a larger conditional workflow,
custom Polars transforms, and representative CSV and Parquet inputs.

## Current boundaries

The current implementation validates and compiles workflows, but it is not yet
a workflow runtime. In particular, it does not yet provide:

- plan execution through a public workflow method;
- run state, operation results, or structured execution failures;
- retries, caching, concurrency, cancellation, or resumability;
- graph or run persistence;
- dataframe schema compatibility checks between operations;
- stable versioning guarantees for plan or diagnostic formats;
- complete cross-module information in the Flake8 adapter.

The operation wrappers also currently expose permissive `*args` and `**kwargs`
call types to type checkers. The underlying callable signatures are retained
for AST validation, but preserving them in the operation wrapper's static type
is still needed for the strongest LSP experience.

## Design principles going forward

- Keep the workflow language small, declarative, and explicitly documented.
- Put computation in operations and orchestration in workflows.
- Validate as early as possible: editor first, definition time second, context
  compilation third.
- Use the shared AST validator as the single source of grammar truth.
- Give each actionable failure its own diagnostic identity.
- Preserve source locations and operation identities through compilation and
  execution.
- Prefer a curated, stable built-in interface over shallow mirrors of every
  Polars option.
- Add a new adapter seam only when a second implementation genuinely needs to
  vary there.

## Roadmap

### 1. Harden authoring and diagnostics

- Preserve decorated callable parameters with `ParamSpec` so LSPs validate
  operation arguments directly.
- Add one focused source fixture for every diagnostic subclass.
- Document the diagnostic catalog and decide when codes become compatibility
  guarantees.
- Improve imported-operation analysis if it can be done without importing or
  executing user modules in Flake8.
- Define and test the behavior of closures, aliases, duplicate operation IDs,
  and source retrieval failures.

### 2. Add minimal local execution

The next major slice should execute the selected compiled plan sequentially:

1. Validate and compile context inputs.
2. Visit plan nodes in their existing dependency-safe order.
3. Recursively replace each `NodeOutput` in arguments and containers with the
   producing node's result.
4. Invoke the bound operation implementation.
5. Retain transform outputs until their consumers finish.
6. Record sink completion and return a structured run result.
7. Wrap failures with the plan node, operation identity, and source location.

The preferred public interface is `Workflow.run(inputs)`. Compilation remains
available for inspection through `Workflow.compile(inputs)`. A separate public
executor abstraction should wait until there are at least two real execution
implementations.

Acceptance for this slice should include executing the complex example in the
user workspace against its real CSV and Parquet inputs and producing Parquet,
CSV, Excel, and audit outputs for the selected context.

### 3. Add run observability

- Define run, node, and failure records.
- Capture node status, timestamps, duration, and sanitized arguments.
- Provide callbacks or events without coupling operations to a UI.
- Add dry-run and plan-rendering output based on `CompiledWorkflow`.
- Make partial progress and sink outcomes visible when a run fails.

### 4. Make plans reproducible

- Define a versioned serializable plan representation.
- Decide how operation versions and code changes affect identity.
- Persist validated context and source provenance safely.
- Define compatibility and migration rules before treating saved plans as a
  durable format.

### 5. Improve execution deliberately

Only after sequential execution semantics are stable:

- execute independent nodes concurrently;
- add retries and timeout policies around operations;
- add caching or materialization with explicit keys and invalidation rules;
- support cancellation and resumability;
- model resource requirements if real workloads demand them.

### 6. Grow the operation ecosystem

- Extend the file adapters based on demonstrated user needs.
- Consider lazy Polars sources and transforms as a distinct execution model.
- Add database or object-storage adapters only with clear credential and
  lifecycle interfaces.
- Keep project-specific transforms in user code rather than growing a broad,
  shallow utility collection in the library.

## Open decisions

- Whether eager `DataFrame`, lazy `LazyFrame`, or both should be first-class
  workflow values.
- What information `Workflow.run(...)` returns for sink-only workflows.
- How operation output types and dataframe schemas should participate in graph
  validation.
- Which diagnostic and compiled-plan fields are public compatibility contracts.
- Whether execution should release intermediate results after their last
  consumer to reduce memory usage.
- How secrets and non-JSON context values should be represented in persisted
  runs without leaking them into plans or logs.
