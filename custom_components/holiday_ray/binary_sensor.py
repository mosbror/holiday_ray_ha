"""Binary sensors: public holiday today, day off today."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HolidayRayConfigEntry, HolidayRayCoordinator, HolidayRayData
from .entity import HolidayRayEntity


@dataclass(frozen=True, kw_only=True)
class HolidayRayBinarySensorDescription(BinarySensorEntityDescription):
    """Description with a value getter."""

    value_fn: Callable[[HolidayRayData], bool]


DESCRIPTIONS = (
    HolidayRayBinarySensorDescription(
        key="public_holiday_today",
        translation_key="public_holiday_today",
        value_fn=lambda d: d.is_public_holiday,
    ),
    HolidayRayBinarySensorDescription(
        key="day_off_today",
        translation_key="day_off_today",
        value_fn=lambda d: d.is_day_off,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayRayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(HolidayRayBinarySensor(coordinator, d) for d in DESCRIPTIONS)


class HolidayRayBinarySensor(HolidayRayEntity, BinarySensorEntity):
    """Holiday indicator for today in the country's time zone."""

    entity_description: HolidayRayBinarySensorDescription

    def __init__(
        self,
        coordinator: HolidayRayCoordinator,
        description: HolidayRayBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, Platform.BINARY_SENSOR, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {
            "date": data.today.isoformat(),
            "is_weekend": data.is_weekend,
            "holidays": [h["name"] for h in data.holidays_today],
        }
