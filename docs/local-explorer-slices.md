# Local Explorer v1 implementation slices

This plan decomposes [`local-explorer-spec.md`](./local-explorer-spec.md) into
small, ordered outcomes. Each slice should be independently mergeable, leave
the repository green, and produce feedback through a public interface or a
running user path.

## Slice discipline

Each slice is one pull request unless review shows it is still too large. Every
pull request must:

- state the specification paragraphs it satisfies;
- change one primary behavior;
- include automated proof through the same interface used by its caller;
- preserve existing workflow compilation and decision-tree execution;
- avoid speculative adapters or public interfaces needed only by later slices;
- include generated frontend assets whenever frontend source changes;
- run the smallest relevant checks during development and the complete project
  checks before merge;
- use a conventional branch name and Conventional Commit messages; and
- target `develop` following the repository branch workflow.

For auditability, the pull-request description should contain:

- **Outcome**: one sentence describing what is now possible;
- **Spec**: links to the relevant spec and ADRs;
- **Proof**: exact automated and manual verification performed;
- **Interface change**: new or changed public/module interfaces; and
- **Deferred**: behavior explicitly left to later slices.

“Vertical” means a slice crosses every layer required to demonstrate its one
outcome. Early slices terminate at the public Python definition interface;
later slices terminate in the browser. A slice should not add unused scaffolding
for a future tier merely to appear more end-to-end.

Each slice must also provide one focused verification command that exercises
its outcome without running the entire project suite. A developer should be
able to use that command as the inner feedback loop, while the full checks
remain the merge gate. Browser slices must expose one deterministic fixture
scenario that a reviewer can reproduce directly.

## Dependency overview

| Slice | Outcome | Depends on |
| --- | --- | --- |
| 01 | Decision trees expose definitions | — |
| 02 | Straight workflows expose definitions | — |
| 03 | Workflow definitions retain branches and aliases | 02 |
| 04 | Workflow definitions expose context schema | 02 |
| 05 | Root modules produce one discovery result | 01–04 |
| 06 | Discovery runs through an isolated worker | 05 |
| 07 | FastAPI serves typed read models | 06 |
| 08 | The CLI launches the bundled app shell | 07 |
| 09 | The shell browses discovered definitions | 08 |
| 10 | Straight workflows render as graphs | 02, 09 |
| 11 | Conditional workflows render completely | 03, 10 |
| 12 | Decision trees render and cross-navigate | 01, 09–10 |
| 13 | The inspector explains definitions and context | 04, 10–12 |
| 14 | Verified source bindings open in VS Code | 07, 13 |
| 15 | Successful source edits refresh live | 06, 09 |
| 16 | Failed refreshes retain a visibly stale result | 14–15 |
| 17 | A packaged build passes full clean-room verification | 01–16 |

Slices 01 and 02 can proceed in parallel. After slice 07 fixes the internal
server interface, frontend shell work may proceed while backend source-opening
and rediscovery behavior is prepared, but each numbered outcome must still land
with its declared dependencies satisfied.

## Slice 01 — Decision trees expose immutable definitions

### Outcome

A Python consumer can inspect a complete, non-executable, source-bound decision
tree through `DecisionTreeTransform.definition`.

### In scope

- Introduce `DecisionTreeDefinition`, case, outcome, and tree-reference values.
- Capture the declaration module and exact spans for `decision_tree`, `when`,
  `then`, and `otherwise` calls.
- Fix decision-tree definition IDs to use the user declaration module.
- Represent nested trees by definition ID rather than inline duplication.
- Preserve label and ID metadata while excluding Polars expressions.
- Remove `to_client`, stale `frontends` imports, and experimental renderer
  documentation/tests.
- Keep decision-tree execution behavior unchanged.

### Automated proof

- Public-interface tests inspect `.definition` only.
- A multiline tree asserts exact start and end spans.
- A regression test proves the module is the user module, not
  `polars_workbench.decision_tree`.
- Nested trees produce references and retain executable results through the
  existing execution tests.
- No definition value contains `pl.Expr` or a client/rendering dictionary.

### Audit focus

Reviewers verify that source capture is concentrated behind the builder and
that consumers do not need frame inspection or syntax-tree matching.

### Deferred

