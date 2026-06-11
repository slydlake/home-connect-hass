"""Tests for the EPREL-anchor-based kWh/L consumption estimate sensors (WP2)."""

from __future__ import annotations

import pytest
from home_connect_async.appliance import Appliance, Option, Program
from home_connect_async.callback_registery import CallbackRegistry

from custom_components.home_connect_alt.common import Configuration
from custom_components.home_connect_alt.consumption_anchors import get_anchor
from custom_components.home_connect_alt.sensor import (
    OPTION_ENERGY_FORECAST,
    OPTION_WATER_FORECAST,
    EcoCacheExtraData,
    EnergyForecastEstimateSensor,
    WaterForecastEstimateSensor,
    _is_eco_program,
    _option_in_program,
)

ANCHOR = get_anchor("SR85E802LE")


def _make_appliance(program_key: str, energy_pct: float, water_pct: float) -> Appliance:
    """Build a minimal Appliance with a program reporting the given forecasts."""
    program = Program(
        key=program_key,
        options={
            OPTION_ENERGY_FORECAST: Option(key=OPTION_ENERGY_FORECAST, value=energy_pct),
            OPTION_WATER_FORECAST: Option(key=OPTION_WATER_FORECAST, value=water_pct),
        },
    )
    return Appliance(
        name="Dishwasher",
        brand="SIEMENS",
        vib="SR85E802LE",
        connected=True,
        type="Dishwasher",
        enumber="SR85E802LE/01",
        haId="SIEMENS-406040398121000985",
        uri="",
        active_program=program,
        selected_program=program,
        _callbacks=CallbackRegistry(),
    )


def test_is_eco_program() -> None:
    assert _is_eco_program(_make_appliance("Dishcare.Dishwasher.Program.Eco50", 35, 44))
    assert not _is_eco_program(_make_appliance("Dishcare.Dishwasher.Program.Auto2", 52, 52))


def test_option_in_program() -> None:
    appliance = _make_appliance("Dishcare.Dishwasher.Program.Auto2", 52, 52)
    assert _option_in_program(appliance, OPTION_ENERGY_FORECAST)
    assert not _option_in_program(appliance, "Some.Other.Option")


def test_eco_cache_extra_data_round_trip() -> None:
    data = EcoCacheExtraData(eco_pct=35.0)
    assert EcoCacheExtraData.from_dict(data.as_dict()) == data
    assert EcoCacheExtraData.from_dict({}) is None


@pytest.mark.asyncio
async def test_estimate_is_unknown_until_eco_calibrated(hass) -> None:
    appliance = _make_appliance("Dishcare.Dishwasher.Program.Auto2", 52, 52)
    sensor = EnergyForecastEstimateSensor(appliance, OPTION_ENERGY_FORECAST, Configuration({}), ANCHOR)
    sensor.hass = hass

    assert sensor.native_value is None


@pytest.mark.asyncio
async def test_eco_pct_is_cached_and_used_for_conversion(hass) -> None:
    appliance = _make_appliance("Dishcare.Dishwasher.Program.Auto2", 52, 52)
    energy_sensor = EnergyForecastEstimateSensor(appliance, OPTION_ENERGY_FORECAST, Configuration({}), ANCHOR)
    water_sensor = WaterForecastEstimateSensor(appliance, OPTION_WATER_FORECAST, Configuration({}), ANCHOR)
    energy_sensor.hass = hass
    water_sensor.hass = hass

    # Selecting the Eco program once reports forecast = 35% energy / 44% water
    appliance.active_program = Program(
        key="Dishcare.Dishwasher.Program.Eco50",
        options={
            OPTION_ENERGY_FORECAST: Option(key=OPTION_ENERGY_FORECAST, value=35),
            OPTION_WATER_FORECAST: Option(key=OPTION_WATER_FORECAST, value=44),
        },
    )
    appliance.selected_program = appliance.active_program
    await energy_sensor.async_on_update(appliance, OPTION_ENERGY_FORECAST, 35)
    await water_sensor.async_on_update(appliance, OPTION_WATER_FORECAST, 44)

    assert energy_sensor._eco_pct == 35
    assert water_sensor._eco_pct == 44

    # Switching back to Auto2 at 52% converts using the cached Eco anchor
    appliance.active_program = Program(
        key="Dishcare.Dishwasher.Program.Auto2",
        options={
            OPTION_ENERGY_FORECAST: Option(key=OPTION_ENERGY_FORECAST, value=52),
            OPTION_WATER_FORECAST: Option(key=OPTION_WATER_FORECAST, value=52),
        },
    )
    appliance.selected_program = appliance.active_program

    assert energy_sensor.native_value == pytest.approx(round(0.512 / 0.35 * 0.52, 3))
    assert water_sensor.native_value == pytest.approx(round(8.7 / 0.44 * 0.52, 3))


@pytest.mark.asyncio
async def test_eco_pct_not_overwritten_by_non_eco_updates(hass) -> None:
    appliance = _make_appliance("Dishcare.Dishwasher.Program.Eco50", 35, 44)
    sensor = EnergyForecastEstimateSensor(appliance, OPTION_ENERGY_FORECAST, Configuration({}), ANCHOR)
    sensor.hass = hass

    await sensor.async_on_update(appliance, OPTION_ENERGY_FORECAST, 35)
    assert sensor._eco_pct == 35

    appliance.active_program = Program(
        key="Dishcare.Dishwasher.Program.Auto2",
        options={OPTION_ENERGY_FORECAST: Option(key=OPTION_ENERGY_FORECAST, value=52)},
    )
    appliance.selected_program = appliance.active_program
    await sensor.async_on_update(appliance, OPTION_ENERGY_FORECAST, 52)

    assert sensor._eco_pct == 35
