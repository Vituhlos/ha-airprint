from __future__ import annotations

import re

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AirPrintConfigEntry
from .entity import AirPrintEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: AirPrintConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    added_supplies: set[tuple[str, str]] = set()

    for subentry_id, subentry in entry.subentries.items():
        printer = dict(subentry.data)
        async_add_entities(
            [
                AirPrintStatus(coordinator, printer),
                AirPrintJobs(coordinator, printer),
                AirPrintToner(coordinator, printer),
                AirPrintPages(coordinator, printer),
            ],
            config_subentry_id=subentry_id,
        )


    @callback
    def add_supplies() -> None:
        for subentry_id, subentry in entry.subentries.items():
            printer = dict(subentry.data)
            state = coordinator.data.get(printer.get("device", ""), {})
            new_entities = []
            for supply in state.get("supplies") or []:
                if not isinstance(supply, dict):
                    continue
                supply_id = str(supply.get("id", ""))
                key = (subentry_id, supply_id)
                if not re.fullmatch(r"[a-z0-9_]{1,80}", supply_id) or key in added_supplies:
                    continue
                added_supplies.add(key)
                new_entities.append(AirPrintSupply(coordinator, printer, supply))
            if new_entities:
                async_add_entities(new_entities, config_subentry_id=subentry_id)

    add_supplies()
    entry.async_on_unload(coordinator.async_add_listener(add_supplies))


_STATUS_REASONS = {
    "Paper jam": "paper_jam",
    "Out of paper": "out_of_paper",
    "Out of toner": "out_of_ink",
    "Door open": "door_open",
    "Offline": "device_reports_offline",
    "Needs attention": "needs_attention",
    "Paper low": "paper_low",
    "Toner low": "ink_low",
}
_STATUS_OPTIONS = [
    "no_driver", "offline", "ready", "printing", "not_accepting_jobs",
    "needs_attention", "paper_jam", "out_of_paper", "out_of_ink", "door_open",
    "device_reports_offline", "paper_low", "ink_low",
]


def _printer_status(printer: dict) -> str:
    if not printer.get("driver"):
        return "no_driver"
    if not printer.get("online"):
        return "offline"
    reasons = printer.get("reasons") or []
    for reason, state in _STATUS_REASONS.items():
        if reason in reasons:
            return state
    if reasons:
        return "needs_attention"
    if printer.get("problem"):
        return "not_accepting_jobs"
    if printer.get("jobs"):
        return "printing"
    return "ready"


class AirPrintStatus(AirPrintEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = _STATUS_OPTIONS

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "status")

    @property
    def native_value(self) -> str:
        return _printer_status(self.printer)

    @property
    def extra_state_attributes(self) -> dict:
        return {"reasons": list(self.printer.get("reasons") or [])}


class AirPrintJobs(AirPrintEntity, SensorEntity):
    _attr_native_unit_of_measurement = "jobs"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "jobs")

    @property
    def native_value(self) -> int:
        return int(self.printer.get("jobs", 0))


class AirPrintToner(AirPrintEntity, SensorEntity):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "toner")

    @property
    def available(self) -> bool:
        return super().available and self.printer.get("toner") is not None

    @property
    def native_value(self) -> int | None:
        return self.printer.get("toner")

    @property
    def extra_state_attributes(self) -> dict:
        return {"cartridge": self.printer.get("supply", "")}


class AirPrintSupply(AirPrintEntity, SensorEntity):
    """Individual supply; stable ID even when its level becomes unknown."""

    _attr_icon = "mdi:water-percent"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, printer: dict, supply: dict) -> None:
        self._supply_id = str(supply["id"])
        super().__init__(coordinator, printer, f"supply_{self._supply_id}")
        if self._supply_id in {"canon_black", "canon_color"}:
            self._attr_translation_key = self._supply_id
        else:
            self._attr_translation_key = None
            self._attr_name = str(supply.get("name") or f"Supply {self._supply_id}")[:160]

    @property
    def _supply(self) -> dict:
        return next((item for item in self.printer.get("supplies") or []
                     if isinstance(item, dict) and item.get("id") == self._supply_id), {})

    @property
    def native_value(self) -> int | None:
        value = self._supply.get("level")
        return value if type(value) is int and 0 <= value <= 100 else None

    @property
    def available(self) -> bool:
        return super().available and self.printer.get("online", False) and self.native_value is not None

    @property
    def extra_state_attributes(self) -> dict:
        return {"cartridge": self._supply.get("name"),
                "supply_type": self._supply.get("type"),
                "source": self._supply.get("source")}


class AirPrintPages(AirPrintEntity, SensorEntity):
    _attr_native_unit_of_measurement = "pages"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator, printer: dict) -> None:
        super().__init__(coordinator, printer, "pages")

    @property
    def available(self) -> bool:
        return super().available and self.printer.get("pages") is not None

    @property
    def native_value(self) -> int | None:
        return self.printer.get("pages")
