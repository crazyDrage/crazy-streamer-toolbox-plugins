from collections.abc import Callable
from typing import Any

from nicegui import ui

from streamer_toolbox.core.connections.connection_base import ConnectionBase
from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.connection_status import ConnectionStatus
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile
from streamer_toolbox.core.connections.setting_field import SettingField
from streamer_toolbox.core.interfaces.box import Box

from .boxes.call_service import CallService
from .boxes.get_entity_state import GetEntityState
from .boxes.set_light import SetLight
from .boxes.switch_entity import SwitchEntity
from .field_filler import FieldFiller
from .home_assistant_api import HomeAssistantApi
from .home_assistant_finder import HomeAssistantFinder
from .home_assistant_login import HomeAssistantLogin
from .home_assistant_socket import HomeAssistantSocket

ADDRESS = "Address"


class HomeAssistantConnection(ConnectionBase):
    """Home Assistant over its REST API, with a long-lived access token (kept in its own file, the plugin's
    key, never in toolbox.toml). Every device Home Assistant has works: Zigbee, Tuya, Hue, Shelly, ...

    The token is pasted, or made by logging in on Home Assistant's own page (HomeAssistantLogin). Home
    Assistant is found by a search of the network (HomeAssistantFinder). A live line (HomeAssistantSocket)
    tells at once when an entity changes: `changed(entity_id, new_state, old_state)`.

    Tried against a stand-in in the tests, not yet against a real Home Assistant."""

    id = "home_assistant"
    title = "Home Assistant"
    icon = "home"
    kind = "smart_home"
    retry_when_down = True

    def __init__(self, api: HomeAssistantApi, token: SecretFile,
                 changed: Callable[[str, dict | None, dict | None], None] = lambda entity, new, old: None,
                 finder: HomeAssistantFinder | None = None, login: HomeAssistantLogin | None = None,
                 make_socket: Callable[..., HomeAssistantSocket] = HomeAssistantSocket) -> None:
        super().__init__({"url": "http://homeassistant.local:8123"})
        self._api = api
        self._token = token
        self.finder = finder or HomeAssistantFinder()
        self.login = login
        self._socket = make_socket(token, changed, self._live)
        self._live_text = "not yet"
        self._facts: tuple[tuple[str, str], ...] = ()

    def fields(self) -> list[SettingField]:
        return [SettingField("url", ADDRESS, hint="Where you open Home Assistant, e.g. "
                                                    "http://homeassistant.local:8123 or http://192.168.1.20:8123")]

    def add_gui_settings(self) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput

        from .home_assistant_view import HomeAssistantView
        HomeAssistantView(self).build()
        SecretInput(self._token, "Access token")
        ui.label("Or by hand: in Home Assistant your profile (bottom left) → Security → Long-lived access tokens → "
                 "Create token. Saved in its own file, never shown again.").classes("text-xs opacity-60")

    def address_typed(self) -> str:
        return FieldFiller.read(ADDRESS) or str(self._settings.get("url") or "")

    async def test(self, settings: dict[str, Any]) -> ConnectionStatus:
        url = str(settings.get("url") or "").strip()
        try:
            await self._api.call("GET", "/api/", url=url, timeout=5)
            config = await self._api.call("GET", "/api/config", url=url, timeout=5)
        except (ValueError, NotConnectedError) as e:
            return ConnectionStatus(ConnectionState.ERROR, str(e))
        facts = (("Home", str(config.get("location_name", ""))), ("Version", str(config.get("version", ""))))
        return ConnectionStatus(ConnectionState.CONNECTED, "", facts)

    async def start(self) -> None:
        await self._socket.stop()
        status = await self.test(self._settings)
        self._facts = status.facts
        if status.ok:
            self._api.url = str(self._settings["url"]).strip()
            self._live_text = "starting"
            self._socket.start(self._api.url)
            status = self._with_live(status)
        self._set_status(status)

    async def stop(self) -> None:
        await self._socket.stop()
        self._set_status(ConnectionStatus(ConnectionState.OFF))

    def _live(self, live: bool, why: str) -> None:
        self._live_text = "yes, changes come at once" if live else why
        if self._status.ok:
            self._set_status(self._with_live(self._status))

    def _with_live(self, status: ConnectionStatus) -> ConnectionStatus:
        return ConnectionStatus(status.state, status.detail, (*self._facts, ("Live line", self._live_text)))

    def boxes(self) -> list[Box]:
        return [SwitchEntity(self._api, self._need_on), SetLight(self._api, self._need_on),
                GetEntityState(self._api, self._need_on), CallService(self._api, self._need_on)]

    def _need_on(self) -> None:
        if not self._settings["enabled"]:
            raise NotConnectedError("Home Assistant is switched off under Connections → Home Assistant")
        if not self._status.ok:
            raise NotConnectedError(f"Home Assistant is not connected ({self._status.detail or 'press Connect'})")
