# dotfiles

Personal macOS development environment managed with mise + GNU Stow +
Homebrew + 1Password.

## Stack

| Tool | Role |
| --- | --- |
| [mise][mise] | Task runner and tool version management |
| [GNU Stow][stow] | Symlink management |
| [Homebrew][homebrew] | Package management via `Brewfile` |
| [1Password CLI][onepassword] | Runtime credential resolution |
| Git branches | Machine config (`main` = personal, `gametime` = work) |

[mise]: https://mise.jdx.dev
[stow]: https://www.gnu.org/software/stow/
[homebrew]: https://brew.sh
[onepassword]: https://developer.1password.com/docs/cli/

## Structure

Topic-based layout — each folder mirrors `$HOME`. Stow creates symlinks from
the repo into the live system.

```text
dotfiles/
├── mise.toml        # all tasks — single entry point
├── Brewfile         # curated intentional installs
├── zsh/             # → ~/.zshrc, ~/.zshenv, ~/.zprofile
├── nvim/            # → ~/.config/nvim/ (git submodule)
├── tmux/            # → ~/.config/tmux/
├── ghostty/         # → ~/.config/ghostty/
├── gh-dash/         # → ~/.config/gh-dash/
├── gh/              # → ~/.config/gh/config.yml
├── git/             # → ~/.gitconfig, ~/.config/git/
├── mise/            # → ~/.config/mise/
├── claude/          # → ~/.claude/ config, instructions, and status line
│                    #   tracked settings exclude runtime secret values
├── pi/              # → ~/.pi/agent/ config, agents, skills, extensions,
│                    #   memory, MCP config, prompts, binaries, and tests
├── snowflake/       # → ~/.snowflake/connections.toml.example
├── eza/             # → ~/.config/eza/ (submodule: eza-themes)
└── marimo/          # → ~/.config/marimo/
```

See [agent test guardrails](docs/agent-test-guardrails.md) for the test-scope
check and periodic pruning prompt.

## Fresh Machine Bootstrap

```bash
# 1. Homebrew
/bin/bash -c "$(curl -fsSL \
  https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
eval "$(/opt/homebrew/bin/brew shellenv)"

# 2. mise (official installer)
curl https://mise.run | sh
eval "$(~/.local/bin/mise activate zsh)"

# 3. Clone (with submodules)
git clone --recurse-submodules git@github.com:ramirez-justin/dotfiles.git \
  ~/Repositories/dotfiles
cd ~/Repositories/dotfiles
git checkout gametime  # work machine — skip for personal

# 4. Install packages needed for authentication, including 1Password CLI
mise run brew-install

# 5. Authenticate 1Password CLI (open 1Password desktop app first)
op account add

# 6. Run the managed bootstrap, including Chalk CLI installation
mise run bootstrap

# 7. Authenticate Chalk through the browser with the work Google account
chalk login

# 8. Open a new shell, then create ~/.zshrc.local for machine-specific
#    shell config
# 9. Copy snowflake/.snowflake/connections.toml.example to
#    ~/.snowflake/connections.toml and verify with:
#    snow connection test -c default
```

> On subsequent runs, `mise run bootstrap` updates managed packages, including
> the Chalk CLI. It requires 1Password to be authenticated. Chalk login state
> remains in `~/.chalk.yml`.

## Branches

| Branch     | Machine             |
| ---------- | ------------------- |
| `main`     | Personal Mac        |
| `gametime` | Work Mac (Gametime) |

Work on shared config on `main`. Merge into `gametime` to pick up changes:

```bash
git checkout main
# make changes, commit
git checkout gametime
git merge main
```

## Daily Commands

