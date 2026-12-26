---
name: sofia-search
description: >-
  Recall from SOFIA. Remembered facts, decisions, and preferences come from
  SOFIA Cloud; explicit Obsidian note searches use the local vault index. Use
  for "what did we decide about X", "what did I write about X", or "search my
  notes for Y".
---

# SOFIA Search

Pick the source from the request:

- **Remembered facts** (decisions, preferences, lessons, "what do you remember
  about X"): SOFIA Cloud.
- **Notes** (explicit Obsidian, vault, note, daily log, or plan file searches):
  the local vault.
- Mixed or ambiguous: ask. Never switch sources because one is unavailable.

**Inputs:** `query` (required); optional `--context`, `--limit N`, and for notes
`--type memory|daily|plan|inbox|project`.

## Remembered facts

1. Call `search_memory` on the `sofia-cloud` MCP server with `query` and an
   explicit `context`: the requested one, else the active boot context; ask if
   ambiguous. `personal` and `work` exclude `shared`, so also search `shared`
   for cross-context rules or preferences. Use `both` (all contexts) only when
   cross-context recall is intended.
2. Show ranked results with title, context, type, and a short excerpt.
3. No results means no promoted memory matched; suggest rephrasing.
4. If the call fails, report it. Do not fall back to the vault or fetch compiled
   artifacts.

## Notes

The vault CLI is `~/.local/share/sofia/src/.venv/bin/sofia`. Do not use bare
`sofia`, which is the Hermes agent wrapper.

1. Run `~/.local/share/sofia/src/.venv/bin/sofia status`. If it is missing,
   fails, or shows 0 documents, report the vault index as unavailable, point
   Justin to that command for diagnosis, and stop. Do not search (searching
   without an index creates an empty one), `init`, or `index`.
2. Search, always with `--json`. Pass `--context personal|work|both` when the
   request sets the scope; otherwise the CLI detects it.

   ```bash
   ~/.local/share/sofia/src/.venv/bin/sofia search "<query>" [--context X] [--type Y] [--limit N] --json
   ```

3. Render each result:

   ```
   N. <path>  [<context>/<type>]  score=X.XX
      ## <heading>
      <snippet>
      → obsidian://open?vault=SOFIA&file=<URL-encoded path without leading dir>
   ```

4. If there are results and the query is a question, optionally add a
   1-sentence synthesis of the top 3-5. If there are none, suggest a broader
   query or another context.

Do not filter or re-rank what the CLI returned.
