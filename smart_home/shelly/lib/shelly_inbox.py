import hmac
import logging
import secrets
from collections import Counter
from collections.abc import Callable

from streamer_toolbox.core.connections.inbox_address import inbox_http_address
from streamer_toolbox.core.connections.secret_file import SecretFile
from streamer_toolbox.core.interfaces.message_inbox import MessageInbox

from .gen1_actions import ACTIONS

log = logging.getLogger(__name__)
SEPARATOR = "."  # a message type is <Shelly's key>.<action>, e.g. a4cf12f45b01.btn_on


class ShellyInbox(MessageInbox):
    """The web addresses a gen 1 Shelly calls on its actions (his 12-26: "I can set an url ... we listen to a
    special plugin and device name endpoint"):

        http://<toolbox>:<port>/connections/shelly/in/<Shelly's key>.<action>?key=<key>

    The Shelly's key is its MAC (it stays when the router gives it a new address; a name can change). Each call
    goes to heard(shelly key, action). The key in the address is made here at the first look and kept in the
    plugin's secret file; a new key stops the old addresses."""

    def __init__(self, key: SecretFile, heard: Callable[[str, str], None],
                 enabled: Callable[[], bool] = lambda: True) -> None:
        self._key = key
        self._heard = heard
        self.enabled = enabled
        self._known: set[str] = set()
        self._open: Counter[str] = Counter()

    def key(self) -> str:
        key = self._key.read_or_empty()
        if not key:
            key = self.new_key()
        return key

    def new_key(self) -> str:
        key = secrets.token_urlsafe(18)
        self._key.write(key)
        return key

    def address(self, base: str, shelly: str, action: str) -> str:
        """The address to paste into the Shelly for this action; base = ctx.network_address()."""
        return inbox_http_address(base, "shelly", f"{shelly}{SEPARATOR}{action}", self.key())

    def refusal(self, key: str) -> str:
        if not self.enabled():
            return "Shelly is switched off under Connections → Shelly"
        kept = self._key.read_or_empty()
        if not kept or not hmac.compare_digest(kept.encode(), str(key).encode()):
            return "wrong key: copy the address again from the Shelly's edit window"
        return ""

    def opened(self, kind: str) -> None:
        self._open[kind] += 1
        self._known.add(kind)

    def received(self, kind: str, text: str) -> None:
        shelly, _, action = kind.rpartition(SEPARATOR)
        if not shelly or action not in ACTIONS:
            log.info("Shelly action address with an unknown action: %s", kind)
            return
        self._heard(shelly, action)

    def closed(self, kind: str) -> None:
        self._open[kind] -= 1
        if self._open[kind] <= 0:
            del self._open[kind]

    def known_types(self) -> list[str]:
        return sorted(self._known)

    def live_types(self) -> list[str]:
        return sorted(k for k, n in self._open.items() if n > 0)

    def add_type(self, kind: str) -> None:
        self._known.add(kind)

    def forget(self, kind: str) -> None:
        self._known.discard(kind)
