"""Tests for the EPREL anchor sync script (WP4/WP5)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from aioresponses import aioresponses

from scripts.eprel_sync import (
    EPREL_API_BASE,
    EprelError,
    fetch_anchor,
    load_anchors,
    save_anchors,
    sync_anchors,
)

API_KEY = "test-key"

DISHWASHER_HIT = {
    "modelIdentifier": "SR85E802LE",
    "energyCons": 0.512,
    "waterCons": 8.7,
    "eprelRegistrationNumber": "2310008",
}

WASHING_MACHINE_HIT = {
    "modelIdentifier": "MLR 1061 W",
    "energyConsPerCycle": 0.648,
    "waterCons": 43,
    "eprelRegistrationNumber": 345497,
}


def _envelope(*hits: dict) -> dict:
    return {"size": len(hits), "offset": 0, "hits": list(hits)}


async def test_fetch_anchor_dishwasher() -> None:
    with aioresponses() as mocked:
        mocked.get(
            f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=SR85E802LE",
            payload=_envelope(DISHWASHER_HIT),
        )
        async with aiohttp.ClientSession() as session:
            anchor = await fetch_anchor(session, "SR85E802LE", "dishwashers2019", API_KEY)

    assert anchor == {
        "group": "dishwashers2019",
        "eco_energy_kwh": 0.512,
        "eco_water_l": 8.7,
        "eprel_id": 2310008,
        "source": "https://eprel.ec.europa.eu/screen/product/dishwashers2019/2310008",
    }


async def test_fetch_anchor_washing_machine_uses_water_cons_field() -> None:
    """washingmachines2019 uses ``waterCons``, not ``waterConsPerCycle``."""
    with aioresponses() as mocked:
        mocked.get(
            f"{EPREL_API_BASE}/washingmachines2019?modelIdentifier=MLR+1061+W",
            payload=_envelope(WASHING_MACHINE_HIT),
        )
        async with aiohttp.ClientSession() as session:
            anchor = await fetch_anchor(session, "MLR 1061 W", "washingmachines2019", API_KEY)

    assert anchor is not None
    assert anchor["eco_energy_kwh"] == 0.648
    assert anchor["eco_water_l"] == 43.0
    # eprelRegistrationNumber is an int for this group; must still coerce to int.
    assert anchor["eprel_id"] == 345497


async def test_fetch_anchor_no_hits_returns_none() -> None:
    with aioresponses() as mocked:
        mocked.get(f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=UNKNOWN", payload=_envelope())
        async with aiohttp.ClientSession() as session:
            anchor = await fetch_anchor(session, "UNKNOWN", "dishwashers2019", API_KEY)

    assert anchor is None


async def test_fetch_anchor_http_error_raises() -> None:
    with aioresponses() as mocked:
        mocked.get(f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=SR85E802LE", status=500)
        async with aiohttp.ClientSession() as session:
            with pytest.raises(EprelError):
                await fetch_anchor(session, "SR85E802LE", "dishwashers2019", API_KEY)


async def test_fetch_anchor_missing_field_raises() -> None:
    incomplete_hit = {"modelIdentifier": "SR85E802LE", "eprelRegistrationNumber": "2310008"}
    with aioresponses() as mocked:
        mocked.get(
            f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=SR85E802LE",
            payload=_envelope(incomplete_hit),
        )
        async with aiohttp.ClientSession() as session:
            with pytest.raises(EprelError):
                await fetch_anchor(session, "SR85E802LE", "dishwashers2019", API_KEY)


async def test_sync_anchors_add_new_model(tmp_path: Path) -> None:
    anchors_path = tmp_path / "consumption_anchors.json"

    with aioresponses() as mocked:
        mocked.get(
            f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=SR85E802LE",
            payload=_envelope(DISHWASHER_HIT),
        )
        changed, not_found = await sync_anchors(
            API_KEY, anchors_path=anchors_path, add=("SR85E802LE", "dishwashers2019")
        )

    assert not_found == []
    assert "SR85E802LE" in changed
    saved = load_anchors(anchors_path)
    assert saved["SR85E802LE"]["eco_energy_kwh"] == 0.512


async def test_sync_anchors_not_found(tmp_path: Path) -> None:
    anchors_path = tmp_path / "consumption_anchors.json"

    with aioresponses() as mocked:
        mocked.get(f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=UNKNOWN", payload=_envelope())
        changed, not_found = await sync_anchors(API_KEY, anchors_path=anchors_path, add=("UNKNOWN", "dishwashers2019"))

    assert changed == {}
    assert not_found == [("UNKNOWN", "dishwashers2019")]
    assert not anchors_path.exists()


async def test_sync_anchors_refresh_all_skips_manual_entries(tmp_path: Path) -> None:
    anchors_path = tmp_path / "consumption_anchors.json"
    save_anchors(
        anchors_path,
        {
            "SR85E802LE": {
                "group": "dishwashers2019",
                "eco_energy_kwh": 0.5,
                "eco_water_l": 8.0,
                "eprel_id": 1,
                "source": "stale",
            },
            "MANUAL-MODEL": {
                "group": "manual",
                "eco_energy_kwh": 1.0,
                "eco_water_l": 10.0,
                "eprel_id": 0,
                "source": "manual",
            },
        },
    )

    with aioresponses() as mocked:
        # Only the EPREL-sourced entry should be queried; a request for the
        # manual entry would raise ConnectionError because it's unmocked.
        mocked.get(
            f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=SR85E802LE",
            payload=_envelope(DISHWASHER_HIT),
        )
        changed, not_found = await sync_anchors(API_KEY, anchors_path=anchors_path, refresh_all=True)

    assert not_found == []
    assert "SR85E802LE" in changed
    assert "MANUAL-MODEL" not in changed
    saved = load_anchors(anchors_path)
    assert saved["MANUAL-MODEL"]["source"] == "manual"
    assert saved["SR85E802LE"]["eco_energy_kwh"] == 0.512


async def test_sync_anchors_skips_unsupported_group(tmp_path: Path) -> None:
    anchors_path = tmp_path / "consumption_anchors.json"
    save_anchors(
        anchors_path,
        {
            "FRIDGE-MODEL": {
                "group": "refrigeratingappliances2019",
                "eco_energy_kwh": 1.0,
                "eco_water_l": 0.0,
                "eprel_id": 1,
                "source": "stale",
            },
        },
    )

    with aioresponses():
        # No EPREL endpoints mocked: a request would raise ConnectionError.
        changed, not_found = await sync_anchors(API_KEY, anchors_path=anchors_path, refresh_all=True)

    assert changed == {}
    assert not_found == []


async def test_sync_anchors_rate_limits_between_requests(tmp_path: Path) -> None:
    anchors_path = tmp_path / "consumption_anchors.json"
    save_anchors(
        anchors_path,
        {
            "SR85E802LE": {
                "group": "dishwashers2019",
                "eco_energy_kwh": 0.5,
                "eco_water_l": 8.0,
                "eprel_id": 1,
                "source": "stale",
            },
        },
    )

    with aioresponses() as mocked:
        mocked.get(
            f"{EPREL_API_BASE}/washingmachines2019?modelIdentifier=MLR+1061+W",
            payload=_envelope(WASHING_MACHINE_HIT),
        )
        mocked.get(
            f"{EPREL_API_BASE}/dishwashers2019?modelIdentifier=SR85E802LE",
            payload=_envelope(DISHWASHER_HIT),
        )
        with patch("scripts.eprel_sync.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            await sync_anchors(
                API_KEY, anchors_path=anchors_path, refresh_all=True, add=("MLR 1061 W", "washingmachines2019")
            )

    # Two targets (the --add model plus the one existing anchor) -> one throttle sleep.
    mock_sleep.assert_awaited_once()


def test_load_anchors_missing_file_returns_empty(tmp_path: Path) -> None:
    assert load_anchors(tmp_path / "missing.json") == {}


def test_save_anchors_sorts_keys(tmp_path: Path) -> None:
    path = tmp_path / "anchors.json"
    anchor = {"group": "manual", "eco_energy_kwh": 1.0, "eco_water_l": 1.0, "eprel_id": 0, "source": "manual"}
    save_anchors(path, {"B-MODEL": anchor, "A-MODEL": anchor})

    assert list(json.loads(path.read_text())) == ["A-MODEL", "B-MODEL"]
