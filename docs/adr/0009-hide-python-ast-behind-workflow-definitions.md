# Hide Python AST behind workflow definitions

`WorkflowDefinition` exposes a small immutable expression model for workflow
values, context fields, literals, containers, boolean logic, and comparisons
instead of leaking Python `ast` nodes. The parser pays the translation cost
once so discovery, transport, renderers, and future consumers share one stable
semantic interface without reimplementing the workflow grammar.
