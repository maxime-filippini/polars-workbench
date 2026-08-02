# Model conditions as hierarchical nodes

A `WorkflowDefinition` represents each source condition as one hierarchical
node that owns its ordered branches and exposes outputs for workflow values
defined by every branch. Downstream nodes consume those conditional outputs
rather than referring to one possible branch producer; this adds explicit
reconvergence to the definition model, but faithfully represents aliases,
nested conditions, and branch-dependent producers without flattening away the
source structure.
