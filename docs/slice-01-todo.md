# Slice 01 — Decision trees expose immutable definitions

## Outcome

A Python consumer can inspect a complete, non-executable, source-bound decision
tree through `DecisionTreeTransform.definition`.

The implementation should leave one deep public interface—
`DecisionTreeTransform.definition`—while frame inspection, syntax-tree matching,
and executable Polars expressions remain private implementation details.

## Reference material

- [`local-explorer-slices.md`](./local-explorer-slices.md), Slice 01
- [`local-explorer-spec.md`](./local-explorer-spec.md), Core definition interface
- [`adr/0005-capture-decision-tree-source-during-declaration.md`](./adr/0005-capture-decision-tree-source-during-declaration.md)
- [`adr/0008-expose-definitions-not-client-renderings.md`](./adr/0008-expose-definitions-not-client-renderings.md)

## Recommended public definition shape

| Value | Required information |
| --- | --- |
| `SourceSpan` | File, one-based start line/column, one-based exclusive end line/column, exact source text |
| `DecisionTreeDefinition` | Definition ID, declared name, declaration module, source span, complete root node |
| `DecisionCase` | Opaque node ID, optional author ID, optional label, `when` source span, `then`, `otherwise` |
| `DecisionOutcome` | Opaque node ID, optional author ID, optional label, `then`/`otherwise` source span |
| `DecisionTreeReference` | Opaque node ID, referenced definition ID, source span of the nesting call |
| `DecisionNode` | Union of case, outcome, and tree reference |

Use `node_id` for generated structural identity and `id` for optional
author-supplied display metadata. They are distinct concepts.

All public values should be frozen and transitively immutable. They should
contain no `pl.Expr`, `ast.AST`, mutable containers, renderer tags, client paths,
or serialized dictionaries.

## 0. Resolve repository preflight conditions

- [x] Preserve the existing modified/untracked specification files; do not overwrite or accidentally stage them as implementation work without confirming their intended commit.
- [x] Rename the current `feature/decision-tree-definition` branch to a conventional name such as `feat/decision-tree-definitions` before implementation.
- [x] Note that no Git remote is configured, so the required remote-first branch and draft-PR workflow cannot be completed until a remote exists.
- [ ] Record the existing red baseline:
  - [ ] `tests/test_decision_tree_mermaid.py` imports a nonexistent `polars_workbench.frontends`.
  - [ ] The current definition ID resolves to `polars_workbench.decision_tree:classification`.
  - [ ] The existing non-Polars-condition validation test fails.
  - [ ] The remaining suite currently has 26 passing tests when the stale Mermaid test is excluded.
- [ ] Treat the stale renderer removal and module-ID repair as Slice 01 work, because both are explicitly in scope.
- [ ] Keep unrelated formatting debt in `tests/test_flake8.py` separate unless repository-wide format checking is chosen as a merge gate.

## 1. Freeze the definition interface before refactoring internals

- [ ] Introduce a shared core `SourceSpan` value in a neutral definitions module so Slice 02 can later reuse it without importing decision-tree internals.
- [ ] Leave the existing `SourceLocation` used by workflow compilation untouched; expanding or replacing it belongs with the workflow-definition work.
- [ ] Define the public decision-tree values in `src/polars_workbench/decision_tree.py`.
- [ ] Use frozen dataclasses and immutable field types throughout.
- [ ] Make `DecisionTreeTransform.definition` a read-only property.
- [ ] Construct and retain one definition value when the tree is completed; repeated property access should return the same immutable definition rather than rebuilding it.
- [ ] Export the public types from `src/polars_workbench/__init__.py`.
- [ ] Ensure the annotations are usable by downstream typed consumers through the existing `py.typed` package marker.
- [ ] Do not introduce Pydantic models, JSON helpers, discriminating `"kind"` strings, renderer coordinates, or transport DTOs.
- [ ] Decide and document the source-capture failure mode: if source is unavailable or a call cannot be matched unambiguously, declaration should fail clearly rather than fabricating a span.

## 2. Define exact source-span semantics with a real fixture

- [ ] Add a dedicated fixture module for decision-tree definitions rather than depending only on tree declarations inside test functions.
- [ ] Include a deliberately multiline tree containing:
  - [ ] the initial `decision_tree(...)` call;
  - [ ] a multiline `when(...)`;
  - [ ] a multiline `then(...)`;
  - [ ] a second chained `when(...)`;
  - [ ] a nested-tree `then(...)`; and
  - [ ] a final multiline `otherwise(...)`.
