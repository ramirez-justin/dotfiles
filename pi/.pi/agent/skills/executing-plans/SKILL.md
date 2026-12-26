---
name: executing-plans
description: >-
  Use when executing an approved formal implementation plan or a nontrivial
  build request through the local Pi single-writer workflow.
---

# Executing Plans

## Scope and Triage

Bounded, small, clear, low-risk work without a formal plan may proceed
directly: work inline in the parent and run relevant checks. File changes alone
do not require writer, simplifier, or verifier dispatch. Honor required,
requested, or started formal workflows and review gates; never downgrade them
to evade gates.

Risk, not file type or count, controls routing. Ordinary docs and advice-only
prompts qualify only without changes to safety, authorization, review,
approval, or delegation controls; production or data behavior; public
contracts; model-routing defaults (except for the substitution below); or
other material risk. Use formal execution for such risk-bearing changes, even
in one Markdown file. If direct work expands beyond this scope, escalate
before continuing.

An approved, reversible substitution of an existing model ID may proceed
inline only if the provider, routing rules, permissions, and fallback remain
unchanged and there is no other material risk. Verify that the target model
resolves and run focused regression checks. Adding tiers, changing a preset's
thinking effort, reassigning roles to tiers, or changing providers, routing
rules, or fallback requires formal execution.

The remaining sections apply to formal execution only.

Announce that you are using the local executing-plans skill.
This is the Pi execution control plane.
Do not use it to bypass approval or turn a planning-only request into a build.

## Review Before Execution

Read the plan, referenced design, repository instructions, and current state.
Critically check scope, assumptions, dependencies, safety, and verification.
Resolve harmless implementation details from evidence without interrupting the
user. Ask for plan approval only if it has not already been given. Revisit
approval for a substantial departure, not ordinary internal mechanics.

For review-driven additions, distinguish required deliverable fixes, temporary
workarounds, and optional shared debt. Recommend the smallest necessary change
before extending scope.

Use an existing workspace by default. Use an isolated git worktree only when
isolation materially helps or the user requests it; do not require a worktree
for every plan. Preserve unrelated changes and respect branch restrictions.

## Route Exactly One Writer

Automatically choose one writer. Agent definitions in `agents/` select only a
tier alias; `extensions/model-tiers.json` presets own each tier's model and
thinking effort:

- `worker` for routine or mechanical writes.
- `implementer` for approved nontrivial work.

Give the writer the approved plan, evidence, exact scope, constraints,
and verification commands. Keep the same writer responsible for corrections;
do not dispatch a fresh writer for every task or create concurrent writers.
The parent must not edit the same worktree concurrently. If already running as
that delegated writer, execute the assigned work rather than delegating again.
If delegation is unavailable, report the blocker instead of asking the user to
choose inline versus subagent execution.

Keep Notion, SOFIA durable-memory, production, cloud, and other external
mutations in the parent by default, with preview-before-mutation approval. A
build approval is not blanket consent for destructive or external mutations.

## Track and Verify Progress

Use the current todo tool rules for the plan's tasks and dependencies:

- Mark a task in_progress before starting; exactly one task is in_progress.
- Follow its checkbox steps and run the specified verification.
- Mark completed immediately after verified success, never in a batch.
- Never complete partial or failing work. Keep it in_progress and add a
  blocker task for unresolved errors. Keep plan checkboxes consistent.

Use a red/green test loop where applicable. Investigate failures from evidence
to root cause, correct within scope, and rerun the relevant checks.
Do not substitute an agent's completion summary for evidence.

## Mandatory Final-Diff Simplicity Checkpoint

When a local commit is already authorized, finish implementation checks and
required cleanup, then commit before capturing the final diff. If hooks change
content, rerun affected checks and finish the commit before capture. Review
the resulting HEAD and, if publication is authorized, publish that same
commit. Under that authorization, commit corrections before recapturing, too;
the checkpoint still applies to changes.
This is ordering guidance, not commit or publication permission. Without
commit authorization, keep the working-tree checkpoint; do not create a
commit. Pushes, PRs, merges, and external actions retain their approval gates.

Before independent verification or completion, freeze the sole writer and run
the `ponytail-review` checkpoint (`../ponytail-review/SKILL.md`) with
`capture-diff`: an explicit base covering all implementation changes, the
working-tree scope including untracked files, and the approved requirements.
That skill owns capture, verification, dispatch, retry, and acceptance.

If correctness review is required or requested, run a read-only foreground
`reviewer` concurrently on the same frozen snapshot, identities, and
requirements with full-read instructions; do not add a reviewer only for this
checkpoint. A requested correctness review must
complete. Keep writes frozen until both finish. Verify all findings, send
justified corrections to the same writer in one pass, and reject others with
recorded technical evidence. After any content change, including fixes from
verification or cleanup, rerun simplicity review and refresh correctness
review for changed code. An unresolved blocker or second failed simplicity
review blocks completion unless the user explicitly waives the checkpoint.

## Parent Review and Completion

Only after the simplicity checkpoint is accepted and blockers are resolved or
rejected with evidence (or the user explicitly waives the checkpoint), proceed
to independent verification.

The parent inspects the actual diff, changed files, and verification output
against the approved design, including unintended changes and missing tests.
For meaningful changes, launch `verifier` for independent validation before
claiming completion. Brief verifier/Explore with a finite claim-to-evidence
checklist (or reconnaissance questions), curated existing evidence, exact
gap-closing checks that agent owns (none for source-only recon), and an
explicit finish condition. Reuse fresh evidence only after independently
inspecting its provenance and applicability to the final state, scope,
commands, and environment; never rely on an agent summary alone.
Run only uncovered checks; do not build duplicate harnesses or archive copies
when existing tests or validated evidence cover the claim. This scopes
delegation, not required full suites, retries, or acceptance gates. Stop when
the checklist is addressed and report remaining gaps. Evidence stays
append-only during the run; the verifier must not delete or clean up evidence
or workspaces. The parent owns cleanup under existing authorization rules.
Send justified corrections back to the single writer and reverify the final
state.

Verify with fresh evidence. In the completion report, state what changed and
why, the evidence (exact checks and their outcomes), blockers and remaining
limitations, and next steps; never claim success from stale or absent tests.
Remove task-specific plans/specs before finalizing unless explicitly retained.
Check both the worktree and final diff for those artifacts. Do not remove
unrelated documentation. Commit, PR, merge, and external actions still require
their own applicable authorization; do not force a branch-finish menu.

## Pause Only for Material Reasons

Pause for material ambiguity, meaningful user-facing tradeoffs, blockers or
repeated verification failure, required destructive/production/external
mutation approval, or substantial departure from the approved design.
Explain the evidence and smallest decision needed. Do not pause at arbitrary
batch boundaries or ask the user to choose internal execution mechanics.
