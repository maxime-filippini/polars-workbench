# Expose definitions, not client renderings

`Workflow` and `DecisionTreeTransform` expose immutable `.definition` values as
their shared consumer interface, while application DTOs and renderers adapt
those definitions outside the core declaration modules. This replaces the
renderer-oriented `DecisionTreeTransform.to_client()` shape and keeps FastAPI,
Pydantic transport, xyflow, ELK, and other rendering concerns from leaking into
the source-bound domain model.
