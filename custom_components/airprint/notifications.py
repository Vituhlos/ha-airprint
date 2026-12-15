"""Notifications: a printer refusing jobs, and a printer that is not set up.

The add-on used to send these itself, which needed Home Assistant API access
(homeassistant_api) for its Supervisor token. They are sent from here
instead, so the add-on, whose print filters parse jobs from anyone on the
network, holds no token that can act on Home Assistant.

The notification IDs are the ones the add-on used, so an old add-on and this
integration replace each other's notification instead of showing two.
"""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.notified"
PREFIX = "airprint_"


def notification_id(kind: str, key: str) -> str:
    """The ID the add-on used: airprint_stuck_<queue>, airprint_new_<device>."""
    return f"{PREFIX}{kind}_{re.sub(r'[^A-Za-z0-9]+', '_', key)}"


class Notifier:
    """Sends each notification once; a dismissed one stays dismissed."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store[list[str]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._sent: set[str] = set()
        # First run after the add-on stopped sending these: printers it
        # already announced must not be announced again.
        self._first_run = False

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        self._first_run = stored is None
        self._sent = set(stored or [])

    def _save(self) -> None:
        self._store.async_delay_save(lambda: sorted(self._sent), 1)

    @callback
    def async_update(self, printers: list[dict[str, Any]], discovered: list[dict[str, Any]]) -> None:
        """Act on one full status report from the add-on."""
        changed = False

        if self._first_run:
            # Older add-ons sent "needs a driver" as a notification; it is a
            # repair now. Remove any left behind.
            for printer in printers:
                persistent_notification.async_dismiss(
                    self._hass, notification_id("nodriver", printer.get("id", ""))
                )

        for printer in printers:
            stuck = notification_id("stuck", printer.get("id", ""))
            if printer.get("problem") and printer.get("jobs", 0) > 0:
                if stuck not in self._sent:
                    self._sent.add(stuck)
                    changed = True
                    why = ", ".join(printer.get("reasons") or []) or (
                        "It is usually out of paper, jammed, or showing an error"
                    )
                    persistent_notification.async_create(
                        self._hass,
                        f"**{printer.get('name', '')}** is refusing print jobs and "
                        f"{printer['jobs']} job(s) are waiting. {why}.",
                        title="Printer not accepting jobs",
                        notification_id=stuck,
                    )
            elif not printer.get("problem") and stuck in self._sent:
                self._sent.discard(stuck)
                changed = True
                persistent_notification.async_dismiss(self._hass, stuck)

        for found in discovered:
            new = notification_id("new", found.get("device", ""))
            if new in self._sent:
                continue
            self._sent.add(new)
            changed = True
            if self._first_run:
                continue
            persistent_notification.async_create(
                self._hass,
                f"**{found.get('name', '')}** is on your network but is not set up. "
                "Add it under Settings → Devices & Services → AirPrint.",
                title="New printer found",
                notification_id=new,
            )

        if self._first_run:
            self._first_run = False
            changed = True
        if changed:
            self._save()
