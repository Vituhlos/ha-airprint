"""The "needs a driver" repair: Fix asks for the driver link right there."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult

from .config_flow import async_driver_input, driver_fields
from .const import SUBENTRY


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, str | int | float | None] | None
) -> RepairsFlow:
    return DriverRepairFlow(data or {})


class DriverRepairFlow(RepairsFlow):
    def __init__(self, data: dict[str, Any]) -> None:
        self._entry_id = str(data.get("entry_id", ""))
        self._device = str(data.get("device", ""))
        self._name = str(data.get("name", ""))

    def _printer(self):
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None:
            return None, None
        subentry = next(
            (
                sub
                for sub in entry.subentries.values()
                if sub.subentry_type == SUBENTRY and sub.data.get("device") == self._device
            ),
            None,
        )
        return entry, subentry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_driver()

    async def async_step_driver(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        entry, subentry = self._printer()
        if subentry is None:
            return self.async_abort(reason="printer_removed")

        errors: dict[str, str] = {}
        if user_input is not None:
            coordinator = getattr(entry, "runtime_data", None)
            driver, errors = await async_driver_input(
                self.hass, coordinator.slug if coordinator else None, user_input
            )
            if not driver["driver"]:
                errors["driver"] = "driver_required"
            if not errors:
                # Saving the printer reloads the integration, which hands the
                # link to the add-on; the add-on restarts and installs it. The
                # repair comes back if the driver still does not work.
                self.hass.config_entries.async_update_subentry(
                    entry, subentry, data={**subentry.data, **driver}
                )
                return self.async_create_entry(data={})

        return self.async_show_form(
            step_id="driver",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(driver_fields(required=True)), user_input or {}
            ),
            errors=errors,
            description_placeholders={"name": self._name or subentry.title},
        )
