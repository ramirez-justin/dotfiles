import argparse
import json
import pathlib
import re
import subprocess
import sys

parser = argparse.ArgumentParser(
    description="Check current Pi config and lint changed Markdown."
)
scopes = parser.add_mutually_exclusive_group()
scopes.add_argument("--staged", action="store_true", help="lint index changes")
scopes.add_argument(
    "--range", nargs=2, metavar=("BASE", "HEAD"), help="lint changes at HEAD"
)
options = parser.parse_args()

root = pathlib.Path.cwd()
agents = root / "pi/.pi/agent/agents"
settings_path = root / "pi/.pi/agent/settings.json"
# Agents use tier aliases; this mapping alone selects their physical models.
mapping_path = root / "pi/.pi/agent/extensions/model-tiers.json"
tier_extension = root / "pi/.pi/agent/extensions/model-tiers.ts"

expected = {
    "AdvancedPlan.md": ("tiers/tier-1", "max"),
    "Explore.md": ("tiers/tier-5", "max"),
    "implementer.md": ("tiers/tier-1", "high"),
    "oracle.md": ("tiers/tier-1", "max"),
    "Plan.md": ("tiers/tier-2", "xhigh"),
    "researcher.md": ("tiers/tier-3", "high"),
    "reviewer.md": ("tiers/tier-2", "max"),
    "simplifier.md": ("tiers/tier-3", "max"),
    "verifier.md": ("tiers/tier-4", "max"),
    "worker.md": ("tiers/tier-2", "high"),
}


def frontmatter(path):
    text = path.read_text()
    parts = text.split("---", 2)
    if len(parts) != 3:
        raise ValueError(f"{path}: missing YAML frontmatter")
    values = {}
    for line in parts[1].splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            values[key] = value
    return values


errors = []
for name, (model, thinking) in expected.items():
    path = agents / name
    if not path.is_file():
        errors.append(f"missing required agent: {path}")
        continue
    values = frontmatter(path)
    if values.get("model") != model:
        errors.append(
            f"{path}: expected model {model}, got "
            f"{values.get('model')}"
        )
    if values.get("thinking") != thinking:
        errors.append(
            f"{path}: expected thinking {thinking}, got "
            f"{values.get('thinking')}"
        )

mapping = json.loads(mapping_path.read_text())
tiers = {model.removeprefix("tiers/") for model, _thinking in expected.values()}
if not isinstance(mapping, dict) or set(mapping) != tiers:
    errors.append(f"{mapping_path}: expected exactly {sorted(tiers)}")
    mapping = {}
for tier, target in mapping.items():
    if (
        not isinstance(target, str)
        or not re.fullmatch(r"[^/\s]+/\S+", target)
        or target.startswith("tiers/")
    ):
        errors.append(
            f"{mapping_path}: {tier} must map to a physical provider/model"
        )

# Standalone prompts prevent inherited parent workflows broadening the remit.
agent_invariants = {
    "simplifier.md": {
        "tools": "read, grep, find",
        "isolated": "true",
        "prompt_mode": "replace",
        "skills": "false",
    },
    "verifier.md": {"prompt_mode": "replace", "skills": "false"},
    "Explore.md": {"prompt_mode": "replace", "skills": "false"},
}
for name, invariants in agent_invariants.items():
    path = agents / name
    if not path.is_file():
        continue
    values = frontmatter(path)
    for key, value in invariants.items():
        if values.get(key) != value:
            errors.append(f"{path}: expected {key}={value}")

subagents_path = root / "pi/.pi/agent/subagents.json"
subagents = json.loads(subagents_path.read_text())
if subagents.get("fallbackSubagent") != "none":
    errors.append(f"{subagents_path}: expected fallbackSubagent=none")


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8")


