# Visualize complete workflow definitions

The app uses a source-bound `WorkflowDefinition` containing every conditional
branch as its primary workflow representation, rather than visualizing a
`CompiledWorkflow` whose context has already removed unselected paths. This
requires a representation distinct from the executable plan, but keeps the UI
truthful to the complete source and permits a future context preview to
highlight a selected path without hiding alternatives.
