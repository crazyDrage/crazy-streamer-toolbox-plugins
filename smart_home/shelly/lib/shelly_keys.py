import re
from collections.abc import Callable

from streamer_toolbox.core.connections.secret_file import SecretFile

MAIN = "main"  # the first Shelly Cloud account: its key keeps the file name of 0.2 (cloud_key)


class ShellyKeys:
    """The passwords and keys of the Shelly connection, each in its own file (the plugin's keys, typed on the
    connection's tab): the password most Shellys share, a Shelly's own password where it has another one, and
    one key per Shelly Cloud account (his 12-26: "logins per Shelly, several cloud accounts")."""

    def __init__(self, secret: Callable[[str, str, str], SecretFile]) -> None:
        self._secret = secret  # ctx.secret(name, label, hint)
        self.shared = secret("password", "Shelly password", "Only if your Shellys have a login")

    def device(self, key: str) -> SecretFile:
        """A Shelly's own password (by its key); empty: it uses the shared one."""
        return self._secret(f"password_{self._name(key)}", "Its own password", "Empty: the shared password")

    def cloud(self, account: str) -> SecretFile:
        name = "cloud_key" if account == MAIN else f"cloud_key_{self._name(account)}"
        return self._secret(name, "Shelly Cloud key", "Shelly app: User settings → Authorization cloud key")

    def password_of(self, key: str) -> SecretFile:
        """What a Shelly logs in with: its own password if it has one, else the shared one."""
        own = self.device(key)
        return own if own.read_or_empty() else self.shared

    @staticmethod
    def _name(text: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "x"
