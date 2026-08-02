# Isolate explicit module discovery

The local app discovers workflows and decision trees by importing user-selected
modules as discovery roots in a short-lived subprocess and serializing the
result for the FastAPI server. It includes definitions owned by each root plus
the transitive closure of decision trees they reference, but not unrelated
imported definitions. This preserves runtime-authored structure such as nested
decision trees without attempting incomplete static reconstruction, while
preventing user-module imports from contaminating or crashing the long-lived
server process; the trade-off is that selected modules can still perform
import-time side effects inside the discovery subprocess.
