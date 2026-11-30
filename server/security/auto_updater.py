"""Settings auto-update engine: HMAC-SHA256 signed manifests.

APP_VERSION is the current release. Manifests are signed with a key from
the KITHWELL_UPDATE_KEY environment variable; without it, a clearly
labelled development-only fallback key is used so local testing works.
Production deployments must set KITHWELL_UPDATE_KEY.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os

APP_VERSION = "0.1.0"

# Development-only fallback. Labelled as such; never use in production.
_DEV_FALLBACK_KEY = "dev-only-fallback-key-do-not-use-in-production"


def get_update_key() -> bytes:
    key = os.environ.get("KITHWELL_UPDATE_KEY", "")
    if key:
        return key.encode("utf-8")
    return _DEV_FALLBACK_KEY.encode("utf-8")


def _canonical(manifest: dict) -> bytes:
    payload = {k: v for k, v in manifest.items() if k != "signature"}
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_manifest(manifest: dict) -> dict:
    signed = dict(manifest)
    signed["version"] = signed.get("version", APP_VERSION)
    digest = hmac.new(get_update_key(), _canonical(signed), hashlib.sha256).hexdigest()
    signed["signature"] = digest
    return signed


def verify_manifest(manifest: dict) -> bool:
    signature = manifest.get("signature", "")
    if not isinstance(signature, str) or not signature:
        return False
    expected = hmac.new(get_update_key(), _canonical(manifest), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def current_manifest(channel: str = "stable") -> dict:
    return sign_manifest({
        "app": "kithwell",
        "version": APP_VERSION,
        "channel": channel,
        "sha256": hashlib.sha256(APP_VERSION.encode("utf-8")).hexdigest(),
    })
