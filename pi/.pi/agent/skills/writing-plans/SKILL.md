---
name: writing-plans
description: >-
  Use when a multi-step build request has a design or requirements and needs
  a concrete implementation plan before execution in the local Pi workflow.
---

# Writing Plans

Announce that you are using the local writing-plans skill.
Use selected Superpowers engineering practices, not its execution handoff.
Do not use this workflow for a trivial edit or to invent an unapproved design.

## Gather Context

- Read repository instructions, the design, and relevant source and tests.
- Resolve material ambiguity before planning. Keep scope minimal; do not add
  speculative features or unrelated restructuring.
- Use `Explore` for broad, unfamiliar code. Use `AdvancedPlan` only when the
  architecture gate below qualifies, with a curated evidence brief. Use `Plan`
  for useful file-level expansion, not to recreate an architecture or
  duplicate an earlier planning pass.

### Architecture Gate

Use `AdvancedPlan` when there is one impact signal plus two structural
signals, or at least three structural signals.

- Impact: production, data, security, compliance, significant cost, public
  contract, hard-to-reverse change, or difficult rollback.
- Structural: three or more systems or contracts; migration, backfill,
  compatibility, cutover, or rollback; conflicting requirements or multiple
  viable architectures; evidence spanning source, history, current docs, and
  ownership boundaries.

Gather missing evidence once, then give `AdvancedPlan` a brief naming the
qualifying signals. Use `Plan` afterward only for useful file-level expansion;
skip it when architecture and sequencing are inseparable. Don't escalate for
file count, prompt length, or thoroughness alone.

## Write the Plan

Save to `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md`, unless the user
specified another location. Plans and task-specific specs are temporary;
remove them before finalizing unless the user explicitly asks to retain them.
Keep Markdown lines under 80 characters.

Start with the goal, approved design or spec reference, architecture, relevant
stack, constraints, and observable success criteria. State that execution uses
the local executing-plans workflow, not upstream orchestration.

Break work into independently testable deliverables with checkbox steps:

- Name concrete create, modify, and test paths, plus relevant symbols or lines.
- Explain responsibilities, dependencies, and exact interfaces between tasks.
- Include actual code for code steps and concrete test cases with expected
  behavior. Do not leave placeholders, undefined symbols, vague validation,
  or instructions to copy unspecified details from another task.
- Use small actions: write the failing test, confirm its intended failure,
  implement the minimum change, and rerun the test. Use the
  `test-driven-development` skill for feature and bug-fix work.
- Detail only the active milestone with executable steps; keep later
  milestones roadmap-sized (goal, safeguards, seed behaviors, verification
  scope). Resolve important API uncertainties before review so simplicity
  review need not discover an architecture. This does not cap legitimate
  findings or drop source-backed blockers and cross-step simplifications.
- For documentation or configuration, specify deterministic checks rather
  than inventing irrelevant unit tests.
- Give exact verification commands, working directories, and expected results.
  Include integration checks and cleanup of temporary plans/specs.
- Do not prescribe commits, external mutations, or destructive operations
  without the required authorization.

## Self-Review

Before presenting the plan, check every requirement against a task, resolve
missing coverage, scan for placeholders, and verify consistent paths, names,
interfaces, and test expectations. Fix defects before handing off.

## Mandatory Simplicity Checkpoint

Before presenting a plan for approval or starting execution, run the
`ponytail-review` checkpoint (`../ponytail-review/SKILL.md`) on the complete
plan with `capture-plan` and the approved requirements. That skill owns the
capture, verification, dispatch, retry, and acceptance rules.

An unresolved blocker or a second failed review blocks approval and execution
unless the user explicitly waives the checkpoint. Rerun it after any plan
content change.

## Approval and Automatic Handoff

Summarize the plan in chat so the user need not review a file separately.
This local handoff replaces upstream execution-method menus and file-only
review gates, including those in `brainstorming`.
Ask for plan approval only if approval is not already established. Approval
must cover the work being planned; do not treat new scope as pre-approved.

Once an approved build request is ready, automatically load
`../executing-plans/SKILL.md` and continue. Never ask the user to select
subagent-driven versus inline execution or other internal execution mechanics.
If the user requested planning only, stop after delivering the plan; that is
not authorization to build.