Repository discovery, JSON serialization, and browser rendering.

## Slice 02 — Straight workflows expose immutable definitions

### Outcome

A Python consumer can inspect a straight-line source/transform/sink workflow
through `Workflow.definition` without compiling it.

### In scope

- Introduce `WorkflowDefinition`, `WorkflowBlock`, and `OperationNode` values.
- Expose workflow definition ID, name, module, docstring, and source span.
- Translate supported argument values into the typed workflow-expression model.
- Retain assignment targets, operation identities, arguments, inputs, and exact
  operation-call spans.
- Keep `Workflow.compile(...)` behavior unchanged.

### Automated proof

- A real fixture file defines a source → transform → sink workflow.
- `.definition` proves construction without context values or operation calls.
- Expressions cover workflow references, context fields, scalars, containers,
  and unary numeric literals.
- Public definition values contain no `ast.AST` objects.
- Existing compilation tests remain unchanged and pass.

### Audit focus

Reviewers inspect the `.definition` interface rather than parser internals and
confirm it hides syntax-tree complexity from all future consumers.

### Deferred

Aliases, conditionals, context schema, discovery, and transport DTOs.

## Slice 03 — Workflow definitions retain aliases and conditions

### Outcome

`Workflow.definition` faithfully describes every branch and the values that
reconverge after a condition.

### In scope

- Add visible `AliasNode` values.
- Add hierarchical `ConditionalNode` values with ordered branches.
- Add conditional outputs with a producer mapping for every branch.
- Support empty `otherwise` blocks and nested conditions.
- Keep branch-only values internal.
- Retain source bindings for aliases, conditions, branches, and outputs.

### Automated proof

- Fixtures cover transform-versus-alias branches, nested conditions, a
  conditional sink, and multiple sinks.
- Downstream nodes reference conditional outputs rather than one branch
  producer.
- A name absent from one branch does not escape.
- Compiling multiple contexts produces the same selected plans as before.

### Audit focus

Reviewers compare the definition with the source fixture branch by branch and
verify that the compiler has not been rewritten around the display model.

### Deferred

Graph layout and visual compound nodes.

## Slice 04 — Workflow definitions expose read-only context schema

### Outcome

A consumer can explain the context fields referenced by a workflow without
constructing a context instance.

### In scope

- Add module-qualified context identity to `WorkflowDefinition`.
- Add fields, types, required status, serializable defaults, constraints, and
  descriptions.
- Link context-reference expressions to field identities.
- Represent unsupported schema details conservatively instead of using an
  arbitrary Python `repr`.

### Automated proof

- A fixture covers required fields, defaults, constraints, descriptions, and
  a default factory.
- Definition construction proves the default factory was not invoked.
- Context references resolve to known schema fields.
- Existing context validation still behaves identically.

### Audit focus

Reviewers ensure this is a display schema, not an input-form or execution
interface.

### Deferred

Context input controls and compiled-path previews.

## Slice 05 — Discovery roots produce one complete result

### Outcome

Given already imported root modules, one discovery call returns exactly the
owned definitions and required decision-tree dependencies.

### In scope

- Introduce the immutable `DiscoveryResult` interface.
- Discover definitions owned by explicit roots.
- Follow workflow decision-tree applications and nested tree references
  transitively.
- Exclude unrelated imported definitions.
- Reject duplicate IDs, conflicting objects, and missing references.
- Add the minimal in-repo fixture repository used by discovery tests.

### Automated proof

- A root workflow imports trees from a second module without making that module
  a root.
- Required trees appear once; unrelated imported trees do not appear.
- Duplicate IDs and missing references fail the whole call.
- Output ordering is deterministic.

### Audit focus

Reviewers verify discovery works only through `.definition` and does not inspect
private workflow or decision-tree implementation state.

### Deferred

Subprocesses, temporary JSON, FastAPI, and file watching.

## Slice 06 — Discovery runs through an isolated worker

### Outcome

The parent process can discover configured repository modules without importing
them into its own interpreter.

### In scope

- Add the parent discovery interface taking repository path and module roots.
- Import roots in a short-lived worker process.
- Exchange one `schema_version: 1` document through a private temporary JSON
  file.
