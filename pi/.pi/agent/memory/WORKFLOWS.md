# Workflow Memory

Durable workflow conventions for Justin's Pi sessions.

## Rules

- Store only reusable, cross-project workflow conventions. Common memory
  policy lives in `AGENTS.md` and `memory-management`.

## Conventions

- Before implementation, inspect CI and verify compatible test/lint tools.
  Before PRs, run exact CI commands with matching cwd, versions, and final
  changed files; pre-commit is not equivalent. Reuse fresh evidence unless
  changes or a concrete uncertainty require rerunning checks.
- Entry points: `/brainstorm` design; `/write-plan` multi-step planning;
  `/execute-plan` approved plans; `/debug` unexpected behavior; `/tdd`
  feature/bug-fix tests; `/finish` final verification; `/code-review`
  structured review. Load matching skills as needed; briefly name them and why.
  Scale to the task: no full sequence or extra ceremony for small, clear
  changes.
- Use Conventional Commits (`type(scope): summary`) with an imperative,
  concise, lower-case summary except proper nouns. Include
  `Co-Authored-By: Pi <noreply@pi.dev>` in commits and
  `🤖 Generated with [Pi](https://pi.dev)` in PR descriptions unless Justin
  asks otherwise. Approval to implement a fix covers its local commit and
  pushing it to the existing PR branch after verification; do not add separate
  approval gates. Other external mutations and destructive operations still
  require their applicable approval.
- For PR descriptions/comments containing Markdown, use `--body-file` or
  stdin rather than multiline shell/JSON quoting; verify the posted formatting.
- When reviewing a PR, inspect the diff and relevant files and report
  concrete, verified findings with file/line references. For PRs Justin does
  not own, run the reviewer in the background while giving a few-sentence
  plain-language orientation and discussing intent and tradeoffs in chat. Tie
  findings to that discussion, separate optional alternatives from defects,
  and never invent rationale. Skip the discussion if the gist suffices.
- When reviewing PR comments, inspect both GitHub review threads and any linked
  Linear Review diff threads; GitHub APIs do not expose Linear-only findings.
- If Cortex cannot access Snowflake, use the key-pair fallback in the
  `snowflake` skill, not saved CLI profiles alone.
- For Pi Anthropic OAuth refresh failures, tell Justin to run
  `/login anthropic` inside Pi, then retry. Don't send him to
  `claude auth login` or repeatedly retry the expired credential.
- Justin's `aws-me` AWS session helper is a zsh alias; from Pi shell tools,
  invoke it through interactive zsh, for example
  `zsh -ic 'aws-me -- <command>'`.
- Specs/plans may be committed while active. At completion, remove
  task-specific designs/specs/implementation plans. Before PR
  creation/finalization, verify absence from BOTH worktree and final diff
  unless Justin explicitly requests retention.
