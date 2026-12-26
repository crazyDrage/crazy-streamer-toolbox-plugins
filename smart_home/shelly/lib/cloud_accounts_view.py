from typing import TYPE_CHECKING, Any

from nicegui import ui

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

if TYPE_CHECKING:
    from .shelly_connection import ShellyConnection
    from .shelly_devices_view import ShellyDevicesView


class CloudAccountsView:
    """Shelly Cloud on the connection's tab: as many accounts as he has (his 12-26), each with its name, server
    and key, and "Get its Shellys", whose list shows under Your Shellys to add from."""

    def __init__(self, connection: "ShellyConnection", devices: "ShellyDevicesView") -> None:
        self._connection = connection
        self._devices = devices

    def build(self) -> None:
        with ui.expansion("Shelly Cloud (for Shellys outside your network)", icon="cloud",
                          value=bool(self._connection.accounts.accounts())).classes("w-full"):
            ui.label("For each account: Shelly app → User settings → Authorization cloud key shows its server and "
                     "key. The cloud takes one call a second, so Shellys at home are better added from your "
                     "network.").classes("text-xs opacity-60")
            self._list()
            with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
                name = ui.input("Name", placeholder="Home").props("dense outlined").classes("w-40")
                server = ui.input("Server", placeholder="shelly-103-eu.shelly.cloud").props("dense outlined") \
                    .classes("flex-1").style("min-width: 14rem")
                ui.button("Add account", icon="add", on_click=lambda: self._add(name, server)) \
                    .props("no-caps unelevated dense")

    @ui.refreshable_method
    def _list(self) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput
        accounts = self._connection.accounts.accounts()
        if not accounts:
            ui.label("No account yet.").classes("text-xs opacity-60")
        for account in accounts:
            with ui.card().classes("w-full gap-1").props("flat bordered"):
                with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
                    ui.icon("cloud").classes("opacity-60")
                    name = ui.input("Name", value=account.name).props("dense outlined").classes("w-40")
                    name.on("blur", lambda _, a=account.id, n=name: self._change(a, name=n.value))
                    server = ui.input("Server", value=account.server).props("dense outlined").classes("flex-1") \
                        .style("min-width: 14rem")
                    server.on("blur", lambda _, a=account.id, s=server: self._change(a, server=s.value))
                    ui.button(icon="delete", on_click=lambda e, a=account.id: self._busy(e.sender, self._remove(a))) \
                        .props("flat dense round color=negative").tooltip("Take this account off the list")
                SecretInput(self._connection.api.keys.cloud(account.id), "Authorization cloud key",
                            saved="Saved. Get its Shellys, or press Connect.")
                ui.button("Get its Shellys", icon="cloud_download",
                          on_click=lambda e, a=account.id: self._busy(e.sender, self._devices.from_cloud(a))) \
                    .props("no-caps outline dense")

    def _add(self, name: Any, server: Any) -> None:
        try:
            account = self._connection.add_account(str(name.value or ""), str(server.value or ""))
        except ValueError as e:
            ui.notify(str(e), type="negative")
            return
        name.value = server.value = ""
        ui.notify(f"Added {account.name}: paste its key below it", type="positive")
        self._list.refresh()

    def _change(self, account_id: str, name: str | None = None, server: str | None = None) -> None:
        try:
            self._connection.change_account(account_id, name, server)
        except ValueError as e:
            ui.notify(str(e), type="negative")
        self._devices.refresh()

    async def _remove(self, account_id: str) -> None:
        await self._connection.remove_account(account_id)
        self._list.refresh()
        self._devices.refresh()

    @staticmethod
    async def _busy(button: Any, work: Any) -> None:
        button.props("loading")
        try:
            await work
        except (ValueError, NotConnectedError) as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")
