# Layout semantic graphs in the browser

FastAPI exposes renderer-agnostic workflow and decision-tree semantics, while
the React client converts them to xyflow elements and runs ELK layout in a Web
Worker. Keeping coordinates and renderer-specific types out of the Python
model preserves a clean interface seam and allows layout to use browser-measured
node dimensions, at the cost of shipping layout computation to every client.
