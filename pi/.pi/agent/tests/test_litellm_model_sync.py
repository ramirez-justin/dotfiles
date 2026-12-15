"""Exercise the add-only LiteLLM catalog sync against a loopback fixture gateway."""

import importlib.util
import io
import json
import os
import secrets
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / "pi/.pi/agent/bin/litellm-model-sync.py"
spec = importlib.util.spec_from_file_location("litellm_model_sync", SCRIPT)
assert spec and spec.loader
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)

# Random per run, so any leak in output is unambiguous.
FIXTURE_TOKEN = f"fixture-{secrets.token_hex(12)}"
CURATED = (
    '        { "id": "openai/curated", "name": "Curated", "reasoning": true, '
    '"contextWindow": 400000, "maxTokens": 128000, '
    '"cost": {"input": 1, "output": 2, "cacheRead": 0, "cacheWrite": 0} },\n'
    '        { "id": "google/last", "name": "Last" }\n'
)


def catalog_text(
    base_url, api_key=f"!printf '%s\\n' {FIXTURE_TOKEN}", curated=CURATED
):
    return (
        "{\n"
        '  "providers": {\n'
        '    "litellm": {\n'
        '      "name": "LiteLLM (fixture)",\n'
        f'      "baseUrl": "{base_url}/v1",\n'
        '      "api": "openai-completions",\n'
        f"      \"apiKey\": {json.dumps(api_key)},\n"
        '      "authHeader": true,\n'
        '      "models": [\n'
        f"{curated}"
        "      ]\n"
        "    }\n"
        "  }\n"
        "}\n"
    )


def chat(model_id, **fields):
    return {"id": model_id, "object": "model", "mode": "chat", **fields}