```bash
mise run link            # re-stow all topics without package changes
mise run update          # git pull --rebase + re-link + Pi package updates
mise run check           # Pi validation + full Python and Bun test suites
mise run doctor          # machine health and offline Pi startup

# Agent integrations resolve credentials from 1Password at runtime.
# Authenticate op before launching Pi or Claude Code.
# After updating a legacy machine, run: mise run migrate-agent-secrets

# Install/update Cortex Code for Pi Snowflake work
mise run snowflake-ai-kit-install
mise run chalk-install  # install/update Chalk CLI without full bootstrap

# Lightweight local Pi workflow commands:
# /brainstorm, /write-plan, /execute-plan, /debug, /tdd, /finish, /code-review

# Pi personal workflows:
# - Subagents: npm:@tintinweb/pi-subagents with model-tiered agents.
#   Agent definitions in pi/.pi/agent/agents/ select tiers and reasoning.
#   Edit pi/.pi/agent/extensions/model-tiers.json to change a tier's model,
#   then /reload or restart Pi before spawning agents (an unloaded alias
#   falls back to the parent model). Use /agents to manage.
# - Memory: see "Pi Memory" below.
# - Skill creation: use the skill-creation skill to draft local skills under
#   pi/.pi/agent/skills/.
mise run brew-dump       # regenerate Brewfile after installing new packages
# Pull latest nvim config and commit the submodule pointer
mise run nvim-update
mise run submodule-update # update all submodules to latest

dots                     # cd ~/Repositories/dotfiles
```

## Pi npm Audit Gate

`mise run pi-update` gates Pi extension packages with
`pi/.pi/agent/bin/pi-npm-audit.py`. It runs `npm audit fix` (without
`--force`) when the live audit finds high or critical issues, then rechecks.
Audit errors, malformed output, and any high or critical finding fail
the update; moderate and lower findings are allowed.

## Pi Planning and Execution

Local `writing-plans` and `executing-plans` skills own the planning and
execution workflow. `/write-plan` produces concrete, reviewable steps and
hands an approved build request to `/execute-plan` automatically, without an
execution-mode menu. Planning-only requests do not start implementation.
Execution routes one writer, reviews the actual diff and verification evidence,
and uses an independent verifier for meaningful changes. Worktrees are optional
when isolation helps. Plans in `docs/superpowers/plans` and task-specific specs
are temporary unless explicitly retained.

Lightweight local prompts cover brainstorming, TDD, debugging, verification,
and review with inline guidance; Pi installs no Superpowers package.
Run `mise run check` for agent configuration validation and the full Python
and Bun suites. Use `mise run check-agent-tiers`, `mise run check-ponytail`,
and `mise run check-memory` for focused debugging. `mise run doctor` checks
machine health separately.

By default, `check-agent-tiers` lints the working copy of staged, unstaged,
and untracked Markdown. To lint only what you plan to ship:

```sh
mise run check-agent-tiers -- --staged
mise run check-agent-tiers -- --range HEAD^ HEAD
```

`--staged` lints index content. `--range BASE HEAD` compares the two commits
and lints changed Markdown as it exists at `HEAD`. Both still validate Pi
configuration and models in the current checkout.

## Pi Memory

Pi has two separate memory systems:

- **Curated durable memory** is the authority for preferences and facts. It is
  Markdown under `pi/.pi/agent/memory/`, governed by the `memory-governor`
  extension and the `memory-management` skill. `USER.md` holds preferences,
  `WORKFLOWS.md` holds workflow conventions, and `PROJECTS.md` indexes
  per-repository files in `memory/projects/` (named from the `origin` remote,
  such as `github.com--owner--repo.md`) plus a small unscoped fallback.
  User, workflow, and current-project memory are injected each run;
  `memory_read` reads other indexed projects. Only an explicit `Remember`
  prefix (colon optional, followed by whitespace and content) writes
  automatically; `/memory-audit` removes exact duplicate bullets.
- **Context-mode history** (`ctx_search`, stored in SQLite) is searchable
  session evidence, not curated preference authority. Promote durable lessons
  into the Markdown files instead of relying on history.

## Pi Command Guardrails

The `tool-rules` extension
(`pi/.pi/agent/extensions/tool-rules/`) checks shell text just before a tool
runs. The fixed table is `RULES` in `rules.ts`:

| Rule | Action |
| --- | --- |
| `snowflake-terraform`: Terraform/Terragrunt plan/apply | Block in scope |
| `uv-dbt`: `uv dbt`, `uv run dbt` | Block; use installed dbt |
| `git-merge`: `git merge`, `gh pr merge` | Confirm |
| `force-push`: `-f`, `--force[-with-lease]`, `+refspec` | Confirm |
| `recursive-force-rm`: `rm` with recursive and force | Confirm |

