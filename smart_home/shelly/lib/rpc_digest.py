import hashlib
import json
import secrets
from typing import Any

USER = "admin"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class RpcDigest:
    """The login inside a websocket frame of a gen 2+ Shelly (its docs: General → Authentication). The device
    answers a frame without one with error 401, whose message is JSON with the nonce and realm; the frame is
    sent again with an `auth` object. Over the websocket the digest takes "dummy_method:dummy_uri" for HA2."""

    @staticmethod
    def challenge(error: dict[str, Any]) -> dict[str, Any]:
        """The nonce and realm out of a 401 error frame's message."""
        message = error.get("message")
        try:
            found = json.loads(message) if isinstance(message, str) else message
        except ValueError:
            found = None
        if not isinstance(found, dict) or "nonce" not in found or "realm" not in found:
            raise ValueError("The Shelly asked for a password in a way the toolbox doesn't know")
        return found

    @staticmethod
    def auth(password: str, challenge: dict[str, Any], cnonce: int | None = None, nc: int = 1) -> dict[str, Any]:
        realm, nonce = str(challenge["realm"]), challenge["nonce"]
        cnonce = secrets.randbelow(2**31) if cnonce is None else cnonce
        ha1 = _sha256(f"{USER}:{realm}:{password}")
        ha2 = _sha256("dummy_method:dummy_uri")
        return {"realm": realm, "username": USER, "nonce": nonce, "cnonce": cnonce, "nc": nc,
                "response": _sha256(f"{ha1}:{nonce}:{nc}:{cnonce}:auth:{ha2}"), "algorithm": "SHA-256"}
