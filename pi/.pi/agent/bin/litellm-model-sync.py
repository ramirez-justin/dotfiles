#!/usr/bin/env python3
"""Add LiteLLM gateway chat models missing from Pi's models.json.

Add-only: existing entries, provider settings, defaults, and tiers are never
changed or removed. New entries carry only gateway-reported metadata: id,
display name, and valid max_input_tokens/max_output_tokens limits. The whole
gateway response is validated before anything is written, and the catalog is
replaced atomically at its real (symlink-resolved) path.
"""

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

PROVIDER = "litellm"
TIMEOUT = 30
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
LIMITS = (("max_input_tokens", "contextWindow"), ("max_output_tokens", "maxTokens"))


class SyncError(Exception):
    pass


def default_catalog():
    return Path.home() / ".pi/agent/models.json"


def load_provider(text):
    try:
        document = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise SyncError("catalog is not valid JSON") from error
    provider = document.get("providers", {}).get(PROVIDER) if isinstance(
        document, dict
    ) and isinstance(document.get("providers"), dict) else None
    if not isinstance(provider, dict):
        raise SyncError(f"catalog has no providers.{PROVIDER} object")
    base_url = provider.get("baseUrl")
    if not isinstance(base_url, str) or not base_url.startswith(("http://", "https://")):
        raise SyncError(f"providers.{PROVIDER}.baseUrl is not an http(s) URL")
    models = provider.get("models")
    if not isinstance(models, list) or not all(
        isinstance(model, dict) and isinstance(model.get("id"), str)
        for model in models
    ):
        raise SyncError(f"providers.{PROVIDER}.models is not a list of models with ids")
    return document, provider


def resolve_api_key(provider, auth_path):
    """Run a provider `!command`, or fall back to Pi's sibling auth.json.
    Credential contents and command output are never echoed."""
    api_key = provider.get("apiKey")
    if "apiKey" not in provider:
        try:
            auth = json.loads(Path(auth_path).read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            raise SyncError("could not read valid auth.json credentials") from None
        credential = auth.get(PROVIDER) if isinstance(auth, dict) else None
        if not isinstance(credential, dict) or credential.get("type") != "api_key":
            raise SyncError("auth.json has no LiteLLM api_key credential")
        api_key = credential.get("key")
    if not isinstance(api_key, str) or not api_key.startswith("!"):
        raise SyncError("unsupported apiKey form; only a !command apiKey is supported")
    try:
        result = subprocess.run(
            ["/bin/sh", "-c", api_key[1:]],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SyncError(f"apiKey command could not run ({type(error).__name__})") from None
    key = result.stdout.strip()
    if result.returncode != 0 or not key:
        raise SyncError(
            f"apiKey command failed (exit {result.returncode}); output suppressed"
        )
    return key


def fetch_models(base_url, key):
    url = base_url.rstrip("/") + "/models"
    if not url.startswith(("http://", "https://")):
        raise SyncError("gateway URL must use http or https")
    # Scheme is restricted to http(s) above.
    request = urllib.request.Request(url, headers={"Accept": "application/json"})  # noqa: S310
    # Unredirected: a redirect never forwards the credential.
    request.add_unredirected_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise SyncError(
                f"gateway rejected authentication (HTTP {error.code})"
            ) from None
        raise SyncError(f"gateway returned HTTP {error.code} for {url}") from None
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise SyncError(f"could not reach {url}: {reason}") from None
    if len(body) > MAX_RESPONSE_BYTES:
        raise SyncError("gateway response exceeds size limit")
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise SyncError("gateway response is not valid JSON") from None


def token_limit(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and value > 0 else None


def chat_entries(payload):
    """Validate the whole payload, then return chat entries and skip count."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        raise SyncError("gateway response has no data list")
    seen = set()
    chats = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise SyncError(f"gateway model {index} is not an object")
        model_id = item.get("id")
        if not isinstance(model_id, str) or not model_id or model_id != model_id.strip():
            raise SyncError(f"gateway model {index} has an invalid id")
        if model_id in seen:
            raise SyncError(f"gateway reported duplicate model id {model_id}")
        seen.add(model_id)
        mode = item.get("mode")
        if mode is not None and not isinstance(mode, str):
            raise SyncError(f"gateway model {model_id} has a non-string mode")
        name = item.get("display_name")
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise SyncError(f"gateway model {model_id} has an invalid display_name")
        if mode != "chat":
            continue
        entry: dict[str, object] = {"id": model_id, "name": name or model_id}
        for source, target in LIMITS:
            limit = token_limit(item.get(source))
            if limit is not None:
                entry[target] = limit
        chats.append(entry)
    return chats, len(data) - len(chats)


def render(document, provider, models):
    """Indent like the curated file: one model object per line."""
    marker = f"@@model-{secrets.token_hex(8)}-"
    provider["models"] = [f"{marker}{index}" for index in range(len(models))]
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    for index, model in enumerate(models):
        line = "{ " + json.dumps(model, ensure_ascii=False)[1:-1] + " }"
        text = text.replace(json.dumps(f"{marker}{index}"), line, 1)
    provider["models"] = models
    try:
        round_trip = json.loads(text)
    except ValueError:
        round_trip = None
    if round_trip != document:
        raise SyncError("rendered catalog does not round-trip")
    return text


def atomic_write(path, text):
    target = os.path.realpath(path)
    try:
        mode = os.stat(target).st_mode & 0o7777
    except OSError as error:
        raise SyncError(f"cannot stat catalog target: {error}") from None
    descriptor, temp = tempfile.mkstemp(
        dir=os.path.dirname(target), prefix=".models.json.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(temp, target)
    except BaseException:
        os.unlink(temp)
        raise


def sync(catalog):
    original = Path(catalog).read_text(encoding="utf-8")
    document, provider = load_provider(original)
    existing = {model["id"] for model in provider["models"]}
    key = resolve_api_key(provider, Path(catalog).with_name("auth.json"))
    chats, skipped = chat_entries(fetch_models(provider["baseUrl"], key))
    added = sorted(
        (entry for entry in chats if entry["id"] not in existing),
        key=lambda entry: entry["id"],
    )
    if skipped:
        print(f"Skipped {skipped} non-chat LiteLLM models.")
    if not added:
        print("LiteLLM model catalog already up to date.")
        return
    atomic_write(catalog, render(document, provider, provider["models"] + added))
    names = ", ".join(entry["id"] for entry in added)
    print(f"Added {len(added)} LiteLLM models to {catalog}: {names}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=default_catalog())
    args = parser.parse_args(argv)
    try:
        sync(args.catalog)
    except (SyncError, OSError) as error:
        print(f"ERROR: LiteLLM model sync failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
