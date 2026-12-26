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


def normalized(text: str) -> str:
    return " ".join(text.split())


REMOVED_SUPERPOWERS_SKILLS = (
    "brainstorming",
    "systematic-debugging",
    "test-driven-development",
    "verification-before-completion",
    "finishing-a-development-branch",
    "receiving-code-review",
    "requesting-code-review",
    "using-git-worktrees",
)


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
        self.assertEqual(settings["defaultModel"], "openai/gpt-6.2-sol")
        self.assertEqual(settings["defaultThinkingLevel"], "high")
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

        # Local prompts and skills replace the Superpowers package in Pi.
        self.assertFalse(
            any("obra/superpowers" in source for source in sources), sources
        )
        self.assertEqual(
            settings["notices"],
            {
                "cacheMisses": True,
                "cacheWarming": True,
                "compactionCosts": True,
                "reasoningDrops": True,
            },
        )

    def test_workflows_do_not_depend_on_superpowers(self) -> None:
        paths = [
            *sorted((AGENT_ROOT / "prompts").glob("*.md")),
            AGENT_ROOT / "skills/writing-plans/SKILL.md",
            AGENT_ROOT / "skills/executing-plans/SKILL.md",
            AGENT_ROOT / "AGENTS.md",
        ]
        for path in paths:
            text = path.read_text()
            self.assertNotIn("Superpowers", text, path.name)
            for skill in REMOVED_SUPERPOWERS_SKILLS:
                self.assertNotIn(f"`{skill}`", text, f"{path.name}: {skill}")

        # Inline practices keep their evidence and approval gates.
        prompts = AGENT_ROOT / "prompts"
        self.assertIn("fails for the expected reason", (prompts / "tdd.md").read_text())
        self.assertIn("root cause", (prompts / "debug.md").read_text())
        self.assertIn("approval", (prompts / "brainstorm.md").read_text())
        finish = normalized((prompts / "finish.md").read_text())
        for phrase in ("run fresh", "verifier", "defer", "without approval"):
            self.assertIn(phrase, finish)
        self.assertNotIn("Linear", finish)
        review = (prompts / "code-review.md").read_text()
        self.assertIn("This prompt owns dispatch", review)
        self.assertNotIn("general-purpose", review)
        executing = (AGENT_ROOT / "skills/executing-plans/SKILL.md").read_text()
        for phrase in ("red/green", "root cause", "isolated git worktree", "fresh evidence"):
            self.assertIn(phrase, executing)
        self.assertIn(
            "red/green loop", (AGENT_ROOT / "skills/writing-plans/SKILL.md").read_text()
        )
        instructions = normalized((AGENT_ROOT / "AGENTS.md").read_text())
        self.assertIn(
            "Prefer the simplest tool that produces reliable evidence.", instructions
        )

    def test_writing_plans_owns_architecture_gate(self) -> None:
        skill = (AGENT_ROOT / "skills/writing-plans/SKILL.md").read_text()
        gather = skill.index("## Gather Context")
        gate = skill.index("### Architecture Planning Gate")
        self.assertLess(gather, gate)
        self.assertLess(gate, skill.index("## Write the Plan"))
        flat = normalized(skill)
        for phrase in (
            "one impact signal plus two structural signals, or at least three"
            " structural signals:",
            "Impact: production, data, security, compliance, significant cost,"
            " public contract, hard-to-reverse change, or difficult rollback.",
            "Structural: three or more systems/contracts; migration, backfill,"
            " compatibility, cutover, or rollback; conflicting requirements or"
            " multiple viable architectures; evidence spanning source, history,"
            " current docs, and ownership boundaries.",
            "Gather missing evidence once with `Explore` or `researcher`",
            "or ask multiple agents to recreate the same plan.",
            "gate below",
        ):
            self.assertIn(phrase, flat)
        self.assertNotIn("gate in `AGENTS.md`", flat)

        instructions = normalized((AGENT_ROOT / "AGENTS.md").read_text())
        self.assertIn(
            "Follow the architecture-planning gate in the local `writing-plans`"
            " skill; it owns escalation thresholds and evidence handoff.",
            instructions,
        )
        self.assertNotIn("Architecture Planning Gate", instructions)
        self.assertNotIn("impact signal", instructions)

        prompt = normalized((AGENT_ROOT / "prompts/write-plan.md").read_text())
        self.assertIn("escalation gate in the `writing-plans` skill", prompt)
        self.assertNotIn("AGENTS.md", prompt)

    def test_notices_and_core_go_task_formula(self) -> None:
        settings = json.loads((AGENT_ROOT / "settings.json").read_text())
        self.assertEqual(
            settings["notices"],
            {
                "cacheMisses": True,
                "cacheWarming": True,
                "compactionCosts": True,
                "reasoningDrops": True,
            },
        )
        brewfile = (REPO_ROOT / "Brewfile").read_text().splitlines()
        self.assertEqual(brewfile.count('brew "go-task"'), 1)
        self.assertNotIn('tap "go-task/tap"', brewfile)
        self.assertNotIn('brew "go-task/tap/go-task"', brewfile)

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
        read_only = {"read", "grep", "find", "bash"}
        writer = read_only | {"edit", "write"}
        expected = {
            "AdvancedPlan.md": ("tiers/tier-1", read_only, True),
            "oracle.md": ("tiers/tier-1", read_only, False),
            "Plan.md": ("tiers/tier-2", read_only, False),
            "implementer.md": ("tiers/tier-2", writer, False),
            "worker.md": ("tiers/tier-2", writer, False),
            "researcher.md": ("tiers/tier-3", read_only, False),
            "reviewer.md": ("tiers/tier-3", read_only, False),
            "simplifier.md": ("tiers/tier-3", {"read", "grep", "find"}, True),
            "verifier.md": ("tiers/tier-3", read_only, False),
            "Explore.md": ("tiers/tier-4", read_only, False),
        }

        agent_dir = AGENT_ROOT / "agents"
        self.assertEqual({path.name for path in agent_dir.glob("*.md")}, set(expected))
        for name, (model, tools, isolated) in expected.items():
            frontmatter = parse_frontmatter(agent_dir / name)
            self.assertEqual(frontmatter.get("model"), model, name)
            # Presets own effort; agents only select their alias.
            self.assertNotIn("thinking", frontmatter, name)
            self.assertNotIn("Tier", frontmatter.get("display_name", ""), name)
            self.assertNotIn("Tier", frontmatter.get("description", ""), name)
            self.assertEqual(set(frontmatter.get("tools", "").split(", ")), tools, name)
            self.assertEqual(frontmatter.get("isolated") == "true", isolated, name)

        oracle = parse_frontmatter(agent_dir / "oracle.md")
        self.assertEqual(oracle.get("display_name"), "Oracle")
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
        models = {model["id"]: model for model in provider["models"]}

        settings = json.loads((AGENT_ROOT / "settings.json").read_text())
        self.assertIn(settings["defaultModel"], models)
        default_model = models[settings["defaultModel"]]
        self.assertIs(default_model.get("reasoning"), True)
        self.assertEqual(
            default_model.get("thinkingLevelMap", {}).get(settings["defaultThinkingLevel"]),
            settings["defaultThinkingLevel"],
        )

        # Each preset fixes a LiteLLM catalog model and its effort.
        mapping = json.loads((AGENT_ROOT / "extensions/model-tiers.json").read_text())
        self.assertEqual(
            mapping,
            {
                "tier-1": {"model": "litellm/anthropic/claude-opus-5-6", "thinking": "xhigh"},
                "tier-2": {"model": "litellm/anthropic/claude-sonnet-5-6", "thinking": "xhigh"},
                "tier-3": {"model": "litellm/openai/gpt-6.2-sol", "thinking": "max"},
                "tier-4": {"model": "litellm/openai/gpt-6.2-sol", "thinking": "low"},
                "tier-5": {"model": "litellm/openai/gpt-6-luna", "thinking": "max"},
            },
        )
        for tier, preset in mapping.items():
            provider_id, _, model_id = preset["model"].partition("/")
            self.assertEqual(provider_id, "litellm", tier)
            self.assertIn(model_id, models, tier)
            # The catalog must permit the preset effort rather than clamp it.
            model = models[model_id]
            self.assertIs(model.get("reasoning"), True, tier)
            self.assertTrue(
                model.get("thinkingLevelMap", {}).get(preset["thinking"]), tier
            )

        # Every agent selects a defined preset; tier-5 stays selectable only.
        assigned = set()
        for path in sorted((AGENT_ROOT / "agents").glob("*.md")):
            alias, _, tier = parse_frontmatter(path)["model"].partition("/")
            self.assertEqual(alias, "tiers", path.name)
            self.assertIn(tier, mapping, path.name)
            assigned.add(tier)
        self.assertEqual(set(mapping) - assigned, {"tier-5"})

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
            "skill-creation",
            "ai-docs-maintenance",
            "self-assess",
        }
        for name in required:
            path = AGENT_ROOT / "skills" / name / "SKILL.md"
            frontmatter = parse_frontmatter(path)
            self.assertEqual(frontmatter.get("name"), name)
            self.assertTrue(frontmatter.get("description"))

    def test_vault_only_skills_require_explicit_invocation(self) -> None:
        for name in ("sofia-init", "sofia-link", "sofia-plan"):
            frontmatter = parse_frontmatter(AGENT_ROOT / "skills" / name / "SKILL.md")
            self.assertEqual(frontmatter.get("disable-model-invocation"), "true", name)

    def test_self_assess_is_explicit_independent_and_read_only(self) -> None:
        path = AGENT_ROOT / "skills/self-assess/SKILL.md"
        frontmatter = parse_frontmatter(path)
        self.assertEqual(frontmatter.get("disable-model-invocation"), "true")
        text = path.read_text()
        self.assertIn("metadata:\n  status: experimental\n---", text)
        self.assertNotIn("model:", text)
        flat = normalized(text)
        for phrase in (
            "exactly one fresh Agent call",
            "subagent_type: reviewer",
            "inherit_context: false",
            "isolated: true",
            "run_in_background: false",
            "nine-field [reviewer contract](../../agents/reviewer.md)",
            "No invented snapshot identities",
            "report the limitation and stop. Do not retry or self-grade.",
            "at most one highest-value supported recommendation",
            "Do not assign numeric scores.",
            "Obtain separate approval before implementing",
            "Remain read-only: no file edits, memory captures",
        ):
            self.assertIn(phrase, flat)
        self.assertTrue((path.parent / "../../agents/reviewer.md").is_file())

    def test_shared_skills_keep_personal_boundaries(self) -> None:
        skills = AGENT_ROOT / "skills"

        def read(name: str) -> str:
            return normalized((skills / name / "SKILL.md").read_text())

        docs = read("ai-docs-maintenance")
        for phrase in (
            "`.cursor/rules/**`",
            "`.github/copilot-instructions.md`",
            "SOFIA",
            "remove obsolete",
        ):
            self.assertIn(phrase, docs)

        executing = read("executing-plans")
        for phrase in ("tasks and dependencies", "Route Exactly One Writer"):
            self.assertIn(phrase, executing)
        self.assertNotIn("Babysitter", executing)
        instructions = normalized((AGENT_ROOT / "AGENTS.md").read_text())
        self.assertIn("project-scoped", instructions)

        pr_review = read("reviewing-prs-with-verification")
        self.assertIn(" ## Learn from review outcomes ", pr_review)
        self.assertIn("`sofia-capture`", pr_review)

        creation = read("skill-creation")
        self.assertIn("loadSkillsFromDir", creation)
        self.assertIn("mise run check", creation)
        self.assertNotIn("check-instruction-unicode", creation)

        self.assertIn("stay in the parent", read("notion"))

        for path in skills.glob("*/SKILL.md"):
            self.assertNotIn("memory-management", path.read_text(), path)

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