class Gateway:
    """Loopback HTTP server that records requests and replays one response."""

    def __init__(self):
        self.status = 200
        self.body = b""
        self.requests = []
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                gateway.requests.append((self.path, self.headers.get("Authorization")))
                self.send_response(gateway.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(gateway.body)

            def log_message(self, format, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reply(self, document, status=200):
        self.status = status
        self.body = (
            document if isinstance(document, bytes) else json.dumps(document).encode()
        )

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.gateway = Gateway()
        self.addCleanup(self.gateway.close)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.catalog = self.dir / "models.json"
        self.write_catalog()

    def write_catalog(self, **kwargs):
        self.original = catalog_text(self.gateway.url, **kwargs)
        self.catalog.write_text(self.original)

    def run_sync(self, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--catalog", str(self.catalog), *extra],
            env={"PATH": os.environ["PATH"], "HOME": str(self.dir)},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def assert_untouched(self, result):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("LiteLLM model sync failed", result.stderr)
        self.assertEqual(self.catalog.read_text(), self.original)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["models.json"])
        self.assertNotIn(FIXTURE_TOKEN, result.stdout + result.stderr)

    def models(self):
        document = json.loads(self.catalog.read_text())
        return document["providers"]["litellm"]["models"]

    def test_adds_missing_chat_models_after_curated_entries_byte_for_byte(self):
        self.gateway.reply(
            {
                "object": "list",
                "data": [
                    chat("openai/curated", max_input_tokens=1, max_output_tokens=1),
                    chat(
                        "zeta/new",
                        display_name="Zeta New",
                        max_input_tokens=200000,
                        max_output_tokens=64000.0,
                    ),
                    chat("alpha/new"),
                ],
            }
        )
        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Added 2 LiteLLM models", result.stdout)
        self.assertNotIn(FIXTURE_TOKEN, result.stdout + result.stderr)
        self.assertEqual(
            self.gateway.requests, [("/v1/models", f"Bearer {FIXTURE_TOKEN}")]
        )

        text = self.catalog.read_text()
        last = '        { "id": "google/last", "name": "Last" }'
        prefix = self.original.split(last)[0] + last
        self.assertTrue(text.startswith(prefix + ",\n"))
        self.assertTrue(text.endswith("\n      ]\n    }\n  }\n}\n"))
        self.assertIn(
            '        { "id": "zeta/new", "name": "Zeta New", '
            '"contextWindow": 200000, "maxTokens": 64000 }',
            text,
        )

        before = json.loads(self.original)["providers"]["litellm"]
        after = json.loads(text)["providers"]["litellm"]
        self.assertEqual(after["models"][:2], before["models"])
        self.assertEqual(
            after["models"][2:],
            [
                {"id": "alpha/new", "name": "alpha/new"},
                {
                    "id": "zeta/new",
                    "name": "Zeta New",
                    "contextWindow": 200000,
                    "maxTokens": 64000,
                },
            ],
        )
        self.assertEqual(
            {k: v for k, v in after.items() if k != "models"},
            {k: v for k, v in before.items() if k != "models"},
        )

    def test_empty_models_array_receives_new_models(self):
        self.write_catalog(curated="")
        self.gateway.reply({"data": [chat("alpha/new")]})
        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.models(), [{"id": "alpha/new", "name": "alpha/new"}])

    def test_second_run_is_a_no_op_without_rewriting(self):
        self.gateway.reply({"data": [chat("alpha/new")]})
        self.assertEqual(self.run_sync().returncode, 0)
        synced = self.catalog.read_bytes()
        inode = self.catalog.stat().st_ino

        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already up to date", result.stdout)
        self.assertEqual(self.catalog.read_bytes(), synced)
        self.assertEqual(self.catalog.stat().st_ino, inode)

    def test_only_chat_mode_entries_are_added(self):
        self.gateway.reply(
            {
                "data": [
                    chat("chat/model"),
                    {"id": "embed/model", "mode": "embedding"},
                    {"id": "image/model", "mode": "image_generation"},
                    {"id": "unknown/model"},
                    {"id": "null/model", "mode": None},
                ]
            }
        )
        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [m["id"] for m in self.models()],
            ["openai/curated", "google/last", "chat/model"],
        )
        self.assertIn("Skipped 4 non-chat", result.stdout)

    def test_invalid_token_limits_are_omitted_not_guessed(self):
        bad = (True, 0, -5, 1.5, "128000", None)
        self.gateway.reply(
            {
                "data": [
                    chat(f"bad/{index}", max_input_tokens=value, max_output_tokens=value)
                    for index, value in enumerate(bad)
                ]
            }
        )
        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        for model in self.models()[2:]:
            self.assertEqual(set(model), {"id", "name"}, model)

    def test_malformed_responses_fail_without_writing(self):
        cases = {
            "not json": b"<html>proxy error</html>",
            "not object": [],
            "no data": {"object": "list"},
            "data not list": {"data": {"id": "x"}},
            "entry not object": {"data": ["x"]},
            "missing id": {"data": [{"mode": "chat"}]},
            "empty id": {"data": [chat("")]},
            "padded id": {"data": [chat(" spaced ")]},
            "non-string id": {"data": [chat(7)]},
            "non-string mode": {"data": [{"id": "x", "mode": 1}]},
            "duplicate id": {"data": [chat("dup"), chat("dup")]},
            "non-string display name": {"data": [chat("x", display_name=3)]},
        }
        for label, document in cases.items():
            with self.subTest(label=label):
                self.gateway.reply(document)
                self.assert_untouched(self.run_sync())

    def test_http_and_auth_errors_fail_clearly_without_secret_output(self):
        for status, phrase in ((401, "authentication"), (403, "authentication"),
                               (500, "HTTP 500")):
            with self.subTest(status=status):
                self.gateway.reply({"error": f"bad key {FIXTURE_TOKEN}"}, status=status)
                result = self.run_sync()
                self.assert_untouched(result)
                self.assertIn(phrase, result.stderr)

    def test_unreachable_gateway_fails_clearly(self):
        self.gateway.close()
        result = self.run_sync()
        self.assert_untouched(result)
        self.assertIn("could not reach", result.stderr)

    def test_api_key_command_failures_and_unsupported_forms_fail(self):
        for label, api_key in (
            ("command exits nonzero", f"!printf {FIXTURE_TOKEN}; printf {FIXTURE_TOKEN} >&2; exit 3"),
            ("command prints nothing", "!true"),
            ("literal key", FIXTURE_TOKEN),
            ("environment reference", "$LITELLM_KEY"),
        ):
            with self.subTest(label=label):
                self.write_catalog(api_key=api_key)
                self.gateway.requests.clear()
                self.gateway.reply({"data": [chat("alpha/new")]})
                result = self.run_sync()
                self.assert_untouched(result)
                self.assertIn("apiKey", result.stderr)
                self.assertEqual(self.gateway.requests, [])

    def test_symlinked_catalog_keeps_link_target_and_permissions(self):
        target = self.dir / "real" / "models.json"
        target.parent.mkdir()
        target.write_text(self.original)
        target.chmod(0o600)
        self.catalog.unlink()
        self.catalog.symlink_to(target)
        self.gateway.reply({"data": [chat("alpha/new")]})

        result = self.run_sync()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.catalog.is_symlink())
        self.assertEqual(self.catalog.resolve(), target)
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertIn("alpha/new", target.read_text())
        self.assertEqual(sorted(p.name for p in target.parent.iterdir()), ["models.json"])

    def test_failed_replace_leaves_original_and_no_temp_file(self):
        self.gateway.reply({"data": [chat("alpha/new")]})
        stderr = io.StringIO()
        with (
            mock.patch.object(sync.os, "replace", side_effect=OSError("disk full")),
            redirect_stdout(io.StringIO()),
            redirect_stderr(stderr),
        ):
            status = sync.main(["--catalog", str(self.catalog)])
        self.assertEqual(status, 1)
        self.assertIn("disk full", stderr.getvalue())
        self.assertEqual(self.catalog.read_text(), self.original)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["models.json"])

    def test_default_catalog_is_pi_agent_models_json(self):
        self.assertEqual(
            sync.default_catalog(), Path.home() / ".pi/agent/models.json"
        )


