"""Run the agent tier checker against temporary repository copies."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[4]
AGENT = Path("pi/.pi/agent")
SCRIPT = ROOT / AGENT / "bin/check-agent-tiers.py"
MAPPING = AGENT / "extensions/model-tiers.json"
EXTENSION = AGENT / "extensions/model-tiers.ts"
COPIED = [
    AGENT / "agents",
    AGENT / "settings.json",
    AGENT / "subagents.json",
    AGENT / "skills/writing-plans/SKILL.md",
    AGENT / "skills/executing-plans/SKILL.md",
    AGENT / "skills/ponytail-review/SKILL.md",
    MAPPING,
]
# Fake mise: list a catalog only when Pi loads the repository tier extension.
MISE = (
    f"#!{sys.executable}\n"
    + r"""
import os, sys
extension = os.path.join(os.getcwd(), "pi/.pi/agent/extensions/model-tiers.ts")
expected = ["exec", "--", "pi", "--offline", "-e", extension, "--list-models"]
if sys.argv[1:] != expected:
    sys.exit(f"unexpected mise call: {sys.argv[1:]}")
print("provider model context")
print(open(os.environ["CATALOG"]).read())
"""
)


class CheckAgentTiersTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.outside = Path(directory.name).resolve()
        self.repo = self.outside / "repo"
        for relative in COPIED:
            source, target = ROOT / relative, self.repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)
        git = ["git", "-C", str(self.repo)]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run(
            [
                *git,
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "-qm",
                "fixture",
            ],
            check=True,
        )
        bin_dir = self.outside / "bin"
        bin_dir.mkdir()
        (bin_dir / "mise").write_text(MISE)
        (bin_dir / "mise").chmod(0o700)
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "CATALOG": str(self.outside / "catalog.txt"),
        }
        self.set_catalog(self.mapping().values(), aliases=self.mapping())

    def mapping(self):
        return json.loads((self.repo / MAPPING).read_text())

    def write_mapping(self, mapping):
        (self.repo / MAPPING).write_text(json.dumps(mapping))

    def set_catalog(self, models, aliases=()):
        lines = [model.replace("/", " ", 1) for model in models]
        lines += [f"tiers {tier}" for tier in aliases]
        Path(self.env["CATALOG"]).write_text("\n".join(lines))

    def edit_packages(self, edit):
        path = self.repo / AGENT / "settings.json"
        settings = json.loads(path.read_text())
        settings["packages"] = edit(settings["packages"])
        path.write_text(json.dumps(settings))

    def edit_agent(self, name, old, new):
        path = self.repo / AGENT / "agents" / name
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))

    def run_checker(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_fails(self, message):
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stderr)

    def test_accepts_current_configuration(self):
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_staged_scope_uses_index_content_not_worktree(self):
        name = "staged.md"
        path = self.repo / name
        path.write_text("# Staged\n")
        subprocess.run(["git", "add", name], cwd=self.repo, check=True)
        path.write_text("x" * 81 + "\n")
        (self.repo / "draft.md").write_text("x" * 81 + "\n")

        default = self.run_checker()
        self.assertEqual(default.returncode, 1)
        self.assertIn("staged.md:1: line exceeds", default.stderr)
        self.assertIn("draft.md:1: line exceeds", default.stderr)
        staged = self.run_checker("--staged")
        self.assertEqual(staged.returncode, 0, staged.stderr)

        subprocess.run(["git", "add", name], cwd=self.repo, check=True)
        path.write_text("# Fixed only in the worktree\n")
        staged = self.run_checker("--staged")
        self.assertEqual(staged.returncode, 1)
        self.assertIn("staged.md:1: line exceeds", staged.stderr)
        self.assertNotIn("draft.md", staged.stderr)

    def test_range_scope_reads_committed_content(self):
        name = "published.md"
        path = self.repo / name
        path.write_text("x" * 81 + "\n")
        subprocess.run(["git", "add", name], cwd=self.repo, check=True)
        subprocess.run(
            [
                "git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "commit", "-qm", "publish",
            ],
            cwd=self.repo,
            check=True,
        )
        path.unlink()
        (self.repo / "draft.md").write_text("x" * 81 + "\n")

        committed = self.run_checker("--range", "HEAD^", "HEAD")
        self.assertEqual(committed.returncode, 1)
        self.assertIn("published.md:1: line exceeds", committed.stderr)
        self.assertNotIn("draft.md", committed.stderr)
        empty = self.run_checker("--range", "HEAD", "HEAD")
        self.assertEqual(empty.returncode, 0, empty.stderr)

    def test_rejects_previous_default_model(self):
        path = self.repo / AGENT / "settings.json"
        settings = json.loads(path.read_text())
        settings["defaultModel"] = "gpt-6.1-sol"
        path.write_text(json.dumps(settings))
        self.assert_fails("expected defaultModel=gpt-6.2-sol, got gpt-6.1-sol")

    def test_accepts_mapping_only_upgrade(self):
        mapping = {**self.mapping(), "tier-2": "openai-codex/gpt-7-sol"}
        self.write_mapping(mapping)
        self.set_catalog(mapping.values(), aliases=mapping)
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_agent_alias_and_thinking_drift(self):
        self.edit_agent(
            "worker.md", "model: tiers/tier-2", "model: openai-codex/gpt-6.1-sol"
        )
        self.edit_agent("Plan.md", "thinking: xhigh", "thinking: high")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1)
        self.assertIn("worker.md: expected model tiers/tier-2", result.stderr)
        self.assertIn("Plan.md: expected thinking xhigh", result.stderr)

    def test_rejects_reader_and_reviewer_tier_drift(self):
        for name, tier, drifted in (
            ("simplifier.md", "tier-3", "tier-4"),
            ("verifier.md", "tier-4", "tier-3"),
            ("Explore.md", "tier-5", "tier-4"),
        ):
            with self.subTest(name):
                old, new = f"model: tiers/{tier}", f"model: tiers/{drifted}"
                self.edit_agent(name, old, new)
                self.assert_fails(f"{name}: expected model tiers/{tier}")
                self.edit_agent(name, new, old)

    def test_rejects_invalid_mapping(self):
        mapping = self.mapping()
        for name, invalid in {
            "list": [],
            "missing tier": {k: v for k, v in mapping.items() if k != "tier-5"},
            "extra tier": {**mapping, "tier-6": "anthropic/claude-opus-5-5"},
            "non-string": {**mapping, "tier-1": 7},
            "no provider": {**mapping, "tier-1": "claude-opus-5-5"},
            "virtual": {**mapping, "tier-1": "tiers/tier-2"},
        }.items():
            with self.subTest(name):
                self.write_mapping(invalid)
                self.assert_fails(str(MAPPING))

    def test_rejects_targets_missing_from_catalog(self):
        mapping = self.mapping()
        missing = mapping["tier-1"]
        others = [m for m in mapping.values() if m != missing]
        self.set_catalog(others, aliases=mapping)
        self.assert_fails(f"Pi model catalog does not contain {missing}")

    def test_rejects_unregistered_alias(self):
        mapping = self.mapping()
        aliases = ["tier-1", "tier-2", "tier-3", "tier-4"]
        self.set_catalog(mapping.values(), aliases=aliases)
        self.assert_fails("Pi model catalog does not contain tiers/tier-5")

    def test_requires_unpinned_claude_bridge(self):
        bridge = "npm:pi-claude-bridge"
        for name, edit, message in (
            (
                "missing",
                lambda packages: [p for p in packages if p != bridge],
                f"missing package {bridge}",
            ),
            (
                "pinned",
                lambda packages: [
                    f"{bridge}@0.13.0" if p == bridge else p for p in packages
                ],
                "Claude bridge must be unpinned",
            ),
        ):
            with self.subTest(name):
                original = (self.repo / AGENT / "settings.json").read_text()
                self.edit_packages(edit)
                try:
                    self.assert_fails(message)
                finally:
                    (self.repo / AGENT / "settings.json").write_text(original)

    def test_rejects_mothballed_claude_provider(self):
        for source in (
            "npm:pi-claude-code-provider",
            "npm:pi-claude-code-provider@0.6.0",
        ):
            with self.subTest(source):
                original = (self.repo / AGENT / "settings.json").read_text()
                self.edit_packages(lambda packages, s=source: [*packages, s])
                try:
                    self.assert_fails("pi-claude-code-provider is mothballed")
                finally:
                    (self.repo / AGENT / "settings.json").write_text(original)

    def test_rejects_superpowers_package(self):
        source = "git:https://github.com/obra/superpowers.git"
        for name, entry in (
            ("exact", source),
            ("pinned", {"source": f"{source}@v5.0.0", "skills": []}),
        ):
            with self.subTest(name):
                original = (self.repo / AGENT / "settings.json").read_text()
                self.edit_packages(lambda packages, e=entry: [*packages, e])
                try:
                    self.assert_fails("Superpowers is not configured for Pi")
                finally:
                    (self.repo / AGENT / "settings.json").write_text(original)

    def test_retains_unrelated_validation(self):
        self.edit_agent("simplifier.md", "isolated: true", "isolated: false")
        self.assert_fails("expected isolated=true")

    def test_rejects_inherited_reader_prompt_or_skills(self):
        for name in ("verifier.md", "Explore.md"):
            path = self.repo / AGENT / "agents" / name
            original = path.read_text()
            for key, invalid, expected in (
                ("prompt_mode", "append", "replace"),
                ("prompt_mode", None, "replace"),
                ("skills", "true", "false"),
                ("skills", None, "false"),
            ):
                with self.subTest(agent=name, key=key, invalid=invalid):
                    lines = [
                        line for line in original.splitlines()
                        if not line.startswith(f"{key}:")
                    ]
                    if invalid is not None:
                        lines.insert(1, f"{key}: {invalid}")
                    path.write_text("\n".join(lines) + "\n")
                    try:
                        self.assert_fails(f"{name}: expected {key}={expected}")
                    finally:
                        path.write_text(original)

    def test_rejects_inherited_simplifier_prompt_or_skills(self):
        # Append mode or inherited skills would reintroduce the parent remit.
        for old, new, message in (
            ("prompt_mode: replace", "prompt_mode: append", "prompt_mode=replace"),
            ("skills: false", "skills: true", "skills=false"),
        ):
            with self.subTest(message):
                self.edit_agent("simplifier.md", old, new)
                self.assert_fails(f"expected {message}")
                self.edit_agent("simplifier.md", new, old)


if __name__ == "__main__":
    unittest.main()
