# Polars Workbench Local Explorer v1

## Status

Accepted product and architecture specification. Implementation has not begun.

This specification uses the domain language in [`CONTEXT.md`](../CONTEXT.md)
and the decisions in [`docs/adr`](./adr/).

## Outcome

Polars Workbench provides a local, read-only web explorer for the workflows and
decision trees declared in one checked-out repository. Code remains the source
of truth. A user launches the explorer from the installed `polars-workbench`
CLI, navigates complete definitions, follows decision-tree references, and
opens any visible semantic element at its exact source span in VS Code.

## V1 scope

V1 must:

- inspect exactly one Workbench repository per running app;
- discover explicitly configured Python modules and referenced decision trees;
- expose complete workflow and decision-tree definitions without executing
  workflow operations;
- retain all workflow branches, aliases, and conditional outputs;
- render deterministic, non-editable graphs;
- keep graphs synchronized with source changes;
- preserve the last valid discovery result after a later discovery failure;
- navigate from visible elements to verified source spans;
- ship the React application inside the default Python package; and
- work from both a wheel and a clean editable installation without requiring
  Node.js at runtime.

## Non-goals

V1 does not:

- author or modify workflow source;
- collect context inputs;
- compile a context-selected path;
- execute operations or decision trees;
- display dataframes, schemas produced by operations, run state, or run history;
- persist discovery results or UI layout;
- expose a remotely supported or authenticated server;
- promise compatibility for the internal HTTP schema;
- provide static graph export; or
- provide a dedicated documentation renderer.

## System shape

```mermaid
flowchart LR
    CLI["polars-workbench app"] --> Server["FastAPI app"]
    Config["pyproject.toml"] --> CLI
    Server --> Coordinator["Discovery coordinator"]
    Coordinator --> Worker["Short-lived discovery worker"]
    Worker --> Definitions["Workflow and decision-tree definitions"]
    Server --> Browser["Bundled React app"]
    Server --> Editor["VS Code adapter"]
    Browser --> Renderer["xyflow + ELK worker"]
```

The core definition modules, discovery module, server module, and browser
renderer are separate modules with small interfaces. Renderer coordinates,
FastAPI DTOs, and editor behavior must not enter the core definition model.

## Core definition interface

### Shared guarantees

`Workflow.definition` and `DecisionTreeTransform.definition` are the public
consumer interface:

```python
workflow.definition              # WorkflowDefinition
decision_tree.definition         # DecisionTreeDefinition
```

Definitions are immutable and satisfy these invariants:

- they describe declarations rather than executions;
- they contain stable definition IDs and source bindings;
- they contain no public Python `ast` objects;
- they contain no FastAPI, Pydantic transport, xyflow, ELK, or browser types;
- decision-tree definitions contain no executable Polars expressions;
- consumers do not need to inspect decorated callables or private parser state;
- reconstructing a definition does not invoke a workflow operation; and
- existing compilation and execution semantics remain unchanged.

### Definition identity

A top-level definition ID is repository-wide and uses
`module:qualified_name`.

- Workflow IDs derive from the decorated function module and qualified name.
- Decision-tree IDs derive from the declaration caller module and declared
  tree name.
- Display names are separate from IDs.
- Source paths and line numbers are never identities.
- Renaming or moving a definition intentionally changes its ID.
- V1 does not add a separate hand-authored ID.

Every nested node also has an opaque ID unique within one definition. Nested
node IDs need only remain stable for the lifetime of one discovery result;
source bindings provide auditability across results.

### Source spans

Every visible semantic element has a source span:

- source file;
- one-based start line and column;
- one-based, exclusive end line and column; and
- exact source text captured during definition construction.

Workflow spans are derived from the validated workflow syntax tree.
Decision-tree spans are captured during calls to `decision_tree`, `when`,
`then`, and `otherwise`, with syntax-tree lookup used only to find the exact end
of a captured call. Declaration-time capture must also correct the current
decision-tree caller-module identity. An initial declaration span starts at the
function name. A fluent-call span starts at the method name and excludes both
the leading dot and receiver expression. Public columns count source characters,
not UTF-8 bytes.

