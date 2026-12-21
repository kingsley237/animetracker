"""Sign resources/events.json for the weekly event updates.

Run after editing the events catalog, then commit events.json AND events.json.sig:

    .venv\\Scripts\\python.exe tools\\sign_events.py

The private key lives only in secrets.local.json (git-ignored, never committed).
Raikō ignores a downloaded catalog whose signature doesn't check out.
"""
import base64
import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parent.parent
key = json.loads((ROOT / "secrets.local.json").read_text(encoding="utf-8")).get("events_signing_key")
if not key:
    raise SystemExit("No events_signing_key in secrets.local.json")
data = (ROOT / "resources" / "events.json").read_bytes()
sig = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key)).sign(data)
(ROOT / "resources" / "events.json.sig").write_text(base64.b64encode(sig).decode() + "\n", encoding="ascii")
print("signed resources/events.json -> resources/events.json.sig")
