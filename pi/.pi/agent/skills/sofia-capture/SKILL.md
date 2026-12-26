---
name: sofia-capture
description: >-
  Capture to SOFIA Cloud and review pending memory candidates. Use when Justin
  says "capture this", "journal this", "remember this", "note that", "todo",
  "we decided", "all done", "wrap this up", asks to review memory, or otherwise
  wants something reflected into SOFIA.
---

# SOFIA Capture

SOFIA Cloud is the only destination; it extracts, routes, reconciles, and
promotes candidates. Use `capture_event`, `list_recent`, and
`review_candidates` on the `sofia-cloud` MCP server (the adapter may prefix the
names). If a tool is missing or rejects arguments, connect to the server and
inspect its schema. If Cloud is unavailable, report it. Do not write a parallel
journal or promote anything to Markdown.

**Inputs:** free-form text; optional `--context personal|work|shared`,
`--type note|decision|todo`, and `--dry-run` (stop after the preview).

## Capture

1. Resolve context: the explicit flag, else the active boot context when
   unambiguous, else ask.
2. Draft the shortest useful entry: what, then why.
   - Justin explicitly asks to save wording he supplies ("remember that ..."):
     keep it exact, even when durable.
   - A draft is needed (wrap-up, inference, ambiguity, or no exact wording):
     summarize the settled outcome in a few bullets or a short paragraph, not a
     transcript. Draft each follow-up Justin explicitly named as its own `todo`.
3. Filter out secrets, credentials, PII, duplicates of what is already captured
   or remembered, routine edits, command output, and unsettled speculation.
4. Preview the exact payload and get explicit approval (approve, edit, or
   reject). Preview again after an edit. Sole exception: an explicit request to
   save wording Justin supplies, with SOFIA and the context unambiguous, is
   itself approval to send that wording as written. "Remember this: I prefer X"
   with a clear active or explicit context sends `I prefer X`.
   - No exception for inferred, drafted, or materially changed text, an
     ambiguous request or context, sensitive content, or any candidate action.
     Active context alone, "we decided X" with no directive to save it, and a
     request to summarize a session are not authorization. Resolve ambiguity
     before any write.
   - `--dry-run` never writes: preview and stop.
   - Cloud may auto-promote a direct capture. That does not permit a candidate
     action through `review_candidates`.
5. Call `capture_event` once per approved entry:
   - `content`: the approved text (the field is not `text`)
   - `context`: `personal`, `work`, or `shared`
   - `source`: `pi`
   - `type_hint`: `note`, `decision`, `todo`, `preference`, `lesson`, or
     `fact`. Use `todo` only for explicitly named follow-ups.
6. Report what the response says: the event ID and, for each candidate, its
   route, reconciliation, and `memoryId`. Only a non-null `memoryId` means
   durable memory was written; never assume promotion. In a successful
   response, `todo` and `open_loop` candidates became todos, not memories.

**Unclear outcome** (timeout, transport or server error): the event is stored
before candidate extraction, so the write may have landed. Do not resend or
retry automatically. Check `list_recent` with `kind: events` and the same
context. If the event is there, report only the observed state; a stored event
does not show that candidates, todos, or memories followed. Otherwise, even if
the list call succeeded, report the outcome as unknown and stop: recent results
are bounded, so absence does not prove nothing was written.

## Review

Check at natural points: wrap-up, after a run of captures, or when Justin asks.

1. Call `review_candidates` with `action: list` (read-only). The list is not
   filtered by context.
2. For each candidate, show its ID, context, type, text, and any reconciliation
   (action, target memory, proposed title and body, reason). State what
   approving does: `review_update` with a target rewrites that memory; anything
   else, including `review_merge` and `review_conflict`, adds the candidate as
   a new memory. `todo` and `open_loop` candidates cannot be approved; offer
   `reject` or `archive`, which changes the candidate, not any todo. The
   candidate is stored before its todo, so listing it does not prove the todo
   exists. Call the todo confirmed only if a successful `capture_event` response
   returned that candidate or you can see the todo itself; otherwise say it is
   unconfirmed.
3. Get explicit approval of the specific candidate and action (`approve`,
   `reject`, or `archive`), checking that the ID and context are the intended
   ones. Only then call `review_candidates` with that `action` and
   `candidate_id`.
4. Report the actual result. If it is unclear, do not repeat the action. Check
   `list_recent` with `kind: candidates` and `kind: memories` and report only
   what you observe. A memory can be written while its candidate still shows
   `pending_review`, and absence from any list proves nothing. If the result is
   not shown, report it as unknown and stop; repeating `approve` can duplicate a
   memory.
