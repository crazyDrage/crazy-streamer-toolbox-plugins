from typing import TYPE_CHECKING, Any

from nicegui import ui

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .home_assistant_server import HomeAssistantServer

if TYPE_CHECKING:
    from .home_assistant_connection import HomeAssistantConnection


class HomeAssistantView:
    """On the connection's tab: the Home Assistants (as many as he has, his 12-26), each with its name, address,
    token and whether it answers; added by address or by searching the network. Log in opens that Home
    Assistant's own login page so the toolbox makes its own token for it."""

    def __init__(self, connection: "HomeAssistantConnection") -> None:
        self._connection = connection
        self._found: list[str] | None = None

    def build(self) -> None:
        ui.label("Your Home Assistants").classes("text-subtitle2 mt-2")
        self._list()
        with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
            name = ui.input("Name", placeholder="Home").props("dense outlined").classes("w-40")
            url = ui.input("Address", placeholder="http://homeassistant.local:8123").props("dense outlined") \
                .classes("flex-1").style("min-width: 14rem")
            ui.button("Add", icon="add", on_click=lambda: self._add(name, url)).props("no-caps unelevated dense")
        ui.button("Search my network", icon="search", on_click=lambda e: self._busy(e.sender, self._search())) \
            .props("no-caps outline dense")
        self._results()

    @ui.refreshable_method
    def _list(self) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput
        servers = self._connection.book.servers()
        if not servers:
            ui.label("None yet: search your network, or add one by its address (where you open Home Assistant).") \
                .classes("text-xs opacity-60")
        for server in servers:
            with ui.card().classes("w-full gap-1").props("flat bordered"):
                with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
                    ui.icon("home").classes("opacity-60")
                    name = ui.input("Name", value=server.name).props("dense outlined").classes("w-40")
                    name.on("blur", lambda _, s=server.id, n=name: self._change(s, name=n.value))
                    url = ui.input("Address", value=server.url).props("dense outlined").classes("flex-1") \
                        .style("min-width: 14rem")
                    url.on("blur", lambda _, s=server.id, u=url: self._change(s, url=u.value))
                    ui.button(icon="delete", on_click=lambda e, s=server.id: self._busy(e.sender, self._remove(s))) \
                        .props("flat dense round color=negative").tooltip("Take it off the list (and its token)")
                reach = self._connection.reach(server.id) or "not asked yet: press Connect"
                live = self._connection.live(server.id)
                ui.label(reach + (f" · live line: {live}" if live else "")).classes("text-xs opacity-70")
                if self._connection.login is not None:
                    ui.button("Log in with this Home Assistant", icon="login",
                              on_click=lambda e, s=server: self._busy(e.sender, self._log_in(s))) \
                        .props("no-caps unelevated dense")
                SecretInput(self._connection.servers.token(server.id), "Or paste an access token")
        ui.label("Log in opens that Home Assistant's own login page; afterwards the toolbox has its own token (you see "
                 "it under your profile → Security and can take it away there). By hand: your profile → Security → "
                 "Long-lived access tokens → Create token.").classes("text-xs opacity-60")

    @ui.refreshable_method
    def _results(self) -> None:
        if self._found is None:
            return
        known = {server.url for server in self._connection.book.servers()}
        new = [url for url in self._found if url not in known]
        if not self._found:
            ui.label("No Home Assistant found in your network (is it on port 8123?). Add it by its address.") \
                .classes("text-xs opacity-70")
        elif not new:
            ui.label("Found only the ones on your list.").classes("text-xs opacity-70")
        for url in new:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                ui.label(url).classes("text-sm flex-1")
                ui.button("Add", icon="add", on_click=lambda _, u=url: self._add_found(u)).props("no-caps dense flat")

    def _add(self, name: Any, url: Any) -> None:
        try:
            server = self._connection.add(str(name.value or ""), str(url.value or ""))
        except ValueError as e:
            ui.notify(str(e), type="negative")
            return
        name.value = url.value = ""
        ui.notify(f"Added {server.name}: log in (or paste a token), then press Connect", type="positive")
        self._refresh()

    def _add_found(self, url: str) -> None:
        try:
            server = self._connection.add("", url)
        except ValueError as e:
            ui.notify(str(e), type="negative")
            return
        ui.notify(f"Added {server.name}: log in (or paste a token), then press Connect", type="positive")
        self._refresh()

    def _change(self, server_id: str, name: str | None = None, url: str | None = None) -> None:
        try:
            self._connection.change(server_id, name, url)
        except ValueError as e:
            ui.notify(str(e), type="negative")

    async def _remove(self, server_id: str) -> None:
        await self._connection.remove(server_id)
        self._refresh()

    async def _search(self) -> None:
        ui.notify("Searching your network (a few seconds) ...")
        self._found = await self._connection.finder.search()
        self._results.refresh()

    async def _log_in(self, server: HomeAssistantServer) -> None:
        origin = await ui.run_javascript("window.location.origin")
        address = self._connection.login.begin(server.id, server.url, str(origin))
        ui.navigate.to(address, new_tab=True)
        ui.notify(f"Log in on the page of {server.name} that opened; then it connects by itself.", multi_line=True)

    def _refresh(self) -> None:
        self._list.refresh()
        self._results.refresh()

    @staticmethod
    async def _busy(button: Any, work: Any) -> None:
        button.props("loading")
        try:
            await work
        except (ValueError, NotConnectedError) as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")