def changed_markdown():
    # Enumerate and read from the same source so an unstaged fix cannot
    # hide a problem in a staged or committed file.
    diff = ["diff", "--name-only", "-z"]
    if options.staged or options.range:
        diff += ["--no-renames", "--diff-filter=AMT"]
    if options.staged:
        commands, prefix = [[*diff, "--cached", "--"]], ":"
    elif options.range:
        try:
            base, head = (
                git(
                    "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"
                ).strip()
                for ref in options.range
            )
        except subprocess.CalledProcessError:
            parser.error("--range requires two valid commit refs")
        commands, prefix = [[*diff, base, head, "--"]], f"{head}:"
    else:
        commands, prefix = [
            [*diff, "--"],
            [*diff, "--cached", "--"],
            ["ls-files", "--others", "--exclude-standard", "-z"],
        ], None

    paths = {path for command in commands for path in git(*command).split("\0")}
    for name in sorted(paths - {""}):
        path = pathlib.Path(name)
        if path.suffix.lower() != ".md":
            continue
        if prefix is not None:
            yield path, git("cat-file", "blob", prefix + name)
        elif (root / path).is_file():
            yield path, (root / path).read_text()


pi_root = pathlib.Path("pi/.pi/agent")
markers = ("TODO", "TBD")
instructions = {"AGENTS.md", "AGENT.local.md", "CLAUDE.md", "CLAUDE.local.md"}
for relative, text in changed_markdown():
    pi_markdown = relative.is_relative_to(pi_root) and (
        relative.relative_to(pi_root).parts[0] in {"agents", "skills", "prompts"}
        or relative.name in instructions
    )
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 80:
            errors.append(f"{relative}:{number}: line exceeds 80 characters")
        if pi_markdown and any(marker in line for marker in markers):
            errors.append(f"{relative}:{number}: unfinished marker")

actual_files = {path.name for path in agents.glob("*.md")}
extra_files = sorted(actual_files - set(expected))
if extra_files:
    errors.append(f"unvalidated agent definitions: {extra_files}")

settings = json.loads(settings_path.read_text())
sources = [
    item if isinstance(item, str) else item.get("source")
    for item in settings.get("packages", [])
]
if "npm:pi-claude-bridge" not in sources:
    errors.append(f"{settings_path}: missing package npm:pi-claude-bridge")

for source in sources:
    # Local prompts and skills replace the former upstream workflow package.
    if source and source.split("@", 1)[0] == (
        "git:https://github.com/obra/superpowers.git"
    ):
        errors.append(f"{settings_path}: Superpowers is not configured for Pi")
    if source and source.startswith("npm:pi-claude-bridge@"):
        errors.append(f"{settings_path}: Claude bridge must be unpinned")
    if source and source.split("@", 1)[0] == "npm:pi-claude-code-provider":
        errors.append(
            f"{settings_path}: pi-claude-code-provider is mothballed; "
            "use npm:pi-claude-bridge"
        )

for name in ("writing-plans", "executing-plans", "ponytail-review"):
    path = root / "pi/.pi/agent/skills" / name / "SKILL.md"
    if not path.is_file():
        errors.append(f"missing local workflow skill: {path}")
        continue
    try:
        values = frontmatter(path)
    except ValueError as error:
        errors.append(str(error))
        continue
    if values.get("name") != name:
        errors.append(f"{path}: expected skill name {name}")
    if not values.get("description"):
        errors.append(f"{path}: missing skill description")

required_defaults = {
    "defaultProvider": "openai-codex",
    "defaultModel": "gpt-6.2-sol",
    "defaultThinkingLevel": "medium",
}
for key, value in required_defaults.items():
    if settings.get(key) != value:
        errors.append(
            f"{settings_path}: expected {key}={value}, got "
            f"{settings.get(key)}"
        )

if errors:
    print("\n".join(errors), file=sys.stderr)
    raise SystemExit(1)

result = subprocess.run(
    [
        "mise", "exec", "--", "pi", "--offline",
        "-e", str(tier_extension), "--list-models",
    ],
    check=True,
    capture_output=True,
    text=True,
)
catalog = {
    (parts[0], parts[1])
    for line in result.stdout.splitlines()
    if len(parts := line.split()) >= 2
}
for model in sorted({*mapping.values(), *(m for m, _t in expected.values())}):
    provider, model_id = model.split("/", 1)
    if (provider, model_id) not in catalog:
        errors.append(f"Pi model catalog does not contain {model}")

if errors:
    print("\n".join(errors), file=sys.stderr)
    raise SystemExit(1)

print("Pi agent models, defaults, and local workflow skills verified")
