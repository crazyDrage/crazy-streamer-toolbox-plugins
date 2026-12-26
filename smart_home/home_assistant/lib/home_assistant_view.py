from typing import TYPE_CHECKING, Any

from nicegui import ui

from .field_filler import FieldFiller

if TYPE_CHECKING:
    from .home_assistant_connection import HomeAssistantConnection


class HomeAssistantView:
    """On the connection's tab: search the network for Home Assistant (a found one goes into Address), and log
    in on Home Assistant's own page so the toolbox makes its own token."""

    def __init__(self, connection: "HomeAssistantConnection") -> None:
        self._connection = connection
        self._found: list[str] | None = None

    def build(self) -> None:
        with ui.row().classes("items-center gap-2"):
            ui.button("Search my network", icon="search", on_click=lambda e: self._busy(e.sender, self._search())) \
                .props("no-caps outline dense")
            if self._connection.login is not None:
                ui.button("Log in with Home Assistant", icon="login",
                          on_click=lambda e: self._busy(e.sender, self._log_in())).props("no-caps unelevated dense")
        ui.label("Log in opens Home Assistant's own login page; afterwards the toolbox has its own token (you see "
                 "it under your profile → Security and can take it away there).").classes("text-xs opacity-60")
        self._results()

    @ui.refreshable_method
    def _results(self) -> None:
        if self._found is None:
            return
        if not self._found:
            ui.label("No Home Assistant found in your network (is it on port 8123?). Type its address above.") \
                .classes("text-xs opacity-70")
        for url in self._found:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                ui.label(url).classes("text-sm flex-1")
                ui.button("Use", icon="check", on_click=lambda _, u=url: self._use(u)).props("no-caps dense flat")

    async def _search(self) -> None:
        ui.notify("Searching your network (a few seconds) ...")
        self._found = await self._connection.finder.search()
        self._results.refresh()

    def _use(self, url: str) -> None:
        if FieldFiller.fill("Address", url):
            ui.notify("Filled in. Log in (or paste a token), then press Connect.", type="positive")

    async def _log_in(self) -> None:
        origin = await ui.run_javascript("window.location.origin")
        address = await self._login_page(str(origin))
        ui.navigate.to(address, new_tab=True)
        ui.notify("Log in on the Home Assistant page that opened, then press Connect here.", multi_line=True)

    async def _login_page(self, origin: str) -> str:
        return self._connection.login.begin(self._connection.address_typed(), origin)

    @staticmethod
    async def _busy(button: Any, work: Any) -> None:
        button.props("loading")
        try:
            await work
        except ValueError as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")
