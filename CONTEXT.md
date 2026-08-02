# Polars Workbench

Polars Workbench is a declarative language for authoring inspectable Polars
data workflows and the transforms within them.

## Language

**Workbench repository**:
A checked-out codebase containing the workflow and decision-tree definitions
inspected by one local Polars Workbench session.
_Avoid_: Workspace, remote repository

**Workflow definition**:
The complete, source-bound description of a workflow before context selects a
path. It retains every conditional branch.
_Avoid_: Uncompiled workflow, workflow template

**Conditional output**:
A workflow value available after a condition because every branch defines it.
Its producer may differ between branches.
_Avoid_: Merged node, selected value

**Workflow alias**:
A source-bound declaration that gives an existing workflow value another name
without performing an operation.
_Avoid_: Copy, transform

**Workflow expression**:
A declarative value or condition in a workflow definition, represented without
exposing Python syntax-tree objects or executable code.
_Avoid_: Python AST, executable expression

**Source binding**:
The association between a visible workflow or decision-tree element and the
exact region of source code that declares it.
_Avoid_: Source link, code pointer

**Discovery result**:
The complete set of workflow definitions and decision trees produced by one
successful repository discovery. The last valid result may remain visible
when newer source cannot be discovered.
_Avoid_: Snapshot, cache, partial discovery

**Discovery root**:
A user-selected Python module whose own workflow and decision-tree definitions
begin discovery. Referenced decision trees are included transitively without
turning unrelated imports into roots.
_Avoid_: Package scan, import sweep

**Definition ID**:
The repository-wide identity of a workflow or decision tree, formed from its
Python module and qualified name.
_Avoid_: Display name, source path

**Decision tree**:
A complete, named transform that selects a row-level outcome through ordered
conditions and a required fallback. It does not own a destination column and
can be reused or nested as an outcome of another decision tree.
_Avoid_: Branch, when chain

**Decision-tree definition**:
The complete, source-bound description of a decision tree exposed to consumers
without its executable Polars expressions.
_Avoid_: Client tree, rendered tree

**Decision-tree application**:
One use of a decision tree against a dataframe, assigning its selected outcomes
to a destination column.
_Avoid_: Decision tree instance

**Decision path**:
One route through nested decision-tree conditions that ends at an outcome.
_Avoid_: Workflow path
