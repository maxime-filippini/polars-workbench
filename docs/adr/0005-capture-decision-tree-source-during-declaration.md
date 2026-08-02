# Capture decision-tree source during declaration

Decision-tree builders capture the caller module and exact source span of the
initial declaration and every `when`, `then`, and `otherwise` call, carrying
those bindings into the completed tree. Discovery therefore reads source-bound
semantics from the constructed object instead of guessing how runtime nodes map
back to an AST after import; this adds source metadata to the core declaration
model, but supports helper-built and nested trees without brittle structural
matching.