class AuthTests(unittest.TestCase):
    """Offline credential fixtures; never read real auth or contact a gateway."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.catalog = self.dir / "models.json"
        document = json.loads(catalog_text("https://fixture.invalid"))
        del document["providers"]["litellm"]["apiKey"]
        self.original = json.dumps(document)
        self.catalog.write_text(self.original)
        self.auth = self.dir / "auth.json"
        self.credential = {
            "type": "api_key",
            "key": f"!printf '%s\\n' {FIXTURE_TOKEN}",
        }
        self.auth.write_text(json.dumps({"litellm": self.credential}))

    def run_offline(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sync, "fetch_models", return_value={"data": [chat("new/model")]}) as fetch,
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = sync.main(["--catalog", str(self.catalog)])
        self.assertNotIn(FIXTURE_TOKEN, stdout.getvalue() + stderr.getvalue())
        return status, stderr.getvalue(), fetch

    def test_falls_back_to_sibling_auth_command_without_persisting_result(self):
        auth_before = self.auth.read_bytes()
        status, error, fetch = self.run_offline()
        self.assertEqual(status, 0, error)
        fetch.assert_called_once_with("https://fixture.invalid/v1", FIXTURE_TOKEN)
        self.assertEqual(self.auth.read_bytes(), auth_before)
        self.assertNotIn(FIXTURE_TOKEN, self.catalog.read_text())
        self.assertNotIn("apiKey", json.loads(self.catalog.read_text())["providers"]["litellm"])

    def test_symlinked_catalog_uses_auth_next_to_link_not_target(self):
        target = self.dir / "repo" / "models.json"
        target.parent.mkdir()
        self.catalog.rename(target)
        self.catalog.symlink_to(target)
        status, error, fetch = self.run_offline()
        self.assertEqual(status, 0, error)
        fetch.assert_called_once_with("https://fixture.invalid/v1", FIXTURE_TOKEN)
        self.assertTrue(self.catalog.is_symlink())

    def test_invalid_or_missing_auth_fails_without_echoing_content(self):
        for content in (
            FIXTURE_TOKEN, "[]", "{}", '{"litellm": null}',
            json.dumps({"litellm": {"type": "oauth", "key": self.credential["key"]}}),
            json.dumps({"litellm": {"type": "api_key", "key": FIXTURE_TOKEN}}),
            json.dumps({"litellm": {"type": "api_key", "key": "!true"}}),
            json.dumps({"litellm": {"type": "api_key", "key": f"!printf {FIXTURE_TOKEN} >&2; exit 3"}}),
            None,
        ):
            with self.subTest(content_present=content is not None):
                if content is None:
                    self.auth.unlink()
                else:
                    self.auth.write_text(content)
                status, error, fetch = self.run_offline()
                self.assertEqual(status, 1)
                self.assertIn("LiteLLM model sync failed", error)
                fetch.assert_not_called()
                self.assertEqual(self.catalog.read_text(), self.original)

    def test_provider_command_takes_precedence_over_auth_file(self):
        self.catalog.write_text(catalog_text("https://fixture.invalid"))
        self.auth.write_text("invalid auth must not be read")
        status, error, fetch = self.run_offline()
        self.assertEqual(status, 0, error)
        fetch.assert_called_once_with("https://fixture.invalid/v1", FIXTURE_TOKEN)

    def test_explicit_unsupported_provider_key_does_not_fall_back(self):
        self.catalog.write_text(catalog_text("https://fixture.invalid", api_key=""))
        original = self.catalog.read_text()
        status, error, fetch = self.run_offline()
        self.assertEqual(status, 1)
        self.assertIn("apiKey", error)
        fetch.assert_not_called()
        self.assertEqual(self.catalog.read_text(), original)

    def test_repository_catalog_leaves_credentials_to_auth_storage(self):
        document = json.loads((ROOT / "pi/.pi/agent/models.json").read_text())
        self.assertNotIn("apiKey", list(document["providers"]["litellm"]))


if __name__ == "__main__":
    unittest.main()
