---
name: sofia-status
description: >-
  One-page situational digest from SOFIA Cloud boot context, covering active
  handoffs, todos, and relevant memory. Use at start of day, when returning to a
  project after a break, or when the user asks "where am I?".
---

# SOFIA Status

Summarize what SOFIA Cloud holds for the current situation.

**Inputs:** optional `--context personal|work` (default: the active boot
context; ask if ambiguous) and an optional topic to focus on.

**Steps:**

1. Use the SOFIA boot context already in the system prompt when it matches the
   requested context and is fresh enough for the question.
2. Otherwise call `get_boot_context` on the `sofia-cloud` MCP server with an
   explicit `context`. Do not pass `force_refresh`. The service returns a stored
   snapshot if one exists, and otherwise compiles and stores one, so report its
   `generated_at`.
3. Render tersely, under 60 lines:

   ```markdown
   # SOFIA status — <context>, <today>

   Source: <active boot context | get_boot_context, generated_at>

   ## Active handoffs
   ## Active todos
   ## Relevant memory
   ## Gaps
   ```

**Rules:**

- Include only the requested context plus `shared` items.
- Keep missing, truncated, or partial data visible under Gaps. Say "none" only
  when the source says so; an absent or cut-off section is unknown.
- If boot context is unavailable or the call fails, say so. Do not fall back to
  local `_agent/` boot files or memory.
- Do not initiate capture, candidate mutation, or a forced refresh.