Source capture is mandatory. If the caller frame or source file is unavailable,
the source cannot be read or parsed, or the expected call cannot be matched
exactly once, declaration raises `DecisionTreeSourceError`. It never returns a
partial decision tree or substitutes a placeholder span.

### Workflow definition

`WorkflowDefinition` contains:

- definition ID, short name, module, docstring, and definition source span;
- the context model identity and read-only context schema; and
- one ordered root `WorkflowBlock`.

A `WorkflowBlock` contains ordered definition nodes. Supported node kinds are:

- `OperationNode`: one source, transform, sink, or decision-tree application;
- `AliasNode`: one source-bound rename of an existing workflow value; and
- `ConditionalNode`: one source condition owning its complete branches.

An `OperationNode` retains its assignment target when one exists, operation
identity, display name, kind, arguments, keyword arguments, inputs, and source
binding. A decision-tree application additionally retains the referenced
decision-tree ID and destination-column expression.

An `AliasNode` has exactly one input and one output. It remains visible in a
definition even though compilation may collapse it.

A `ConditionalNode` contains:

- one typed condition expression;
- an ordered `then` block;
- an ordered `otherwise` block, which may be empty;
- nested conditional nodes recursively; and
- one conditional output for every workflow value available after all
  branches.

Each conditional output maps every branch to the operation result, alias, or
nested conditional output that supplies the value. A value defined in only one
branch remains internal to that branch, matching the existing workflow grammar.
Downstream nodes reference the conditional output rather than one possible
branch producer.

### Workflow expressions

Workflow definitions expose a closed, immutable expression model for the
currently supported workflow language:

- workflow-value reference;
- context-field reference;
- JSON-compatible scalar literal;
- list, tuple, and dictionary containers;
- unary positive or negative numeric literal;
- boolean literal, negation, conjunction, and disjunction; and
- supported comparisons.

Each expression retains display text and a source span. Adding new workflow
grammar requires updating this expression model and its public-interface tests.
Consumers must never receive an `ast.AST` instance or evaluate source text.

### Context schema

The definition exposes a read-only representation of the workflow's
`BaseContext` type:

- module-qualified model identity;
- field names and types;
- required or optional status;
- serializable defaults when present;
- constraints; and
- descriptions.

Default factories must not be invoked to build this representation. The web
app does not render context input controls in v1.

### Decision-tree definition

`DecisionTreeDefinition` contains its ID, name, definition source binding, and
complete root node. Supported nested node kinds are:

- `DecisionCase`: a source-bound condition with `then` and `otherwise` nodes;
- `DecisionOutcome`: a source-bound terminal outcome; and
- `DecisionTreeReference`: a reference to another definition ID.

Conditions and outcomes expose optional `id` and `label` display metadata, but
not their executable Polars expression. The UI uses `label`, then `id`, then a
neutral `Condition` or `Outcome` fallback. Missing display metadata never makes
discovery fail.

Nested decision trees remain references rather than inline copies. Discovery
includes their target definitions transitively.

## Discovery

### Configuration

Discovery roots are normally configured in the inspected repository:

```toml
[tool.polars-workbench.app]
modules = [
  "complex_workflow",
  "decision_tree_workflow",
  "decision_trees",
]
```

The CLI shape is:

```text
polars-workbench app [REPOSITORY]
  [--module MODULE ...]
  [--editor vscode]
  [--port PORT]
  [--no-open]
```

- `REPOSITORY` defaults to the current directory.
- Repeated `--module` arguments replace configured roots for that launch.
- Startup fails clearly if neither source supplies a discovery root.
- There is no non-loopback host option in v1.

### Inclusion rules

For each discovery root, discovery includes:

- workflows and decision trees owned by that root module;
- decision trees applied by those workflows; and
- decision trees referenced by included decision trees, recursively.

