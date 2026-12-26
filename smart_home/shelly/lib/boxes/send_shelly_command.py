import json
from typing import Any

from .shelly_box import ShellyBox


class SendShellyCommand(ShellyBox):
    name = "send_command"
    label = "Send command"
    help = "Sends any command the Shelly knows (a cover to 50 %, a scene, ...), as its API documents it"
    flow_only = True
    typed = ("params",)
    outputs = {"answer": "object"}
    hints = {**ShellyBox.hints,
             "command": "Gen 2 and up: a method like Cover.GoToPosition; gen 1: a path like /roller/0",
             "params": 'An object, e.g. {"id": 0, "pos": 50} (gen 1: {"go": "to_pos", "roller_pos": 50}); '
                       'empty: none'}

    async def run(self, device: str, command: str, params: Any = "") -> dict[str, Any]:
        self.need_on()
        shelly = self.api.device(device)
        what = str(command or "").strip()
        if shelly.cloud:
            raise ValueError(f"{shelly.name} is reached through Shelly Cloud, which takes only switch and light "
                             "commands: add it from your network for this box")
        if isinstance(params, str):
            try:
                params = json.loads(params) if params.strip() else {}
            except ValueError:
                raise ValueError(f'Params must be an object like {{"id": 0}}, not {params!r}') from None
        if not isinstance(params, dict):
            raise ValueError("Params must be an object")
        if shelly.gen == 1:
            if not what.startswith("/"):
                raise ValueError(f"{shelly.name} is a gen 1 Shelly: the command is a path like /relay/0, "
                                 f"not {what!r}")
            answer = await self.api.http(shelly, what, params)
        else:
            if "." not in what:
                raise ValueError(f"The command must look like Switch.Set, not {what!r}")
            answer = await self.api.rpc(shelly, what, params)
        return {"answer": answer if isinstance(answer, dict) else {"result": answer}}
