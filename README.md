# dotfiles

Personal macOS development environment managed with mise + GNU Stow + Homebrew + 1Password.

## Stack

| Tool | Role |
|------|------|
| [mise](https://mise.jdx.dev) | Task runner, tool version management |
| [GNU Stow](https://www.gnu.org/software/stow/) | Symlink management |
| [Homebrew](https://brew.sh) | Package management via `Brewfile` |
| [1Password CLI](https://developer.1password.com/docs/cli/) | Secret injection |
| git branches | Machine-specific config (`main` = personal, `gametime` = work) |

## Structure

Topic-based layout — each folder mirrors `$HOME`. Stow creates symlinks from the repo into the live system.

```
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
├── claude/          # → ~/.claude/CLAUDE.md, statusline.sh
├── pi/              # → ~/.pi/agent/settings.json, AGENTS.md, env.zsh, prompts/
├── eza/             # → ~/.config/eza/ (submodule: eza-themes)
└── marimo/          # → ~/.config/marimo/
```

## Fresh Machine Bootstrap

```bash
# 1. Homebrew
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
eval "$(/opt/homebrew/bin/brew shellenv)"

# 2. mise (official installer)
curl https://mise.run | sh
eval "$(~/.local/bin/mise activate zsh)"

# 3. Clone (with submodules)
git clone --recurse-submodules git@github.com:ramirez-justin/dotfiles.git ~/Repositories/dotfiles
cd ~/Repositories/dotfiles
git checkout gametime  # work machine — skip for personal

# 4. Install packages (includes 1password-cli)
mise run brew-install

# 5. Install oh-my-zsh + third-party plugins (alias-tips, zsh-completions)
mise run install-omz

# 6. Authenticate 1Password CLI (open 1Password desktop app first)
op account add

# 7. Inject secrets and link
mise run inject-secrets
mise run link

# 8. Open a new shell, then create ~/.zshrc.local with machine-specific secrets
```

> On subsequent runs `mise run bootstrap` does steps 4, 5, and 7 in one command (requires 1Password already authenticated).

## Branches

| Branch | Machine |
|--------|---------|
| `main` | Personal Mac |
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
mise run link            # re-stow all topics (safe to run anytime)
mise run update          # git pull --rebase + re-link
mise run inject-secrets  # write 1Password secrets into local-only Pi/SOFIA env files
mise run brew-dump       # regenerate Brewfile after installing new packages
mise run nvim-update     # pull latest nvim config; commit only a changed submodule pointer
mise run check           # all Python tests, Node routing test, offline Bun tier test
mise run pi-update       # update Pi extensions, gate npm audit, add new LiteLLM models, then run check
mise run submodule-update # update all submodules to latest

dots                     # cd ~/Repositories/dotfiles
```

`pi-update` runs `pi/.pi/agent/bin/litellm-model-sync.py`, which appends
LiteLLM gateway models reported with `mode: chat` that `models.json` lacks.
It never edits or removes existing entries, defaults, or tiers; new entries
carry only the gateway's id, display name, and token limits, so add pricing,
thinking, or image support by hand. Credentials live in local-only
`~/.pi/agent/auth.json`: the LiteLLM `api_key` entry's `key` is
`!op read 'op://dev_vault/LiteLLM/credential'`, not a resolved secret.
Pi caches that command's result in memory for the process lifetime (no TTL);
restart Pi to refresh it. The sync command separately resolves it once per run
from `auth.json` beside the catalog path, without persisting the result. Legacy
provider `!command` apiKey values still take precedence. Credential output is
never printed, and any auth, network, or response error leaves the catalog
untouched.

## Python Tools

The repository and global mise configuration select Python 3.13. Python CLI
applications use mise's `pypi:` backend and the existing Homebrew `uv`, with
separate virtual environments so dependency updates cannot conflict across
commands. SQLFluff tracks 4.x releases; pytest includes pytest-cov in its own
environment. Run `mise install` after changing the configuration.

The deprecated `default_packages_file` setting is no longer used. Its empty
legacy file remains only to preserve existing Stow links. Install libraries
such as requests or click into project environments (`uv venv`), not the
shared interpreter. Python remote plugins, if added to Neovim, need a
dedicated provider environment containing pynvim.

## Machine-Specific Secrets

Secrets never live in this repo. Each machine has a `~/.zshrc.local` (not committed) that sources credentials from 1Password:

```zsh
# ~/.zshrc.local
export GITHUB_TOKEN=$(op read "op://Work/GitHub Token/credential")
export TG_ROLE_ARN="arn:aws:iam::..."   # non-secret, machine-specific
# aws-ecr-login alias with account-specific ECR URL
```

## Editing a Config

**Repo files are real. `~/.config/...` paths are symlinks pointing into the repo.**

```
~/.config/tmux  →  ~/Repositories/dotfiles/tmux/.config/tmux  (real files here)
~/.zshrc        →  ~/Repositories/dotfiles/zsh/.zshrc          (real file here)
```

So editing `~/.config/tmux/tmux.conf` edits through the symlink directly into the repo. The change is live immediately and already staged — just commit:

```bash
nvim ~/.config/tmux/tmux.conf   # edits the repo file via symlink
dots
git add tmux/
git commit -m "feat(tmux): ..."
git push
```

## Pi Agent Model Tiers

Pi subagents in `pi/.pi/agent/agents/` select a `tiers/tier-N` preset alias and
no thinking level. `pi/.pi/agent/extensions/model-tiers.json` fixes each
preset's exact physical LiteLLM model and thinking effort; the preset effort
replaces the caller's. All presets also appear in the model picker:

| Tier | Model | Effort | Agents |
|---|---|---|---|
| 1 | `litellm/anthropic/claude-opus-5-6` | xhigh | AdvancedPlan, oracle |
| 2 | `litellm/anthropic/claude-sonnet-5-6` | xhigh | Plan, implementer, worker |
| 3 | `litellm/openai/gpt-6.2-sol` | max | researcher, reviewer, simplifier, verifier |
| 4 | `litellm/openai/gpt-6.2-sol` | low | Explore |
| 5 | `litellm/openai/gpt-6-luna` | max | selectable, no assigned role |

- To change a preset's model or effort, edit the mapping file, update this table
  and the expected mapping in `test_agent_workflow.py` and
  `model-tiers.test.ts`, then run `mise run check-agent-tiers`. Run `/reload`
  or restart Pi before spawning agents.
- A registered alias rejects missing, virtual, or credential-less targets
  instead of falling back. The aliases exist only while
  `extensions/model-tiers.ts` loads successfully. If it is disabled or a
  missing/malformed mapping prevents loading, pi-subagents may silently fall
  back to the parent model. Resolve extension-load diagnostics and validate
  the tier configuration before spawning agents.
- Startup defaults in `settings.json` select `litellm/openai/gpt-6.2-sol`
  with `high` thinking. The tracked model catalog enables reasoning for it.
- Pi clamps a preset's effort to the physical model. The tracked catalog
  supports every current preset effort; `test_agent_workflow.py` checks this.
- `mise run check-agent-tiers` verifies the matrix offline.

## Pi Session Lifecycle

- Native automatic compaction is enabled in `pi/.pi/agent/settings.json`.
- `/handoff <goal>` (`extensions/handoff/`) drafts context for a new
  parent-linked session using one request to the current model. You can edit or
  cancel the draft. It opens unsent in the new session's editor and is never
  sent automatically. It refuses while work or subagents are pending, while
  subagent results are unread, or when subagent state cannot be verified.
- `extensions/failure-loop/` adds one visible advisory note after three
  consecutive identical all-failed tool batches. It never blocks tools or
  starts extra runs.
- `mise run check` covers both offline in `handoff.test.ts`,
  `failure-loop.test.ts`, and `session-flow.test.ts`.

## Adding a New Topic

```bash
# 1. Create the topic folder mirroring $HOME
mkdir -p ~/Repositories/dotfiles/mytool/.config/mytool

# 2. Copy existing config
cp -r ~/.config/mytool ~/Repositories/dotfiles/mytool/.config/mytool

# 3. Add topic to the stow commands in mise.toml (link, unlink tasks)
#    Current topics include: zsh nvim tmux ghostty gh-dash gh git mise claude pi eza marimo aws lazygit rectangle sofia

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
