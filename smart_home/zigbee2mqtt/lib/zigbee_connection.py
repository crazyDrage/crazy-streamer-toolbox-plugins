from typing import Any

from nicegui import ui

from streamer_toolbox.core.connections.connection_base import ConnectionBase
from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.connection_status import ConnectionStatus
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile
from streamer_toolbox.core.connections.setting_field import SettingField
from streamer_toolbox.core.interfaces.box import Box

from .boxes.get_device_state import GetDeviceState
from .boxes.send_to_device import SendToDevice
from .boxes.set_light import SetLight
from .boxes.switch_device import SwitchDevice
from .mqtt_finder import MqttFinder
from .zigbee_bridge import ZigbeeBridge


class ZigbeeConnection(ConnectionBase):
    """Zigbee2MQTT through the MQTT server it uses (often Mosquitto, or the one in Home Assistant).
    The password, if the server has one, is kept in its own file (the plugin's key), never in toolbox.toml.

    Tried against a stand-in MQTT server in the tests, not yet against a real Zigbee2MQTT."""

    id = "zigbee2mqtt"
    title = "Zigbee2MQTT"
    icon = "lightbulb"
    kind = "smart_home"
    retry_when_down = True

    def __init__(self, bridge: ZigbeeBridge, password: SecretFile, finder: MqttFinder | None = None) -> None:
        super().__init__({"host": "localhost", "port": "1883", "username": "", "base_topic": "zigbee2mqtt"})
        self._bridge = bridge
        self._password = password
        self.finder = finder or MqttFinder()

    @property
    def bridge(self) -> ZigbeeBridge:
        return self._bridge

    def fields(self) -> list[SettingField]:
        return [SettingField("host", "MQTT server", hint="The PC it runs on: localhost, an IP or a name"),
                SettingField("port", "Port", hint="1883 unless you changed it"),
                SettingField("username", "User name", hint="Empty if the MQTT server has no login"),
                SettingField("base_topic", "Base topic", hint="Zigbee2MQTT's base_topic, zigbee2mqtt unless "
                                                              "you changed it")]

    def add_gui_settings(self) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput
        from .zigbee_devices_view import ZigbeeDevicesView
        SecretInput(self._password, "MQTT password")
        ui.label("Only if the MQTT server has a login. Saved in its own file, never shown again.") \
            .classes("text-xs opacity-60")
        ZigbeeDevicesView(self).build()

    def lost(self) -> None:
        """The MQTT server went away: the toolbox tries again by itself (retry_when_down)."""
        if self._settings["enabled"]:
            self._set_status(ConnectionStatus(ConnectionState.ERROR, "Lost the MQTT server, trying again"))

    async def test(self, settings: dict[str, Any]) -> ConnectionStatus:
        probe = ZigbeeBridge(lambda device, data: None)
        try:
            return await self._connect(probe, settings)
        finally:
            await probe.stop()

    async def start(self) -> None:
        self._set_status(await self._connect(self._bridge, self._settings))

    async def stop(self) -> None:
        await self._bridge.stop()
        self._set_status(ConnectionStatus(ConnectionState.OFF))

    def boxes(self) -> list[Box]:
        return [SwitchDevice(self._bridge, self._need_on), SetLight(self._bridge, self._need_on),
                GetDeviceState(self._bridge, self._need_on), SendToDevice(self._bridge, self._need_on)]

    async def _connect(self, bridge: ZigbeeBridge, settings: dict[str, Any]) -> ConnectionStatus:
        host = str(settings.get("host") or "").strip()
        if not host:
            return ConnectionStatus(ConnectionState.ERROR, "Type the MQTT server's address")
        try:
            port = int(str(settings.get("port") or "1883").strip())
        except ValueError:
            return ConnectionStatus(ConnectionState.ERROR, "The port must be a number, like 1883")
        user = str(settings.get("username") or "").strip()
        base = str(settings.get("base_topic") or "").strip() or "zigbee2mqtt"
        try:
            answered = await bridge.start(host, port, user, self._password.read_or_empty() if user else "", base)
        except ConnectionError as e:
            return ConnectionStatus(ConnectionState.ERROR, self._password.hide(str(e)))
        facts = (("MQTT server", f"{host}:{port}"), ("Devices", str(len(bridge.devices))))
        if not answered:
            return ConnectionStatus(ConnectionState.CONNECTED, f"The MQTT server works, but Zigbee2MQTT didn't "
                                                               f"answer under '{base}' (is it running?)", facts)
        return ConnectionStatus(ConnectionState.CONNECTED, "", facts)

    def _need_on(self) -> None:
        if not self._settings["enabled"]:
            raise NotConnectedError("Zigbee2MQTT is switched off under Connections → Zigbee2MQTT")
        if not self._bridge.connected:
            raise NotConnectedError(f"Zigbee2MQTT is not connected ({self._status.detail or 'press Connect'})")
