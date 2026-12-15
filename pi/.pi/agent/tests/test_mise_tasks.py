"""Run real mise task shell bodies against stubs and disposable Git fixtures."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[4]
TASKS = tomllib.loads((ROOT / "mise.toml").read_text())["tasks"]
REAL_GIT = shutil.which("git") or ""
NVIM = "nvim/.config/nvim"

CHECK_STAGES = [
    [
        "python3",
        "-m",
        "unittest",
        "discover",
        "-s",
        "pi/.pi/agent/tests",
        "-p",
        "test_*.py",
    ],
    ["node", "--test", "pi/.pi/agent/tests/subagent-routing.test.mjs"],
    [
        "bun",
        "test",
        "./pi/.pi/agent/tests/model-tiers.test.ts",
        "./pi/.pi/agent/tests/handoff.test.ts",
        "./pi/.pi/agent/tests/failure-loop.test.ts",
        "./pi/.pi/agent/tests/session-flow.test.ts",
    ],
]

# Records cwd, argv, and PI_OFFLINE; exits 7 for the configured call.
STUB = (
    f"#!{sys.executable}\n"
    + r"""
import json, os, sys
from pathlib import Path
call = [Path(sys.argv[0]).name, *sys.argv[1:]]
with open(os.environ["CALL_LOG"], "a") as stream:
    stream.write(json.dumps([os.getcwd(), call, os.environ.get("PI_OFFLINE")]) + "\n")
if call == json.loads(os.environ["FAIL_CALL"]):
    raise SystemExit(7)
"""
)

# Wraps real Git: logs subcommands, simulates the submodule update, and
# injects a failure for one subcommand without touching any network.
GIT_STUB = (
    f"#!{sys.executable}\n"
    + r"""
import json, os, subprocess, sys
args = sys.argv[1:]
rest = args[2:] if args[:1] == ["-C"] else args
sub = rest[0]
with open(os.environ["CALL_LOG"], "a") as stream:
    stream.write(json.dumps(sub) + "\n")
if sub == os.environ.get("FAIL_SUB"):
    raise SystemExit(int(os.environ.get("FAIL_CODE", "7")))
if sub == "submodule":
    if os.environ["SUBMODULE_ACTION"] == "advance":
        subprocess.run(
            [os.environ["REAL_GIT"], "-C", os.environ["NVIM_REPO"], "commit",
             "-q", "--allow-empty", "-m", "upstream"],
            check=True,
        )
    raise SystemExit(0)
os.execv(os.environ["REAL_GIT"], [os.environ["REAL_GIT"], *args])
"""
)


def render(name, root):
    return TASKS[name]["run"].replace("{{config_root}}", str(root))


class CheckTaskTests(unittest.TestCase):
    def run_check(self, fail=None):
        with tempfile.TemporaryDirectory() as directory:
            outside = Path(directory).resolve()
            repo = outside / "repo"
            repo.mkdir()
            bin_dir = outside / "bin"
            bin_dir.mkdir()
            log = outside / "calls.jsonl"
            for command in ("python3", "node", "bun"):
                path = bin_dir / command
                path.write_text(STUB)
                path.chmod(0o700)
            env = {
                "PATH": str(bin_dir),
                "CALL_LOG": str(log),
                "FAIL_CALL": json.dumps(fail),
            }
            result = subprocess.run(
                ["/bin/sh", "-c", render("check", repo)],
                cwd=outside,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            calls = (
                [json.loads(line) for line in log.read_text().splitlines()]
                if log.exists()
                else []
            )
            return result, calls, str(repo)

    def expected(self, repo, stages):
        return [
            [repo, call, "1" if call[0] == "bun" else None] for call in stages
        ]

    def test_check_runs_each_stage_once_from_root_with_offline_bun(self):
        result, calls, repo = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, self.expected(repo, CHECK_STAGES))

    def test_check_stops_at_each_failed_stage_and_propagates_status(self):
        for index, call in enumerate(CHECK_STAGES):
            with self.subTest(stage=call[0]):
                result, calls, repo = self.run_check(fail=call)
                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertEqual(
                    calls, self.expected(repo, CHECK_STAGES[: index + 1])
                )

    def test_check_agent_tiers_is_unchanged(self):
        self.assertEqual(
            TASKS["check-agent-tiers"]["run"],
            [
                "python3 {{config_root}}/pi/.pi/agent/tests/test_agent_workflow.py -v",
                "node --test {{config_root}}/pi/.pi/agent/tests/subagent-routing.test.mjs",
                "PI_OFFLINE=1 bun test {{config_root}}/pi/.pi/agent/tests/model-tiers.test.ts",
            ],
        )


MISE_STUB = (
    f"#!{sys.executable}\n"
    + r"""