- **Producers:** `bash` (`command`, session cwd), context-mode
  `ctx_execute` with `language: shell` (`code`), and `ctx_batch_execute`
  (`commands[].command`), raw or `context_mode_`-prefixed. Malformed shell
  payloads, including empty batches, are blocked. Other tools and
  JS/Python code are not inspected.
- **Snowflake scope:** a cwd path component exactly `snowflake-objects` (or
  a descendant). This is a path heuristic, not provider identity.
  Context-mode resolves omitted or relative cwd elsewhere, so Terraform plan
  or apply there is blocked until an absolute cwd is supplied.
- **Decisions:** every batch item is classified first; any block wins.
  Confirm shows one dialog per call (tool, cwd, exact commands). Dialogs
  are serialized, and no approval is cached. No UI (print/JSON or SDK),
  refusal, cancellation, or dialog failure blocks. Reasons never echo the
  command.
- **Limits:** regexes match text, not shell semantics. Quoted examples such
  as `printf 'uv run dbt'` or `rg "rm -rf"` match on purpose. Aliases,
  scripts, dynamically built commands, `cd` or `-chdir` into a new scope,
  JS/Python child processes, isolated subagents, extension child processes,
  other executors, and later trusted `tool_call` handlers that mutate input
  are not covered. It is not a sandbox or permission boundary; broader
  safety instructions still apply.
- **Activation:** `~/.pi/agent/extensions` links to this repository, so run
  `/reload` or start a new Pi session after changes.
- **Rollback:** add `"-extensions/tool-rules/index.ts"` to `extensions` in
  `pi/.pi/agent/settings.json`, then `/reload`; no files need deleting.

Test: `mise exec -- bun test ./pi/.pi/agent/tests/tool-rules.test.ts`.

## Pi MCP Confirmations

Linear and Notion use the installed MCP adapter's native `approveTools`
confirmation dialogs for reviewed mutation-name patterns in
`pi/.pi/agent/mcp-adapter.json`. Reads stay prompt-free; full-change previews
and approval in chat remain required.

The dialog truncates argument previews at 500 characters. Prefer **Allow
once**. **Allow for session** grants the matching tool definition and arguments
and can persist on session branches across resume/navigation. **Allow server
for this session** grants all tools and arguments on that server; this broad
grant clears on reload, session replacement/resume, or branch navigation.
Fresh unapproved headless writes matching the patterns block.

Unknown unmatched tool names, trusted project overrides, other approval
brokers, shell/CLI paths, and other servers are outside this guarantee.
Recheck the cached tool inventory and add behavior cases when a tool update
exposes an unreviewed mutation.

`namespaceProxyTools: false` omits the five redundant `mcp__<server>`
shortcuts. Use the main `mcp` gateway or direct tools instead; both keep their
existing approval checks. Agent `mcp:<server>` references that need those
shortcuts will not resolve. Restore the default by removing this setting.

Run `/reload` or start a new session to activate config changes. To roll back
confirmation gating, restore/remove only the Linear and Notion `approveTools`
fields and reload.
Rollback removes this extra gate, not the prose approval requirements.

Test: `mise exec -- bun test ./pi/.pi/agent/tests/mcp-approval.test.ts`.

## Pi Session Flow

These global settings and extensions apply to every project through the
`pi` Stow topic. Restart Pi after changing them.

- **Automatic compaction:** `compaction.enabled` is `true` in
  `pi/.pi/agent/settings.json` with native defaults (16384 reserved
  tokens, 20000 recent tokens kept). Compaction happens in place in the
  same session, including between a tool batch and the next model
  request. Compaction makes additional summarization requests to the
  current model, which use quota or billing depending on the provider.
  Summaries are lossy, original entries stay stored, and a summary grants
  no new authorization. Run `/compact [focus]` manually at any time.
  Compaction does not stop running subagents. Set `enabled` to `false`
  to return to manual-only compaction.
- **Manual handoff:** `/handoff <next goal>` (interactive only) drafts
  context for a new session from the current projected history, which
  reflects compactions and context edits. It makes one extra request to
  the current model with no tools; that request also uses quota or
  billing and is lossy. You can cancel while it generates, then edit or
  cancel the draft. Accepting opens a new session linked to the current
  one, with the edited draft unsent in the editor. Nothing is submitted
  automatically. Cancellation, failed, truncated, or blank output, and
  unsafe state all leave the current session unchanged. If Pi's session
  switch itself fails partway, Pi reports an extension error instead;
  the active session may already have changed, and the original stays
  available through `/resume`.
