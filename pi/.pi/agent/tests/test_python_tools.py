"""Contracts for Python runtime and isolated command-line tools."""

import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


class PythonToolTests(unittest.TestCase):
    def test_python_selectors_match(self):
        for path in ("mise.toml", "mise/.config/mise/config.toml"):
            config = tomllib.loads((ROOT / path).read_text())
            self.assertEqual(config["tools"]["python"], "3.13", path)

    def test_cli_tools_have_isolated_environments(self):
        config = tomllib.loads(
            (ROOT / "mise/.config/mise/config.toml").read_text()
        )
        tools = config["tools"]
        for name in (
            "pyright", "ruff", "mypy", "isort", "black", "codespell",
            "ipython", "pip-tools", "pytest", "sqlfluff",
        ):
            self.assertIn(f"pypi:{name}", tools)
        self.assertEqual(tools["pypi:sqlfluff"], "4")
        self.assertEqual(tools["pypi:pytest"]["with"], ["pytest-cov"])
        self.assertNotIn("default_packages_file", config["settings"]["python"])
        for name in ("requests", "click", "wheel", "setuptools", "pynvim"):
            self.assertNotIn(f"pypi:{name}", tools)


if __name__ == "__main__":
    unittest.main()
