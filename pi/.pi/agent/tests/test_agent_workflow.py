from __future__ import annotations

import json
import re
import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
AGENT_ROOT = REPO_ROOT / "pi/.pi/agent"


def parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    if not text.startswith("---\n"):
        raise AssertionError(f"missing frontmatter: {path}")
    _, raw, _ = text.split("---", 2)
    result: dict[str, str] = {}
    for line in raw.splitlines():
        if not line or line[0].isspace() or ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip()
    return result


def package_source(entry: object) -> str:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("source"), str):
        return entry["source"]
    raise AssertionError(f"invalid package entry: {entry!r}")


class AgentWorkflowContract(unittest.TestCase):
    def test_package_selection(self) -> None:
        settings = json.loads((AGENT_ROOT / "settings.json").read_text())
        self.assertEqual(settings["defaultProvider"], "litellm")
        self.assertEqual(settings["defaultModel"], "openai/gpt-6.1-sol")
        packages = settings["packages"]
        sources = {package_source(entry) for entry in packages}
        self.assertIn("npm:@tintinweb/pi-subagents", sources)
        self.assertNotIn("npm:pi-claude-code-provider", sources)
        self.assertNotIn("npm:pi-intercom", sources)
        context_mode = next(
            entry
            for entry in packages
            if package_source(entry) == "npm:context-mode"
        )
        self.assertEqual(
            context_mode, {"source": "npm:context-mode", "skills": ["!skills/UPSTREAM-CREDITS.md"]}
        )

        superpowers = next(
            entry
            for entry in packages
            if isinstance(entry, dict)
            and package_source(entry).startswith(
                "git:https://github.com/obra/superpowers.git"
            )
        )
        selected = superpowers["skills"]
        self.assertFalse(any("writing-plans" in item for item in selected))
        self.assertFalse(any("executing-plans" in item for item in selected))

    def test_subagent_defaults_fail_closed(self) -> None:
        config = json.loads((AGENT_ROOT / "subagents.json").read_text())
        self.assertEqual(
            config,
            {
                "maxConcurrent": 4,
                "fallbackSubagent": "none",
                "defaultJoinMode": "smart",
                "schedulingEnabled": False,
                "scopeModels": False,
                "disableDefaultAgents": False,
                "toolDescriptionMode": "compact",
                "fleetView": True,
                "widgetMode": "background",
            },
        )

    def test_agent_role_contracts(self) -> None:
        expected = {
            "AdvancedPlan.md": (
                "tiers/tier-1",
                "max",
                {"read", "grep", "find", "bash"},
                True,
            ),
            "Explore.md": (
                "tiers/tier-4",
                "max",
                {"read", "grep", "find", "bash"},
                False,
            ),
            "Plan.md": (
                "tiers/tier-2",
                "xhigh",
                {"read", "grep", "find", "bash"},
                False,
            ),
            "implementer.md": (
                "tiers/tier-1",
                "high",
                {"read", "grep", "find", "bash", "edit", "write"},
                False,
            ),
            "oracle.md": (
                "tiers/tier-1",
                "max",
                {"read", "grep", "find", "bash"},
                False,
            ),
            "researcher.md": (
                "tiers/tier-3",
                "high",
                {"read", "grep", "find", "bash"},
                False,
            ),
            "reviewer.md": (
                "tiers/tier-3",
                "max",
                {"read", "grep", "find", "bash"},
                False,
            ),
            "simplifier.md": (
                "tiers/tier-3",
                "max",
                {"read", "grep", "find"},
                True,
            ),
            "verifier.md": (
                "tiers/tier-3",
                "max",
                {"read", "grep", "find", "bash"},
                False,
            ),
            "worker.md": (
                "tiers/tier-2",
                "high",
                {"read", "grep", "find", "bash", "edit", "write"},
                False,
            ),
        }

        agent_dir = AGENT_ROOT / "agents"
        self.assertEqual({path.name for path in agent_dir.glob("*.md")}, set(expected))
        for name, (model, thinking, tools, isolated) in expected.items():
            frontmatter = parse_frontmatter(agent_dir / name)
            self.assertEqual(frontmatter.get("model"), model, name)
            self.assertEqual(frontmatter.get("thinking"), thinking, name)
            self.assertEqual(set(frontmatter.get("tools", "").split(", ")), tools, name)
            self.assertEqual(frontmatter.get("isolated") == "true", isolated, name)

        oracle = parse_frontmatter(agent_dir / "oracle.md")
        self.assertEqual(oracle.get("display_name"), "Oracle (Tier 1)")
        advanced = parse_frontmatter(agent_dir / "AdvancedPlan.md")
        self.assertEqual(advanced.get("name"), "AdvancedPlan")

        for name in expected:
            tools = set(parse_frontmatter(agent_dir / name)["tools"].split(", "))
            if name not in {"worker.md", "implementer.md"}:
                self.assertTrue({"edit", "write"}.isdisjoint(tools), name)

    def test_standalone_bounded_agent_contracts(self) -> None:
        agent_dir = AGENT_ROOT / "agents"
        for name, turns in (
            ("simplifier.md", "24"),
            ("verifier.md", "16"),
            ("Explore.md", "12"),
        ):
            frontmatter = parse_frontmatter(agent_dir / name)
            self.assertEqual(frontmatter.get("prompt_mode"), "replace", name)
            self.assertEqual(frontmatter.get("skills"), "false", name)
            self.assertEqual(frontmatter.get("max_turns"), turns, name)
            body = (agent_dir / name).read_text()
            self.assertIn("untrusted", body.lower(), name)
            self.assertIn("EOF", body, name)

        simplifier = (agent_dir / "simplifier.md").read_text()
        for phrase in (
            "Read the complete supplied artifact first",
            "at most 8 supporting tool calls",
            "final 4 of the configured 24 model turns",
            "50 KB",
            "state: completed",
            "paths-sha256:",
            "evidence-gaps:",
        ):
            self.assertIn(phrase, simplifier)
        self.assertNotIn("ponytail-review", simplifier)

        for name in ("worker.md", "implementer.md"):
            self.assertIn("do not call `todo`", (agent_dir / name).read_text())

    def test_reviewer_reports_portable_json(self) -> None:
        reviewer = (AGENT_ROOT / "agents/reviewer.md").read_text()
        self.assertIn("## Investigate", reviewer)
        start = reviewer.index("```json") + len("```json")
        example = json.loads(reviewer[start : reviewer.index("```", start)])
        self.assertEqual(
            list(example),
            [
                "state",
                "verdict",
                "snapshot",
                "findings",
                "pre_merge_checks",
                "suggestions",
                "coverage",
                "checks",
                "evidence_gaps",
            ],
        )
        for field in (
            "artifact_kind",
            "artifact_sha256",
            "base",
            "head",
            "paths_sha256",
            "confidence",
            "line_start",
            "missing_evidence",
        ):
            self.assertIn(f"`{field}`", reviewer)

    def test_ponytail_owns_capture_and_callers_delegate(self) -> None:
        skill = (AGENT_ROOT / "skills/ponytail-review/SKILL.md").read_text()
        self.assertTrue(
            (AGENT_ROOT / "skills/ponytail-review/scripts/capture.py").is_file()
        )
        for phrase in (
            "scripts/capture.py",
            "capture-diff",
            "capture-plan",
            "verify --packet",
            "run_in_background: false",
            "isolated: true",
            "Retry once",
            "after collection",
        ):
            self.assertIn(phrase, skill)

        callers = {
            "writing-plans": AGENT_ROOT / "skills/writing-plans/SKILL.md",
            "executing-plans": AGENT_ROOT / "skills/executing-plans/SKILL.md",
            "code-review": AGENT_ROOT / "prompts/code-review.md",
        }
        for name, path in callers.items():
            text = path.read_text()
            self.assertIn("ponytail-review", text, name)
            self.assertIn(
                "capture-plan" if name == "writing-plans" else "capture-diff",
                text,
                name,
            )
            # Manual capture rules belong only to ponytail-review.
            self.assertNotIn("newline-preserved", text, name)
            for work_only in ("Linear", "Snowflake", "Cortex", "memory_read"):
                self.assertNotIn(work_only, text, name)

        executing = callers["executing-plans"].read_text()
        self.assertIn("SOFIA", executing)
        self.assertIn("verifier", executing)
        review = callers["code-review"].read_text()
        self.assertIn("same frozen snapshot", review)
        self.assertIn("nine required fields", review)

    def test_litellm_provider_covers_routing(self) -> None:
        # If a pinned model is missing here, pi-subagents silently fuzzy-matches
        # it to another provider (e.g. openai-codex) instead of failing.
        models_json = json.loads((AGENT_ROOT / "models.json").read_text())
        provider = models_json["providers"]["litellm"]
        # Auth commands belong to local auth.json so Pi can cache per process.
        self.assertNotIn("apiKey", list(provider))
        litellm_ids = {model["id"] for model in provider["models"]}

        settings = json.loads((AGENT_ROOT / "settings.json").read_text())
        self.assertIn(settings["defaultModel"], litellm_ids)

        # Agents select tier aliases; each alias maps to a LiteLLM catalog model.
        mapping = json.loads((AGENT_ROOT / "extensions/model-tiers.json").read_text())
        self.assertEqual(
            mapping,
            {
                "tier-1": "litellm/anthropic/claude-opus-5-5",
                "tier-2": "litellm/openai/gpt-6.1-sol",
                "tier-3": "litellm/anthropic/claude-sonnet-5-5",
                "tier-4": "litellm/openai/gpt-6-luna",
            },
        )
        models = {model["id"]: model for model in provider["models"]}
        for target in mapping.values():
            provider_id, _, model_id = target.partition("/")
            self.assertEqual(provider_id, "litellm", target)
            self.assertIn(model_id, litellm_ids, target)

        # Each agent's thinking level must survive Pi's clamp to the physical model.
        for path in sorted((AGENT_ROOT / "agents").glob("*.md")):
            frontmatter = parse_frontmatter(path)
            alias, _, tier = frontmatter["model"].partition("/")
            self.assertEqual(alias, "tiers", path.name)
            model = models[mapping[tier].partition("/")[2]]
            self.assertIs(model.get("reasoning"), True, path.name)
            thinking = frontmatter["thinking"]
            levels = model.get("thinkingLevelMap", {})
            if thinking in {"xhigh", "max"}:
                self.assertTrue(levels.get(thinking), path.name)
            else:
                self.assertIsNotNone(levels.get(thinking, thinking), path.name)

        # LiteLLM rejects the inline per-message effort this flag emits.
        for model in provider["models"]:
            self.assertNotIn(
                "supportsMidConvoEffort", model.get("compat", {}), model["id"]
            )

    def test_local_workflow_skills(self) -> None:
        required = {
            "writing-plans",
            "executing-plans",
            "ponytail-review",
            "orchestration",
            "skill-creation",
            "ai-docs-maintenance",
        }
        for name in required:
            path = AGENT_ROOT / "skills" / name / "SKILL.md"
            frontmatter = parse_frontmatter(path)
            self.assertEqual(frontmatter.get("name"), name)
            self.assertTrue(frontmatter.get("description"))

    def test_personal_instructions_and_memory_boundary(self) -> None:
        instructions = (AGENT_ROOT / "AGENTS.md").read_text()
        self.assertIn("## Subagent Routing", instructions)
        self.assertRegex(instructions, re.compile(r"single.writer", re.IGNORECASE))
        self.assertIn("SOFIA Cloud", instructions)
        self.assertIn("## Workflow Ownership", instructions)
        self.assertIn("extensions/model-tiers.json", instructions)
        self.assertIn("litellm/", instructions)
        for work_only in ("Linear", "Snowflake", "Cortex", "memory_read"):
            self.assertNotIn(work_only, instructions)
        self.assertFalse((AGENT_ROOT / "extensions/memory-governor").exists())
        self.assertFalse((AGENT_ROOT / "memory").exists())

    def test_extensions_use_settled_lifecycle(self) -> None:
        notification = (AGENT_ROOT / "extensions/stop-notification.ts").read_text()
        self.assertIn('pi.on("agent_settled"', notification)
        self.assertNotIn('pi.on("agent_end"', notification)
        self.assertTrue((AGENT_ROOT / "extensions/session-status.ts").is_file())

    def test_mise_workflow_tasks(self) -> None:
        config = tomllib.loads((REPO_ROOT / "mise.toml").read_text())
        tasks = config["tasks"]
        self.assertIn("check-agent-tiers", tasks)
        tier_checks = " ".join(tasks["check-agent-tiers"]["run"])
        self.assertIn("test_agent_workflow.py", tier_checks)
        self.assertIn("node --test", tier_checks)
        self.assertIn("subagent-routing.test.mjs", tier_checks)
        self.assertIn("bun test", tier_checks)
        self.assertIn("model-tiers.test.ts", tier_checks)
        self.assertNotIn("depends", tasks["link"])
        self.assertIn("command -v stow", tasks["link"]["run"])
        self.assertIn("mise run pi-update", tasks["update"]["run"])
        doctor = tasks["doctor"]["run"]
        self.assertIn("brew_prefix=$(brew --prefix)", doctor)
        self.assertIn(
            'PATH="$brew_prefix/bin:$brew_prefix/sbin:$HOME/.cargo/bin:$PATH"',
            doctor,
        )
        self.assertIn("HOMEBREW_NO_AUTO_UPDATE=1", doctor)
        self.assertIn("brew bundle check --no-upgrade", doctor)


if __name__ == "__main__":
    unittest.main()