import json, os, sys
call = sys.argv[1:]
with open(os.environ["CALL_LOG"], "a") as stream:
    stream.write(json.dumps(call) + "\n")
for fail, code in json.loads(os.environ["FAILS"]):
    if call == fail:
        raise SystemExit(code)
"""
)
PI_UPDATE = ["exec", "--", "pi", "update", "--extensions"]
PI_SMOKE = ["exec", "--", "pi", "--offline", "--list-models"]
CHECK = ["run", "check"]


class PiUpdateTaskTests(unittest.TestCase):
    def run_update(self, extension_root=True, fails=()):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            repo = base / "repo"
            repo.mkdir()
            npm_root = base / ".pi/agent/npm"
            if extension_root:
                npm_root.mkdir(parents=True)
                (npm_root / "package.json").write_text("{}")
            bin_dir = base / "bin"
            bin_dir.mkdir()
            (bin_dir / "mise").write_text(MISE_STUB)
            (bin_dir / "mise").chmod(0o700)
            log = base / "calls.jsonl"
            helper = f"{repo}/pi/.pi/agent/bin/pi-npm-audit.py"
            gate = ["exec", "--", "python3", helper, "gate"]
            gate += ["--prefix", str(npm_root)]
            fix = ["exec", "--", "npm", "audit", "fix", "--prefix"]
            fix += [str(npm_root), "--omit=peer", "--legacy-peer-deps"]
            model_sync = f"{repo}/pi/.pi/agent/bin/litellm-model-sync.py"
            names = {
                "gate": gate,
                "fix": fix,
                "sync": ["exec", "--", "python3", model_sync],
            }
            resolved = [
                (names[call] if isinstance(call, str) else call, code)
                for call, code in fails
            ]
            result = subprocess.run(
                ["/bin/bash", "-c", render("pi-update", repo)],
                cwd=base,
                env={
                    "PATH": f"{bin_dir}{os.pathsep}/usr/bin:/bin",
                    "HOME": str(base),
                    "CALL_LOG": str(log),
                    "FAILS": json.dumps(resolved),
                },
                capture_output=True,
                text=True,
                check=False,
            )
            calls = [json.loads(line) for line in log.read_text().splitlines()]
            lookup = {json.dumps(value): key for key, value in names.items()}
            return result, [lookup.get(json.dumps(c), c) for c in calls]

    def test_clean_update_gates_then_checks_and_smokes(self):
        result, calls = self.run_update()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [PI_UPDATE, "gate", "sync", CHECK, PI_SMOKE])

    def test_missing_extension_root_skips_audit(self):
        result, calls = self.run_update(extension_root=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [PI_UPDATE, "sync", CHECK, PI_SMOKE])

    def test_findings_attempt_repair_and_fail_closed_when_unresolved(self):
        result, calls = self.run_update(fails=[("gate", 1), ("fix", 1)])
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(calls, [PI_UPDATE, "gate", "fix", "gate"])

    def test_audit_errors_and_stage_failures_stop_immediately(self):
        for fails, expected in (
            ([("gate", 2)], [PI_UPDATE, "gate"]),
            ([(PI_UPDATE, 7)], [PI_UPDATE]),
            ([("sync", 1)], [PI_UPDATE, "gate", "sync"]),
            ([(CHECK, 7)], [PI_UPDATE, "gate", "sync", CHECK]),
        ):
            with self.subTest(fails=fails):
                result, calls = self.run_update(fails=fails)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(calls, expected)


NPM_GUARD = "no standalone npm latest tool"
NODE_GUARD = "node selectors avoid patch pins"
MISE_CONFIG = "mise/.config/mise/config.toml"
GUARDED_FILES = (
    MISE_CONFIG,
    "pi/.pi/agent/settings.json",
    "claude/.claude/settings.json",
)


class DoctorGuardTests(unittest.TestCase):
    """Execute the decoded doctor guard lines against fixture files."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "repo with space"
        clean = {
            MISE_CONFIG: '[tools]\nnode = "24"\n"npm:npm-check-updates" = "latest"\n',
            "pi/.pi/agent/settings.json": '{"packages": ["npm:context-mode"]}\n',
            "claude/.claude/settings.json": "{}\n",
        }
        for relative, text in clean.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def run_guard(self, label, root=None):
        lines = [
            line
            for line in render("doctor", root or self.root).splitlines()
            if line.startswith(f'check "{label}" ')
        ]
        self.assertEqual(len(lines), 1, lines)
        # Stand-in for doctor's check(): drop the label, return the status.
        script = 'check() { shift; "$@"; }\n' + lines[0]
        return subprocess.run(
            ["/bin/sh", "-c", script],
            capture_output=True,
            text=True,
            check=False,
        )

    def append(self, relative, text):
        with (self.root / relative).open("a") as stream:
            stream.write(text)

    def test_clean_fixture_and_real_repo_pass_both_guards(self):
        for root in (self.root, ROOT):
            for label in (NPM_GUARD, NODE_GUARD):
                with self.subTest(root=root, label=label):
                    result = self.run_guard(label, root)
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_npm_guard_rejects_standalone_npm_latest(self):
        self.append(MISE_CONFIG, '"npm:npm" = "latest"\n')
        result = self.run_guard(NPM_GUARD)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('"npm:npm" = "latest"', result.stdout)

    def test_node_guard_rejects_patch_selectors_in_each_file(self):
        for relative in GUARDED_FILES:
            for selector in ("node@24.15.0", "node/24.15.0"):
                with self.subTest(file=relative, selector=selector):
                    original = (self.root / relative).read_text()
                    self.append(relative, f"# {selector}\n")
                    result = self.run_guard(NODE_GUARD)
                    (self.root / relative).write_text(original)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(selector, result.stdout)

    def test_guards_fail_on_missing_files(self):
        cases = [(NPM_GUARD, MISE_CONFIG)]
        cases += [(NODE_GUARD, relative) for relative in GUARDED_FILES]
        for label, relative in cases:
            with self.subTest(label=label, file=relative):
                path = self.root / relative
                original = path.read_text()
                path.unlink()
                result = self.run_guard(label)
                path.write_text(original)
                self.assertNotEqual(result.returncode, 0)

    @unittest.skipIf(os.geteuid() == 0, "root can read mode-000 files")
    def test_guards_fail_on_unreadable_files(self):
        cases = [(NPM_GUARD, MISE_CONFIG)]
        cases += [(NODE_GUARD, relative) for relative in GUARDED_FILES]
        for label, relative in cases:
            with self.subTest(label=label, file=relative):
                path = self.root / relative
                path.chmod(0)
                try:
                    result = self.run_guard(label)
                finally:
                    path.chmod(0o600)
                self.assertNotEqual(result.returncode, 0)