It excludes unrelated definitions merely imported into a root module.
Duplicate definition IDs, unresolved decision-tree references, or conflicting
objects with one ID fail the complete discovery attempt.

### Worker process

Discovery imports configured roots normally in a fresh, short-lived Python
subprocess. The repository code is trusted user code: the subprocess is crash
and module-state isolation, not an OS sandbox.

The parent creates a private temporary result file. The worker writes exactly
one JSON document with `schema_version: 1`; stdout is never a protocol. Worker
stdout and stderr are captured and discarded after success. On failure,
bounded captured output may accompany the structured exception type, message,
traceback, and module identity. Temporary files are removed after success,
failure, timeout, or parent cancellation.

### Atomic discovery results

A discovery result is complete and immutable. Partial definitions from a
failed attempt are never merged into the active result.

The coordinator exposes these observable states:

| State | Active result | Meaning |
| --- | --- | --- |
| `loading` | none | Initial discovery is running |
| `ready` | current | Latest discovery succeeded |
| `refreshing` | previous | A replacement is being built |
| `stale` | previous | Replacement failed; diagnostics are current |
| `error` | none | Initial discovery failed |

Every attempt has a monotonically increasing generation. Only one worker runs
at a time; changes arriving during a run coalesce into a later attempt.

The app watches repository Python source and `pyproject.toml`. Relevant changes
are debounced before full rediscovery. Files outside the repository, including
installed dependencies, are not watched.

## Internal server interface

FastAPI serves the internal JSON interface and the bundled SPA from one origin.
Pydantic models validate all HTTP and worker payloads, but the HTTP shapes have
no third-party compatibility promise in v1.

Required routes are:

| Method | Route | Result |
| --- | --- | --- |
| `GET` | `/api/discovery` | Current state, generation, summaries, diagnostics |
| `GET` | `/api/workflows/{definition_id}` | One complete workflow definition DTO |
| `GET` | `/api/decision-trees/{definition_id}` | One complete decision-tree definition DTO |
| `GET` | `/api/events` | SSE discovery status and invalidation stream |
| `POST` | `/api/source-bindings/{binding_id}/open` | Verify and open one server-held binding |

Definition IDs are URL-encoded. Unknown definitions return `404`. A detail
request returns the active result even while the state is `refreshing` or
`stale`.

SSE emits `discovery-started`, `discovery-succeeded`, and `discovery-failed`
events with generation and summary data only. React refetches HTTP resources
after invalidation; complete definitions are not sent through SSE.

All SPA routes fall back to the bundled `index.html`. OpenAPI may remain
available for development but is not a supported product interface.

## Source navigation and security

The server binds only to loopback and stops with the CLI process. There is no
authentication and no remote-host escape hatch in v1.

The browser receives an opaque source-binding ID and repository-relative
display location. The server retains the resolved path and the content digest
from the discovery result. An open request:

1. requires a random per-process capability supplied to the bundled app;
2. resolves only a server-held binding ID;
3. verifies that the resolved file remains inside the Workbench repository;
4. verifies that the file digest still matches the discovery result; and
5. invokes the configured editor adapter at the span start.

A changed file returns `409` and does not open an editor. A missing or outside-
repository binding is rejected. Browser-supplied paths, lines, editor commands,
and shell fragments are never accepted.

VS Code via `code --goto` is the required production adapter. A recording
adapter is the second implementation at this seam and is used by automated
tests. No general shell-template editor adapter exists in v1.

## Browser experience

### Routes

- `/` redirects to `/workflows`.
- `/workflows` and `/decision-trees` are definition indexes.
- `/workflows/:id` displays one workflow definition.
- `/decision-trees/:id` displays one decision-tree definition.

### Explorer shell

The app uses three panels:

- left: definition-level route switcher, search, and definitions grouped by
  module;
- center: the graph canvas for the current definition; and
- right: details for the selected graph element.