- Validate the worker document before returning a result.
- Capture stdout/stderr, discard it on success, and attach bounded output only
  to structured failures.
- Clean temporary files on every exit path.

### Automated proof

- A fixture mutates worker-only module state and proves the parent is clean.
- Successful module output does not reach the protocol or caller.
- Import exception, invalid JSON, worker crash, and timeout are structured
  failures.
- Failure never returns a partial `DiscoveryResult`.
- Temporary directories are empty after every test.

### Audit focus

Reviewers verify there is one deep parent interface and that process mechanics
do not leak into callers.

### Deferred

Long-lived coordination, watching, and HTTP transport.

## Slice 07 — FastAPI serves typed read models

### Outcome

An internal HTTP client can list a discovery result and fetch one complete
workflow or decision-tree definition.

### In scope

- Add an application factory that accepts current discovery state.
- Define Pydantic transport models separate from core definitions.
- Implement discovery summary and definition detail routes.
- Return `404` for unknown URL-decoded definition IDs.
- Expose initial `loading`, `ready`, and `error` states.
- Keep coordinates and renderer-specific fields out of all payloads.

### Automated proof

- FastAPI `TestClient` exercises every success and error route.
- Contract tests serialize representative straight, conditional, and nested
  tree definitions.
- Payload traversal proves no AST, Polars expression, absolute editor command,
  or xyflow field leaks through.

### Audit focus

Reviewers compare DTOs with the core interface and reject pass-through methods
that teach core definitions about Pydantic or HTTP.

### Deferred

SPA assets, CLI startup, SSE, and editor mutations.

## Slice 08 — The CLI launches the bundled app shell

### Outcome

From a configured fixture repository, `polars-workbench app` opens a loopback
server and serves a bundled React shell.

### In scope

- Add the console entry point and `app` command.
- Parse repository configuration and CLI module overrides.
- Start FastAPI only on loopback and stop it with the CLI process.
- Scaffold strict React/TypeScript, Vite, pnpm, React Router, and Vitest.
- Serve SPA fallback routes from FastAPI.
- Commit the production build under the Python package.
- Render the three-panel shell and route placeholders.
- Support `--port`, `--editor vscode`, `--no-open`, and clear startup errors.

### Automated proof

- CLI tests cover configuration, overrides, missing roots, and help text.
- A browser smoke test loads `/`, `/workflows`, and `/decision-trees` through
  the real CLI and confirms SPA routing.
- A Python-only environment serves the committed assets without invoking Node.
- Frontend type checking, tests, and build pass.

### Audit focus

Reviewers verify the CLI interface is small, there is no host override, and the
shell contains no hard-coded definition data.

### Deferred

Definition lists, graph rendering, live updates, and source opening.

## Slice 09 — The shell browses discovered definitions

### Outcome

The left panel lists real workflows and decision trees, and selecting one
creates a durable definition route.

### In scope

- Fetch `/api/discovery` and definition details through a typed frontend module.
- Group definitions by module and search by name/module.
- Implement index empty states and URL-encoded definition routes.
- Display repository identity and `loading`, `ready`, or initial `error` status.
- Keep the left panel definition-level only.

### Automated proof

- Vitest covers grouping, filtering, ID encoding, and state rendering.
- Browser tests select one workflow and one decision tree from the fixture and
  assert the URL and heading.
- Refreshing a detail route directly produces the same selection.

### Audit focus

Reviewers verify routing is the selection source of truth and no server-side UI
session state was added.

### Deferred

Graphs, node selection, live refresh, and stale results.

## Slice 10 — Straight workflows render as deterministic graphs

### Outcome

A selected straight-line workflow renders its real dataflow as a non-editable
xyflow graph.

### In scope

- Convert workflow DTOs into renderer-specific nodes, ports, and edges.
- Add compact source, transform, sink, and decision-tree-application node
  shells.
- Run ELK layered layout in a Web Worker using measured node sizes.
- Add pan, zoom, fit, recenter, and minimap controls.
- Disable node dragging and layout persistence.
- Keep layout options deterministic.

### Automated proof

- Pure conversion tests assert graph topology through the conversion interface.
- Worker tests assert stable coordinates for stable measured input.
- Component tests prove dragging is disabled.
- A browser test renders the fixture's straight workflow and fits it to view.