- **Handoff guard:** before generation, after generation, and right
  before switching, the guard requires an idle session with nothing
  queued, no queued or running subagents, and no unread live subagent
  results; ask Pi to collect results with `get_subagent_result`. It uses
  the documented pi-subagents registry and blocks if that is missing or
  incompatible. It cannot stop other trusted extensions from starting
  work during their own switch handlers. The extension is adapted from
  Pi's MIT-licensed example; see `extensions/handoff/LICENSE`.
- **Failure-loop redirect:** after three consecutive identical turns in
  which every tool call failed (same tools, arguments, errors, and
  details), one visible note asks the model to change approach or report
  the blocker. It only counts tool results marked as errors, not error
  text or other stagnation, and it exempts `get_subagent_result` and
  `lens_diagnostics` polling. It never rewrites errors, blocks tools, or
  starts another run. Isolated subagents may not load it. It is advisory,
  not a sandbox or permission rule.
- **Scripted workflows off:** `workflowsEnabled` is `false` in
  `pi/.pi/agent/subagents.json`, so `SubagentWorkflow` is not registered
  while the ordinary `Agent` tool remains. To re-enable globally, set it
  to `true` there and restart Pi. The `/agents` Settings toggle writes a
  project-only `.pi/subagents.json` override, not this global file.
- **Rollback:** revert the commit and restart Pi, or exclude one
  extension with `"-extensions/<name>/index.ts"` in `extensions`.

Tests: `failure-loop.test.ts`, `handoff.test.ts`, and
`session-flow.test.ts` under `pi/.pi/agent/tests/`.

## Chalk and Pi

Pi reaches Chalk through the hosted MCP server using personal credentials from
the Chalk CLI. Authenticate once after installation:

```bash
chalk login
```

If Pi reports that Chalk is not installed, run:

```bash
mise run chalk-install
```

If Pi reports that Chalk is not authenticated, rerun `chalk login`, restart Pi,
and reconnect the `chalk` MCP server. Credentials remain in `~/.chalk.yml` and
must not be copied into this repository.

## Machine-Specific Secrets

Raw secrets never live in this repo. Shell-only machine settings belong in
`~/.zshrc.local` (not committed). Tracked agent configs contain no raw
credentials. Secret reference files use 1Password item references, and
launchers resolve their values at runtime.

```zsh
# ~/.zshrc.local
export GITHUB_TOKEN=$(op read "op://Work/GitHub Token/credential")
export TG_ROLE_ARN="arn:aws:iam::..."   # non-secret, machine-specific
# aws-ecr-login alias with account-specific ECR URL
```

## Editing a Config

**Repo files are real. `~/.config/...` paths are symlinks pointing into the
repo.**

```text
~/.config/tmux  →  ~/Repositories/dotfiles/tmux/.config/tmux
~/.zshrc        →  ~/Repositories/dotfiles/zsh/.zshrc
```

Editing `~/.config/tmux/tmux.conf` edits through the symlink directly in the
repo. The change is live immediately and appears in the worktree; stage and
commit it normally:

```bash
nvim ~/.config/tmux/tmux.conf   # edits the repo file via symlink
dots
git add tmux/
git commit -m "feat(tmux): ..."
git push
```

## Adding a New Topic

```bash
# 1. Create the topic folder mirroring $HOME
mkdir -p ~/Repositories/dotfiles/mytool/.config/mytool

# 2. Copy existing config
cp -r ~/.config/mytool ~/Repositories/dotfiles/mytool/.config/mytool

# 3. Add topic to the stow commands in mise.toml (link, unlink tasks)
#    Current topics include:
#    zsh nvim tmux ghostty gh-dash gh git mise claude pi eza marimo snowflake

# 4. Stow it
stow --dir=~/Repositories/dotfiles --target=$HOME --restow mytool

# 5. Commit
git add mytool/ mise.toml
git commit -m "feat: add mytool topic"
```

## Submodules

`nvim` and `eza-themes` are git submodules with their own repos.

```bash
# Clone dotfiles with submodules
git clone --recurse-submodules <repo>

# Update a submodule to its latest commit
mise run nvim-update

# Update all submodules
mise run submodule-update
```