- [ ] Decide precisely what each fluent call's text includes—for example, whether the leading dot is part of `.when(...)`—and lock that convention into exact assertions.
- [ ] Assert the absolute source file or an otherwise deliberate normalized file representation.
- [ ] Assert one-based start line and column.
- [ ] Assert one-based, exclusive end line and column.
- [ ] Assert exact source text for every captured call.
- [ ] Include at least one span crossing multiple lines.
- [ ] Ensure parsing occurs against the complete source file so line numbers remain file-relative.
- [ ] Handle Python AST column offsets carefully: they are byte-oriented for non-ASCII source, while the public columns must behave as user-visible source columns.
- [ ] Capture every invocation independently. Do not assume that the initial declaration and later builder calls occur in the same file or module.
- [ ] Include a helper-built or cross-function tree scenario to prove that source reconstruction does not depend on parsing one monolithic fluent expression after import.

## 3. Concentrate source capture behind the builder

- [ ] Add one private source-capture helper responsible for:
  - [ ] locating the user caller frame;
  - [ ] obtaining the caller module;
  - [ ] locating the source file;
  - [ ] identifying the invoked call;
  - [ ] finding the exact call end through syntax-tree lookup;
  - [ ] extracting exact text; and
  - [ ] converting coordinates into the public convention.
- [ ] Keep all `inspect` and `ast` work private; `.definition` callers and tests must not perform their own frame or syntax-tree inspection.
- [ ] Release frame references in `finally` blocks to avoid reference cycles.
- [ ] Capture the declaration module and `decision_tree(...)` span immediately inside `decision_tree()`.
- [ ] Carry that declaration information through the builder closure until completion.
- [ ] Capture each `when(...)` span when `when` is invoked.
- [ ] Capture each `then(...)` span when `then` is invoked.
- [ ] Capture the final `otherwise(...)` span when `otherwise` is invoked.
- [ ] Match the smallest relevant call at the captured location so nested calls inside Polars expressions are not mistaken for builder calls.
- [ ] Verify multiple calls on one physical line are distinguished correctly.
- [ ] Avoid a post-import AST walk that attempts to rediscover completed trees from their structure; ADR 0005 explicitly rejects that design.

## 4. Separate executable state from inspectable definitions

The current public-looking `DecisionCase` and `DecisionOutcome` contain
`_Expression`, which contains `pl.Expr`. That must stop.

- [ ] Rename or replace the existing runtime structures with clearly private executable values.
- [ ] Keep each executable condition/outcome's `pl.Expr` available for `to_expression()`.
- [ ] Carry the captured source span and display metadata beside the private executable expression.
- [ ] For a nested tree, keep the target transform privately so execution can recurse into it.
- [ ] Convert that private nested value into a public `DecisionTreeReference` containing only the target definition ID.
- [ ] Build the public definition through one private conversion path.
- [ ] Flatten condition metadata onto `DecisionCase`; consumers should not have to learn a separate expression wrapper that exists only because execution needs `pl.Expr`.
- [ ] Flatten outcome metadata onto `DecisionOutcome` for the same reason.
- [ ] Preserve missing `id` and `label` as `None`; absence must not fail construction.
- [ ] Continue rejecting empty-string IDs and labels.
- [ ] Do not add uniqueness requirements for author-supplied display IDs unless separately specified.
- [ ] Generate an opaque, unique `node_id` for every case, outcome, and tree reference.
- [ ] Use a deterministic preorder allocation such as `node-1`, `node-2`, and so on; consumers must not infer tree semantics from those values.
- [ ] Assert node-ID uniqueness across one complete definition.
- [ ] Do not use source lines or paths as node identity.

## 5. Correct definition and operation identity

- [ ] Remove the completion-time `_define_module()` behavior.
- [ ] Capture the module at the initial user-facing `decision_tree(...)` call.
- [ ] Form the definition ID as `module:declared_name`.
- [ ] Store the declaration module separately on `DecisionTreeDefinition`.
- [ ] Patch the executable transform callable using that same captured module and name.
- [ ] Assert that `transform.id`, `transform.definition.id`, and the expected `module:name` agree.
- [ ] Add a regression assertion that the module is the fixture/user module, never `polars_workbench.decision_tree`.
- [ ] Assert that source paths and line numbers do not influence the ID.
- [ ] Retain the existing valid-Python-identifier check for declared tree names.

## 6. Expose `.definition` and prove the complete tree

- [ ] Add a focused public-interface test module whose assertions begin from `tree.definition`.
- [ ] Assert the returned value is a `DecisionTreeDefinition`.
- [ ] Assert ID, name, module, declaration source, and root.
- [ ] Assert ordered chained cases: the first case's `otherwise` should be the next case.
- [ ] Assert terminal `then` and `otherwise` outcomes.
- [ ] Assert optional condition IDs and labels.
- [ ] Assert optional outcome IDs and labels.
- [ ] Assert missing metadata remains valid.
- [ ] Assert nested trees appear as `DecisionTreeReference`.
- [ ] Assert the reference contains the nested tree's definition ID.
- [ ] Assert it does not contain the nested definition's root.
- [ ] Assert it does not retain the nested `DecisionTreeTransform`.
- [ ] Assert repeated `.definition` access is stable.
- [ ] Assert mutation attempts fail.
- [ ] Recursively walk the public definition and reject:
  - [ ] any `pl.Expr`;
  - [ ] any `ast.AST`;
  - [ ] any dictionary;
  - [ ] any list;
  - [ ] any executable operation or transform; and
  - [ ] any client/rendering payload.
