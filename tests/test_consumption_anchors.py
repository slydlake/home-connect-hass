"""Tests for the EPREL-derived consumption anchor lookup (WP1)."""

from __future__ import annotations

from custom_components.home_connect_alt.consumption_anchors import get_anchor


def test_get_anchor_known_model() -> None:
    anchor = get_anchor("SR85E802LE")
    assert anchor is not None
    assert anchor["group"] == "dishwashers2019"
    assert anchor["eco_energy_kwh"] == 0.512
    assert anchor["eco_water_l"] == 8.7


def test_get_anchor_is_case_insensitive() -> None:
    assert get_anchor("sr85e802le") == get_anchor("SR85E802LE")


def test_get_anchor_unknown_model_returns_none() -> None:
    assert get_anchor("UNKNOWN-MODEL") is None


def test_get_anchor_none_vib_returns_none() -> None:
    assert get_anchor(None) is None
