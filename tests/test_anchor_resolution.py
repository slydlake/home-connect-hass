"""Tests for the consumption anchor resolution fallback chain (WP3)."""

from __future__ import annotations

import logging

from home_connect_async.appliance import Appliance
from home_connect_async.callback_registery import CallbackRegistry

from custom_components.home_connect_alt.common import Configuration
from custom_components.home_connect_alt.const import (
    CONF_APPLIANCE_SETTINGS,
    CONF_ECO_ENERGY_KWH,
    CONF_ECO_WATER_L,
)
from custom_components.home_connect_alt.consumption_anchors import ANCHOR_CONTRIBUTION_URL
from custom_components.home_connect_alt.sensor import _manual_anchor, _resolve_consumption_anchor


def _make_appliance(vib: str, ha_id: str = "SIEMENS-000000000000000001") -> Appliance:
    """Build a minimal Appliance with the given model identifier."""
    return Appliance(
        name="Dishwasher",
        brand="SIEMENS",
        vib=vib,
        connected=True,
        type="Dishwasher",
        enumber=f"{vib}/01",
        haId=ha_id,
        uri="",
        _callbacks=CallbackRegistry(),
    )


def test_manual_anchor_missing_settings_returns_none() -> None:
    appliance = _make_appliance("UNKNOWN-MODEL")
    assert _manual_anchor(appliance, Configuration({})) is None


def test_manual_anchor_partial_settings_returns_none() -> None:
    appliance = _make_appliance("UNKNOWN-MODEL")
    conf = Configuration({CONF_APPLIANCE_SETTINGS: {appliance.haId: {CONF_ECO_ENERGY_KWH: 0.5}}})
    assert _manual_anchor(appliance, conf) is None


def test_manual_anchor_complete_settings() -> None:
    appliance = _make_appliance("UNKNOWN-MODEL")
    conf = Configuration(
        {CONF_APPLIANCE_SETTINGS: {appliance.haId: {CONF_ECO_ENERGY_KWH: 0.5, CONF_ECO_WATER_L: 8.0}}}
    )
    anchor = _manual_anchor(appliance, conf)
    assert anchor == {"group": "manual", "eco_energy_kwh": 0.5, "eco_water_l": 8.0, "eprel_id": 0, "source": "manual"}


def test_resolve_prefers_eprel_anchor_over_manual() -> None:
    appliance = _make_appliance("SR85E802LE")
    conf = Configuration(
        {CONF_APPLIANCE_SETTINGS: {appliance.haId: {CONF_ECO_ENERGY_KWH: 1.0, CONF_ECO_WATER_L: 1.0}}}
    )
    anchor = _resolve_consumption_anchor(appliance, conf)
    assert anchor is not None
    assert anchor["source"] != "manual"
    assert anchor["eco_energy_kwh"] == 0.512


def test_resolve_falls_back_to_manual_anchor() -> None:
    appliance = _make_appliance("UNKNOWN-MODEL")
    conf = Configuration(
        {CONF_APPLIANCE_SETTINGS: {appliance.haId: {CONF_ECO_ENERGY_KWH: 0.5, CONF_ECO_WATER_L: 8.0}}}
    )
    anchor = _resolve_consumption_anchor(appliance, conf)
    assert anchor == {"group": "manual", "eco_energy_kwh": 0.5, "eco_water_l": 8.0, "eprel_id": 0, "source": "manual"}


def test_resolve_logs_hint_when_no_anchor_available(caplog) -> None:
    appliance = _make_appliance("UNKNOWN-MODEL")
    with caplog.at_level(logging.INFO):
        anchor = _resolve_consumption_anchor(appliance, Configuration({}))

    assert anchor is None
    assert appliance.vib in caplog.text
    assert ANCHOR_CONTRIBUTION_URL in caplog.text