- [ ] Do not retain the old test that searches `repr(...)` for Polars-looking text: exact source bindings legitimately contain the source text of `pl.col(...)`. The invariant concerns executable objects, not source strings.

## 7. Preserve authoring validation and execution

- [ ] Keep `DecisionTreeTransform` as a `Transform`.
- [ ] Keep its `OperationKind.TRANSFORM`.
- [ ] Keep `to_expression()` as the executable conversion interface.
- [ ] Keep output-column validation unchanged.
- [ ] Keep chained `when` ordering unchanged.
- [ ] Keep nested-tree execution unchanged.
- [ ] Keep reuse of the same tree with different destination columns unchanged.
- [ ] Keep current errors for metadata attached to nested tree values.
- [ ] Repair the existing missing validation for non-`pl.Expr` conditions so the already-written test passes.
- [ ] Keep non-`pl.Expr` outcome validation.
- [ ] Split execution assertions from definition assertions:
  - [ ] execution tests should inspect resulting dfs only; and
  - [ ] definition tests should inspect `.definition` only.
- [ ] Retain the existing expected results for minor, priority, standard, and international branches.
- [ ] Run the workflow fixture test that applies a decision tree as an operation, proving the new definition model did not change workflow compilation.

## 8. Remove the renderer-shaped legacy surface

- [ ] Delete `DecisionTreeTransform.to_client()`.
- [ ] Delete `_ClientExpression`.
- [ ] Delete `_ClientDecisionNode`.
- [ ] Delete `_render_expression`.
- [ ] Delete `_render_node`.
- [ ] Remove renderer-only imports such as `Any` if they become unused.
- [ ] Delete `tests/test_decision_tree_mermaid.py`.
- [ ] Remove all `to_client()` assertions from `tests/test_decision_tree.py`.
- [ ] Remove the stale `polars_workbench.frontends` import.
- [ ] Update `README.md` to remove `to_client()` and the experimental Mermaid section.
- [ ] Replace that documentation with a short `.definition` example describing immutable cases, outcomes, references, metadata, and source bindings.
- [ ] Search for remaining `to_client`, `_render_node`, `_Client`, `polars_workbench.frontends`, and experimental Mermaid references.
- [ ] Preserve the accepted future browser-renderer material in the Local Explorer specification; it describes later slices and is not the obsolete experimental renderer.

## 9. Verification sequence

### Inner feedback loop

- [ ] Run `uv run pytest -q tests/test_decision_tree_definition.py`.

### Affected behavior suite

- [ ] Run `uv run pytest -q tests/test_decision_tree.py tests/test_decision_tree_definition.py tests/test_workflow_ast.py`.

### Project merge gate

- [ ] Run `uv run ruff check src tests`.
- [ ] Run `uv run ty check src tests`.
- [ ] Run `uv run pytest -q`.
- [ ] Run `uv run ruff format --check src tests` if formatting is part of the gate; first resolve the pre-existing formatting failure in `tests/test_flake8.py`.
- [ ] Run `git diff --check`.
- [ ] Confirm `git status --short` contains only intended Slice 01 files and separately understood planning-document changes.

## 10. Pull-request audit checklist

- [ ] Use a Conventional Commit such as `feat: expose decision tree definitions`.
- [ ] Target `develop` once a remote is configured.
- [ ] State the outcome: consumers can inspect complete immutable, source-bound decision trees through `.definition`.
- [ ] Link Slice 01, the core-definition section, ADR 0005, and ADR 0008.
- [ ] List the focused and full verification commands exactly.
- [ ] Describe the new public values and the removal of `to_client()`.
- [ ] Explicitly defer discovery, JSON serialization, FastAPI DTOs, browser rendering, and cross-navigation.
- [ ] Call out that nested trees are references, not duplicated definitions.
- [ ] Ask reviewers to audit the `.definition` interface and builder capture path—not private runtime structures.

## Definition of done

- [ ] A consumer can import a real user fixture and access `.definition`.
- [ ] Every case, outcome, and tree reference is present.
- [ ] Every visible element has an exact source binding.
- [ ] No public definition value contains executable Polars expressions or renderer payloads.
- [ ] Nested trees are represented by definition ID rather than inline duplication.
- [ ] Decision-tree execution produces the same results as before.
- [ ] Definition and operation IDs use the user declaration module.
- [ ] The stale `to_client` and experimental renderer surfaces are gone.
- [ ] All selected merge-gate checks pass.