### Audit focus

Reviewers verify the server payload remains semantic and all xyflow/ELK
knowledge is local to the browser renderer module.

### Deferred

Compound condition regions, full inspector details, and cross-navigation.

## Slice 11 — Conditional workflows render completely

### Outcome

The workflow canvas shows every conditional branch, alias, and reconverging
output without requiring context values.

### In scope

- Render `ConditionalNode` values as compound regions.
- Render `then` and `otherwise` branches distinctly.
- Render alias nodes quietly.
- Connect downstream consumers through explicit conditional output ports.
- Support empty branches and nested conditions.
- Preserve deterministic layout across repeated loads.

### Automated proof

- Conversion tests assert each branch and output edge in the complex fixture.
- Component tests distinguish aliases from transforms.
- Browser tests prove both sides of every condition are visible simultaneously.
- A repeated layout result has identical topology and coordinates.

### Audit focus

Reviewers compare the graph to source and reject any use of `CompiledWorkflow`
or fabricated context values.

### Deferred

Compiled-path highlighting and manual layout.

## Slice 12 — Decision trees render and cross-navigate

### Outcome

Decision trees have their own graph route, and workflow applications or nested
tree references navigate to the target definition.

### In scope

- Convert decision-tree DTOs to tree-oriented xyflow graphs.
- Render cases, outcomes, and reference nodes.
- Apply `label`, then `id`, then neutral fallback display priority.
- Activate decision-tree application and reference nodes as route navigation.
- Add breadcrumbs back to the referring workflow or parent tree.
- Show destination-column expressions on workflow applications.

### Automated proof

- Conversion tests cover labeled, ID-only, unlabeled, and nested trees.
- Browser tests navigate workflow → tree → nested tree → breadcrumb back.
- No executable expression appears in the HTTP payload or DOM.

### Audit focus

Reviewers verify nested definitions are referenced rather than copied and that
missing labels remain valid.

### Deferred

Inline expansion and static rendering.

## Slice 13 — The inspector explains definitions and context

### Outcome

Selecting a graph element explains its semantics and exact source without
overloading the canvas.

### In scope

- Add ephemeral node selection and the right-side inspector.
- Display identities, arguments, keyword arguments, source text, and location.
- Display condition expressions and conditional-output producer mappings.
- Display read-only context type, fields, constraints, defaults, and
  descriptions.
- Link context references to their field details.
- Turn side panels into drawers at narrow widths.

### Automated proof

- Component tests cover each node kind and context-field link.
- Tests prove selection does not alter the route or persist server state.
- Browser tests select an operation, condition, alias, outcome, and context
  reference from the fixture.
- A narrow-viewport test proves the canvas remains usable with closed drawers.

### Audit focus

Reviewers verify source snippets come from discovery data and are never
evaluated or reparsed by React.

### Deferred

Editor launch and node-level deep-link URLs.

## Slice 14 — Verified source bindings open in VS Code

### Outcome

The inspector opens an unchanged, repository-owned source binding at the exact
line and column, while rejecting forged or stale targets.

### In scope

- Add the server-side source-binding registry and file digests.
- Generate a random per-process editor capability for the bundled app.
- Implement the source-open route using opaque binding IDs only.
- Verify repository containment and digest equality.
- Add the VS Code `code --goto` adapter and recording test adapter.
- Surface `404`, forbidden capability, outside-repository, and `409` stale
  failures in the inspector.

### Automated proof

- FastAPI tests use the recording adapter and assert the exact resolved span.
- Forged paths, lines, commands, binding IDs, and capabilities cannot launch an
  adapter.
- Editing the bound file produces `409` and zero adapter calls.
- Browser tests activate the action and display stale/conflict feedback without
  launching VS Code.

### Audit focus

Reviewers inspect the complete mutation path and verify the browser never
chooses a filesystem path or command.

### Deferred

Additional editors and user-defined command templates.

## Slice 15 — Successful source edits refresh live

### Outcome

Editing valid repository Python causes the open app to replace its discovery
result without a manual browser refresh.

### In scope

