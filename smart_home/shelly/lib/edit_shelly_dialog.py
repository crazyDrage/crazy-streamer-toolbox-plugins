from collections.abc import Callable
from typing import TYPE_CHECKING

from nicegui import ui

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .shelly_device import ShellyDevice

if TYPE_CHECKING:
    from .shelly_connection import ShellyConnection


class EditShellyDialog:
    """A Shelly's own settings in a window (his 12-26: "the edit should open a popup to change the settings of
    the device - login - name - refresh"): its name (onto the Shelly itself too if he wants), its login (a gen 1
    one has a user name; the password is never shown, only that there is one) and how often it is looked at
    when it has no live line. Save connects again with them. A gen 1 Shelly also gets its action addresses to
    copy into the Shelly (his 12-26: "I can set an url ... we need to add an text to copy and paste it")."""

    def __init__(self, connection: "ShellyConnection", device: ShellyDevice, done: Callable[[], None]) -> None:
        self._connection = connection
        self._device = device
        self._done = done

    def open(self) -> None:
        device = self._device
        has_password = self._connection.has_own_password(device.key)
        with ui.dialog() as dialog, ui.card().classes("w-[30rem] max-w-full gap-2"):
            ui.label(f"Edit {device.name}").classes("text-lg font-semibold")
            where = self._connection.account_name(device.account) if device.cloud else device.address
            ui.label(f"{device.model or '?'} · gen {device.gen} · {where}"
                     + (f" · MAC {device.mac_text}" if device.mac and not device.cloud else "")) \
                .classes("text-xs opacity-70")
            ui.label("Name").classes("text-subtitle2 mt-1")
            name = ui.input("Its name in boxes and triggers", value=device.name).props("dense outlined") \
                .classes("w-full")
            on_device = ui.checkbox("Give the Shelly itself this name too (what its app shows)") \
                .classes("text-sm")
            if device.cloud:
                on_device.set_visibility(False)
            username = password = clear = None
            if not device.cloud:
                ui.label("Login").classes("text-subtitle2 mt-1")
                ui.label("Only if this Shelly has a login. "
                         + ("It has a password (not shown): type a new one to replace it." if has_password else
                            "None saved.")).classes("text-xs opacity-70")
                with ui.row().classes("items-center gap-2 w-full no-wrap"):
                    username = ui.input("User name", value=device.username).props("dense outlined").classes("w-36")
                    if device.gen >= 2:
                        username.value = "admin"
                        username.disable()
                        username.tooltip("Gen 2 and newer always log in as admin")
                    password = ui.input("Password", password=True, password_toggle_button=True) \
                        .props("dense outlined autocomplete=new-password").classes("flex-1")
                if has_password:
                    clear = ui.checkbox("Take the password away (it has no login)").classes("text-sm")
            ui.label("Refresh").classes("text-subtitle2 mt-1")
            live = "A gen 2+ Shelly in your network tells changes at once over its live line; this is for when the " \
                   "line is down. " if device.gen >= 2 and not device.cloud else ""
            cloud = "Shelly Cloud: not more often than every 15 seconds. " if device.cloud else ""
            ui.label(f"How often the toolbox looks at it, for Shelly changed and Button pushed. {live}{cloud}"
                     "0: never.").classes("text-xs opacity-70")
            every = ui.number("Every ... seconds", value=device.every, min=0, max=3600, step=0.5) \
                .props("dense outlined").classes("w-40")
            if device.gen == 1 and not device.cloud:
                self._actions()
            said = ui.label("").classes("text-sm text-negative break-words")

            async def save() -> None:
                button.props("loading")
                said.set_text("")
                new_password = None
                if clear is not None and clear.value:
                    new_password = ""
                elif password is not None and password.value:
                    new_password = str(password.value)
                try:
                    await self._connection.edit(device.key, str(name.value or ""),
                                                str(username.value if username is not None else "admin"),
                                                new_password, every.value, bool(on_device.value))
                except (ValueError, NotConnectedError) as e:
                    said.set_text(str(e))
                    return
                finally:
                    button.props(remove="loading")
                dialog.close()
                ui.notify(f"Saved {name.value}", type="positive")
                self._done()

            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=dialog.close).props("flat no-caps")
                button = ui.button("Save", icon="check", on_click=save).props("unelevated no-caps")
        dialog.open()

    def _actions(self) -> None:
        """Per action of a gen 1 Shelly its name there and the address to paste: the Shelly then calls the
        toolbox at once on a push or switch (Shelly button pushed / Shelly changed start right away)."""
        why, addresses = self._connection.action_addresses(self._device)
        ui.label("Actions (instant)").classes("text-subtitle2 mt-1")
        ui.label("Paste an address into the Shelly: its web page (its address in a browser) → Settings → Actions "
                 "(or the Shelly app → Actions), at the action with the same name, ticked on. Then Shelly button "
                 "pushed and Shelly changed start at once, not only at the next look. Only the ones you need.") \
            .classes("text-xs opacity-70")
        if why:
            ui.label(why).classes("text-xs text-warning")
            return
        with ui.column().classes("w-full gap-1 max-h-72 overflow-y-auto"):
            for label, address in addresses:
                with ui.row().classes("items-center gap-1 w-full no-wrap"):
                    ui.input(label, value=address).props("dense outlined readonly").classes("flex-1 min-w-0")
                    ui.button(icon="content_copy", on_click=lambda _, a=address, n=label: self._copy(a, n)) \
                        .props("flat round dense").tooltip("Copy")

    @staticmethod
    def _copy(address: str, label: str) -> None:
        ui.clipboard.write(address)
        ui.notify(f"Copied: {label}", type="positive")
