---
trigger: always_on
description: Consult the graphify knowledge graph at graphify-out/ for codebase and architecture questions.
---

## graphify

This project has a graphify knowledge graph at graphify-out/.

Rules:
- **Tool precedence:**
  - Use **`codegraph_explore`** (or `codegraph explore`) for symbol source, callers/callees, and exact call paths.
  - Use **`graphify query`** / `query_graph` (or `graphify path` / `graphify explain`) when `graphify-out/graph.json` exists for high-level cross-package architecture questions.
  - Use **`grep` / `read_file`** directly when the exact file path and line range are already known (avoid extra graph turns for single-file lookups).
- If `graphify-out/wiki/index.md` exists, navigate it instead of reading raw files.
- Read `graphify-out/GRAPH_REPORT.md` only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code files in this session, run `graphify update .` to keep the graph current (AST-only, no API cost).
