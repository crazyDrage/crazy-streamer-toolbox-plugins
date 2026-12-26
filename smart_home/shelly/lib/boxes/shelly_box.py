from collections.abc import Callable

from streamer_toolbox.core.interfaces.box import Box

from ..shelly_api import ShellyApi


class ShellyBox(Box):
    """What the Shelly boxes share: the API, `need_on` from the connection, and the device picker."""

    group = "Shelly"
    hints = {"device": "One of the Shellys under Connections → Shelly",
             "channel": "Which output: 0 is the first (a 2PM has 0 and 1); or one by name, like light:1"}

    def __init__(self, api: ShellyApi, need_on: Callable[[], None]) -> None:
        self.api = api
        self.need_on = need_on
        self.options = {"device": api.device_names, **self.more_options()}

    def more_options(self) -> dict:
        return {}