The left panel never navigates inside a definition. Canvas pan, zoom,
fit-to-view, minimap, and selection handle within-definition navigation. On
narrow screens the side panels become drawers; desktop remains the primary v1
target.

The top status area displays repository identity and discovery state. A stale
result remains visible with current failure diagnostics and retry affordance.
An initial error displays diagnostics without an empty graph pretending to be
valid.

### Graph behavior

React Flow (`@xyflow/react`) renders custom nodes and edges. `elkjs` runs in a
Web Worker and receives renderer-specific graph data built from internal DTOs.
The backend never returns coordinates or xyflow types.

- Layout is deterministic for an unchanged definition.
- Nodes are not draggable.
- Pan, zoom, fit, recenter, and minimap are available.
- Workflow conditions render as compound regions with distinct branches and
  explicit output ports.
- Aliases render as quiet pass-through nodes.
- Decision trees use a tree-oriented layered layout.
- Nested decision trees render as reference nodes.

A decision-tree application in a workflow displays the tree name and
destination-column expression. Activating it navigates to the corresponding
`/decision-trees/:id` route. Nested tree references behave the same way.
Breadcrumbs return to the referring workflow or parent tree.

### Node and inspector content

Canvas nodes stay compact. They show assignment or output name, operation name,
kind, concise condition or decision label, and relevant badges.

The right inspector may show:

- module-qualified identity;
- full arguments and keyword arguments;
- source text and display location;
- context-field details;
- branch outputs and their producers;
- referenced decision-tree identity; and
- the `Open in VS Code` action.

Selection is ephemeral and is not required in the URL or persisted on the
server.

## Packaging

The app is part of the default `polars-workbench` installation. The Python
package includes FastAPI, its ASGI server, file watching, CLI dependencies, and
the production frontend assets.

Frontend source lives under `web/`. The Vite production build is committed
under `src/polars_workbench/app/static/` and included in wheels. CI rebuilds the
frontend and fails if committed assets differ. End users and clean editable
installs do not need Node.js to launch the explorer.

The frontend baseline is React, strict TypeScript, Vite, pnpm with a committed
lockfile, React Router, `@xyflow/react`, `elkjs`, Vitest, and Testing Library.
No SSR framework or general state-management library is required.

## Verification

### Automated

- Python behavior is tested with pytest through public module interfaces.
- Python formatting and linting use the project-installed Ruff.
- Python type checking uses the project-installed `ty`.
- Frontend model and UI behavior use Vitest and Testing Library.
- TypeScript has a separate strict type-check command.
- Browser E2E tests launch the real CLI against a temporary copy of an in-repo
  fixture repository.
- Editor tests use the recording adapter and never launch VS Code.
- A wheel smoke test installs the built package without Node.js and launches
  the bundled app.

The in-repo fixture must cover a straight workflow, aliases, nested conditions,
multiple sinks, decision-tree applications, nested decision trees, optional
display labels, and one discovery failure.

### Manual clean-room acceptance

`polars-workbench-user` remains outside the library repository and outside CI.
Before v1 handoff, launch the packaged CLI against that repository and verify:

1. realistic workflows and all conditional branches render;
2. decision-tree applications navigate to tree routes;
3. nested tree references navigate correctly;
4. source jumps resolve to the expected user-repository spans;
5. successful file edits refresh automatically; and
6. a temporary syntax or import failure retains a visibly stale prior result.

## V1 acceptance criteria

V1 is complete only when all of the following are true:

- A clean install can run `polars-workbench app` against configured roots.
- Straight, conditional, aliased, and decision-tree workflows expose complete
  definitions without operation execution.
- All visible graph elements have exact source bindings.
- The two definition route families render and cross-navigate.
- Graph layout is deterministic and non-editable.
- Source opening rejects arbitrary or stale targets.
- Live rediscovery succeeds atomically and failures preserve only the previous
  complete result.
- Python, frontend, browser, and wheel verification pass.
- The committed frontend build is current.
- Manual clean-room acceptance against `polars-workbench-user` passes.