class RuntimeGuardTests(unittest.TestCase):

    def test_runtime_declarations_satisfy_doctor_guards(self):
        config = ROOT / "mise/.config/mise/config.toml"
        tools = tomllib.loads(config.read_text())["tools"]
        # context-mode 2.x needs Node >=24.15; keep the major selector.
        self.assertEqual(tools["node"], "24")
        self.assertNotIn("npm:npm", tools)
        pin = re.compile(r"node(@|/)[0-9]+[.][0-9]+[.][0-9]+")
        for path in (
            config,
            ROOT / "pi/.pi/agent/settings.json",
            ROOT / "claude/.claude/settings.json",
        ):
            self.assertIsNone(pin.search(path.read_text()), path)
        settings = (ROOT / "pi/.pi/agent/settings.json").read_text()
        self.assertNotIn("npmCommand", settings)


@unittest.skipUnless(REAL_GIT, "git is required for nvim-update fixtures")
class NvimUpdateTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name).resolve()
        self.repo = base / "repo"
        self.nvim = self.repo / NVIM
        self.log = base / "calls.jsonl"
        self.bin = base / "bin"
        self.bin.mkdir()
        stub = self.bin / "git"
        stub.write_text(GIT_STUB)
        stub.chmod(0o700)
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}/usr/bin:/bin",
            "HOME": str(base),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
            "REAL_GIT": REAL_GIT,
            "NVIM_REPO": str(self.nvim),
            "CALL_LOG": str(self.log),
        }
        self.nvim.mkdir(parents=True)
        self.git(self.nvim, "init", "-q")
        self.git(self.nvim, "commit", "-q", "--allow-empty", "-m", "initial")
        self.git(self.repo, "init", "-q")
        (self.repo / "other.txt").write_bytes(b"base\n")
        self.git(self.repo, "add", "other.txt", NVIM)
        self.git(self.repo, "commit", "-q", "-m", "baseline")
        # Unrelated staged bytes must never be swept into the nvim commit.
        (self.repo / "other.txt").write_bytes(b"staged unrelated\n")
        self.git(self.repo, "add", "other.txt")
        self.head = self.rev("HEAD")

    def git(self, cwd, *args):
        return subprocess.run(
            [REAL_GIT, "-C", str(cwd), *args],
            env=self.env,
            check=True,
            capture_output=True,
        ).stdout

    def rev(self, ref):
        return self.git(self.repo, "rev-parse", ref).decode().strip()

    def run_task(self, action, fail_sub=None, fail_code=7):
        env = {**self.env, "SUBMODULE_ACTION": action}
        if fail_sub:
            env.update(FAIL_SUB=fail_sub, FAIL_CODE=str(fail_code))
        result = subprocess.run(
            ["/bin/sh", "-c", render("nvim-update", self.repo)],
            cwd=Path(self.temp.name),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        return result, calls

    def assert_unrelated_still_staged(self):
        self.assertEqual(
            self.git(self.repo, "diff", "--cached", "--name-only", "--", "other.txt"),
            b"other.txt\n",
        )
        self.assertEqual(self.git(self.repo, "show", ":other.txt"), b"staged unrelated\n")

    def test_noop_update_exits_zero_without_commit(self):
        result, calls = self.run_task("noop")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already up to date", result.stdout)
        self.assertNotIn("commit", calls)
        self.assertEqual(self.rev("HEAD"), self.head)
        self.assert_unrelated_still_staged()

    def test_changed_pointer_commits_only_nvim(self):
        result, calls = self.run_task("advance")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls.count("commit"), 1)
        self.assertEqual(self.rev("HEAD^"), self.head)
        self.assertEqual(
            self.git(self.repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"),
            f"{NVIM}\n".encode(),
        )
        self.assertEqual(
            self.git(self.repo, "rev-parse", f"HEAD:{NVIM}").decode().strip(),
            self.git(self.nvim, "rev-parse", "HEAD").decode().strip(),
        )
        self.assertEqual(self.git(self.repo, "show", "HEAD:other.txt"), b"base\n")
        self.assert_unrelated_still_staged()

    def test_failures_before_commit_propagate_and_never_commit(self):
        for sub in ("submodule", "add", "diff"):
            with self.subTest(sub=sub):
                self.log.unlink(missing_ok=True)
                result, calls = self.run_task("advance", fail_sub=sub)
                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertEqual(calls[-1], sub)
                self.assertNotIn("commit", calls)
                self.assertEqual(self.rev("HEAD"), self.head)
                self.assert_unrelated_still_staged()


if __name__ == "__main__":
    unittest.main()
