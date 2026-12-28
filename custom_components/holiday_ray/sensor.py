"""Sensors: next holiday, its date, days until, remaining quota."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, Platform, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HolidayRayConfigEntry, HolidayRayCoordinator, HolidayRayData
from .entity import HolidayRayEntity


@dataclass(frozen=True, kw_only=True)
class HolidayRaySensorDescription(SensorEntityDescription):
    """Description with a value getter."""

    value_fn: Callable[[HolidayRayData], str | int | date | None]


def _next(data: HolidayRayData, field: str) -> Any:
    return data.next_holiday.get(field) if data.next_holiday else None


DESCRIPTIONS = (
    HolidayRaySensorDescription(
        key="next_holiday",
        translation_key="next_holiday",
        value_fn=lambda d: _next(d, "name"),
    ),
    HolidayRaySensorDescription(
        key="next_holiday_date",
        translation_key="next_holiday_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d: date.fromisoformat(_next(d, "date")) if d.next_holiday else None,
    ),
    HolidayRaySensorDescription(
        key="days_until_next_holiday",
        translation_key="days_until_next_holiday",
        native_unit_of_measurement=UnitOfTime.DAYS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.days_until_next,
    ),
    HolidayRaySensorDescription(
        key="quota_remaining",
        translation_key="quota_remaining",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="requests",
        value_fn=lambda d: d.quota_remaining,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HolidayRayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(HolidayRaySensor(coordinator, d) for d in DESCRIPTIONS)


class HolidayRaySensor(HolidayRayEntity, SensorEntity):
    """Value taken from the last daily refresh."""

    entity_description: HolidayRaySensorDescription

    def __init__(
        self,
        coordinator: HolidayRayCoordinator,
        description: HolidayRaySensorDescription,
    ) -> None:
        super().__init__(coordinator, Platform.SENSOR, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | date | None:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        key = self.entity_description.key
        if key == "next_holiday" and data.next_holiday:
            h = data.next_holiday
            return {
                "date": h["date"],
                "observed_date": h.get("observed_date"),
                "id": h["id"],
                "type": h["type"],
                "is_public_holiday": h["is_public_holiday"],
                "is_day_off": h["is_day_off"],
            }
        if key == "quota_remaining":
            return {
                "plan": data.plan_name,
                "monthly_limit": data.quota_limit,
                "resets_at": data.quota_resets_at,
            }
        return None
