"""Notifications sent by the integration (the add-on holds no Home Assistant API access)."""

from __future__ import annotations

import copy
from datetime import timedelta

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.airprint.notifications import STORAGE_KEY, Notifier

from .conftest import OTHER, STATUS, URL
from .test_entities import entry_with_printer

STUCK = "airprint_stuck_HP_Laser"
NEW = "airprint_new_dnssd_Brother_HL_L2350DW_pdl_datastream_tcp_local_"
FOUND = {"device": OTHER, "name": "Brother HL-L2350DW", "address": "192.168.1.51"}


def _notifications(hass: HomeAssistant) -> dict:
    return persistent_notification._async_get_or_create_notifications(hass)


def _printer(**changes) -> dict:
    return {**copy.deepcopy(STATUS["printers"][0]), **changes}


async def _notifier(hass: HomeAssistant, hass_storage, stored=None) -> Notifier:
    if stored is not None:
        hass_storage[STORAGE_KEY] = {"version": 1, "key": STORAGE_KEY, "data": stored}
    notifier = Notifier(hass)
    await notifier.async_load()
    return notifier


async def test_ids_are_the_ones_the_addon_used(hass: HomeAssistant, hass_storage) -> None:
    """An old add-on and the integration replace each other's notification."""
    notifier = await _notifier(hass, hass_storage, stored=[])

    notifier.async_update([_printer(problem=True, jobs=1)], [FOUND])

    assert set(_notifications(hass)) == {STUCK, NEW}


async def test_refusing_jobs_is_notified_once_then_dismissed(hass: HomeAssistant, hass_storage) -> None:
    notifier = await _notifier(hass, hass_storage, stored=[])

    notifier.async_update([_printer(problem=True, jobs=2, reasons=["Out of paper"])], [])
    notification = _notifications(hass)[STUCK]
    assert notification["title"] == "Printer not accepting jobs"
    assert notification["message"] == (
        "**🖨️ HP Laser** is refusing print jobs and 2 job(s) are waiting. Out of paper."
    )

    # Dismissed by the user while still stuck: it stays dismissed.
    persistent_notification.async_dismiss(hass, STUCK)
    notifier.async_update([_printer(problem=True, jobs=3)], [])
    assert STUCK not in _notifications(hass)

    # Fixed, then stuck again: a new notification.
    notifier.async_update([_printer(problem=False, jobs=3)], [])
    notifier.async_update([_printer(problem=True, jobs=1)], [])
    assert STUCK in _notifications(hass)

    notifier.async_update([_printer(problem=False, jobs=0)], [])
    assert STUCK not in _notifications(hass)


async def test_a_problem_with_no_jobs_waiting_is_not_notified(hass: HomeAssistant, hass_storage) -> None:
    notifier = await _notifier(hass, hass_storage, stored=[])

    notifier.async_update([_printer(problem=True, jobs=0)], [])

    assert STUCK not in _notifications(hass)


async def test_a_new_printer_is_announced_once_ever(hass: HomeAssistant, hass_storage) -> None:
    notifier = await _notifier(hass, hass_storage, stored=[])

    notifier.async_update([], [FOUND])
    assert _notifications(hass)[NEW]["title"] == "New printer found"
    persistent_notification.async_dismiss(hass, NEW)

    notifier.async_update([], [FOUND])
    assert NEW not in _notifications(hass)

    # Still known after a Home Assistant restart.
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=5))
    await hass.async_block_till_done()
    assert hass_storage[STORAGE_KEY]["data"] == [NEW]
    restarted = await _notifier(hass, hass_storage)
    restarted.async_update([], [FOUND])
    assert NEW not in _notifications(hass)


async def test_first_run_does_not_announce_printers_the_addon_already_did(
    hass: HomeAssistant, hass_storage
) -> None:
    """Upgrading: the add-on announced these; announcing again would nag."""
    persistent_notification.async_create(hass, "old", notification_id="airprint_nodriver_HP_Laser")
    notifier = await _notifier(hass, hass_storage)

    notifier.async_update([_printer()], [FOUND])

    assert NEW not in _notifications(hass)
    # ...and the "needs a driver" notification of older add-ons is cleared.
    assert "airprint_nodriver_HP_Laser" not in _notifications(hass)

    later = {**FOUND, "device": "dnssd://Canon._pdl-datastream._tcp.local/"}
    notifier.async_update([_printer()], [FOUND, later])
    assert "airprint_new_dnssd_Canon_pdl_datastream_tcp_local_" in _notifications(hass)


async def test_setup_sends_them_from_the_status_feed(hass: HomeAssistant, aioclient_mock, status, addon) -> None:
    status["printers"][0].update(problem=True, jobs=1)
    aioclient_mock.get(URL, json=status)
    entry = entry_with_printer()
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert STUCK in _notifications(hass)
