import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .cloud_account import CloudAccount
from .shelly_keys import MAIN


class CloudAccountBook:
    """The Shelly Cloud accounts he added, in the plugin's own settings (config/plugins/shelly.json, next to
    the Shellys)."""

    def __init__(self, load: Callable[[], dict[str, Any]], save: Callable[[dict[str, Any]], None]) -> None:
        self._load = load
        self._save = save

    def accounts(self) -> list[CloudAccount]:
        saved = self._load().get("cloud_accounts") or []
        return [CloudAccount.from_dict(entry) for entry in saved if isinstance(entry, dict) and entry.get("id")]

    def get(self, account_id: str) -> CloudAccount | None:
        return next((account for account in self.accounts() if account.id == account_id), None)

    def add(self, name: str, server: str) -> CloudAccount:
        name, server = name.strip(), self.clean_server(server)
        if not server:
            raise ValueError("Type its server (Shelly app: User settings → Authorization cloud key), e.g. "
                             "shelly-103-eu.shelly.cloud")
        accounts = self.accounts()
        taken = {account.id for account in accounts}
        account_id = MAIN if not accounts else self._free_id(name or server, taken)
        account = CloudAccount(account_id, name or f"Shelly Cloud {len(accounts) + 1}", server)
        self._write([*accounts, account])
        return account

    def change(self, account_id: str, name: str | None = None, server: str | None = None) -> CloudAccount:
        found = self.get(account_id)
        if found is None:
            raise ValueError(f"No Shelly Cloud account {account_id!r}")
        new_name = (name.strip() or found.name) if name is not None else found.name
        new_server = (self.clean_server(server) or found.server) if server is not None else found.server
        changed = replace(found, name=new_name, server=new_server)
        self._write([changed if account.id == account_id else account for account in self.accounts()])
        return changed

    def remove(self, account_id: str) -> None:
        self._write([account for account in self.accounts() if account.id != account_id])

    def take_old(self, server: str, has_key: bool) -> None:
        """0.2's one account (Shelly Cloud server field + the key) becomes the first on the list (once)."""
        if "cloud_accounts" in self._load():
            return  # taken already (or he made his own list): once only
        found = [CloudAccount(MAIN, "Shelly Cloud", self.clean_server(server))] \
            if self.clean_server(server) or has_key else []
        self._write(found)

    @staticmethod
    def clean_server(server: str | None) -> str:
        return str(server or "").strip().removeprefix("https://").removeprefix("http://").rstrip("/")

    @staticmethod
    def _free_id(text: str, taken: set[str]) -> str:
        base = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:20] or "account"
        found, n = base, 2
        while found in taken or found == MAIN:
            found, n = f"{base}_{n}", n + 1
        return found

    def _write(self, accounts: list[CloudAccount]) -> None:
        self._save({**self._load(), "cloud_accounts": [account.to_dict() for account in accounts]})