- Add the in-memory discovery coordinator and monotonic generations.
- Watch repository Python files and `pyproject.toml`.
- Debounce and coalesce changes; run at most one worker at a time.
- Add `refreshing` state while retaining the active result.
- Emit SSE started and succeeded events.
- Refetch affected browser resources after success.
- Preserve the current route when its definition still exists; show a clear
  not-found state when it does not.

### Automated proof

- Coordinator tests use a temporary fixture copy and controlled worker.
- Rapid edits coalesce and a change during discovery schedules one later run.
- SSE tests assert event order and generation IDs.
- Browser tests rename a displayed label in source and observe the graph update.

### Audit focus

Reviewers verify the coordinator owns concurrency and callers do not implement
their own watcher or retry logic.

### Deferred

Failure retention and persisted results.

## Slice 16 — Failed refreshes retain a visibly stale result

### Outcome

A temporary import or syntax failure leaves the last complete graph visible,
clearly marks it stale, and recovers after the source is fixed.

### In scope

- Add `stale` state when refresh fails with an active result.
- Add `error` state when initial discovery fails without a result.
- Emit SSE failure events with structured diagnostic summaries.
- Display module, exception, traceback, and bounded captured output when
  available.
- Add manual retry.
- Refuse source opening when a retained binding digest no longer matches.
- Recover atomically after a later successful attempt.

### Automated proof

- Coordinator tests prove a failed attempt never changes the active result.
- Initial failure exposes no fabricated or partial definitions.
- Browser tests break and repair a temporary fixture module while keeping the
  prior graph visible only in the stale state.
- Source opening remains disabled or returns `409` until recovery.

### Audit focus

Reviewers verify failure data and active definition data come from distinct
generations and cannot be accidentally merged.

### Deferred

Persisting last-known-good results across server restarts.

## Slice 17 — Packaged clean-room verification

### Outcome

The built wheel launches the complete explorer without Node.js and passes both
automated and external-consumer acceptance.

### In scope

- Include committed static assets in wheel and source-distribution metadata.
- Make CI rebuild assets and fail on a dirty generated diff.
- Add a wheel-install smoke test in an isolated Python environment.
- Add browser E2E coverage using a temporary copy of the in-repo fixture.
- Run the manual clean-room checklist against `polars-workbench-user`.
- Update user-facing README and CLI documentation for the supported v1 paths.

### Automated proof

- Ruff format/check, `ty`, and pytest pass.
- Frontend type checking, Vitest, and production build pass.
- The committed frontend build is byte-for-byte current after a clean rebuild.
- A freshly installed wheel launches, discovers the fixture, renders both route
  families, navigates tree references, and records a source-open request.

### Manual proof

- Launch the package against `polars-workbench-user`.
- Inspect the realistic conditional workflow and customer decision trees.
- Verify cross-navigation, source opening, successful refresh, stale failure,
  and recovery.
- Record the exact package version and verification commands in the PR.

### Audit focus

Reviewers treat this as release integration, not a place to add missing product
features. Any discovered functional gap returns to the smallest owning slice or
a new narrowly scoped follow-up.

## Traceability matrix

| Specification area | Owning slices |
| --- | --- |
| Core definition interface | 01–04 |
| Definition identity and source spans | 01–03, 14 |
| Workflow expressions | 02–03 |
| Context schema | 04, 13 |
| Discovery inclusion rules | 05 |
| Worker protocol and atomic results | 06, 15–16 |
| Internal server interface | 07, 14–16 |
| Source navigation and security | 14, 16 |
| CLI and bundled delivery | 08, 17 |
| Definition-level navigation | 09 |
| Workflow graph behavior | 10–11 |
| Decision-tree graph behavior | 12 |
| Inspector experience | 13 |
| Live refresh and diagnostics | 15–16 |
| Automated and clean-room verification | Every slice; consolidated in 17 |

## Complete-project verification

Every implementation slice runs its focused tests. Before merging any slice,
also run the project-standard complete checks available at that point. By slice
17 the minimum command set is expected to include:

```text
uv run ruff format --check .
uv run ruff check .
uv run ty check
uv run pytest
pnpm --dir web typecheck
pnpm --dir web test --run
pnpm --dir web build
git diff --check
```

Exact frontend script names may be established in slice 08, but their behavior
must preserve separate type checking, tests, and production build verification.
