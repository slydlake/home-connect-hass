"""Lookup of EPREL-derived Eco-cycle consumption anchors by appliance model (vib).

The anchor values (kWh/L consumed during the appliance's Eco reference cycle)
are used to convert the Home Connect API's percentage-based
``EnergyForecast``/``WaterForecast`` options into absolute kWh/L estimates:

    kWh = energyforecast% / 100 * (eco_energy_kwh / (eco_energy_pct / 100))
    L   = waterforecast%  / 100 * (eco_water_l   / (eco_water_pct  / 100))

``eco_energy_pct``/``eco_water_pct`` are the forecast percentages observed
while the Eco program is selected, cached separately per config entry.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TypedDict

_LOGGER = logging.getLogger(__name__)

ANCHORS_FILE = Path(__file__).parent / "consumption_anchors.json"

# Where users can find/share EPREL Eco-cycle anchor values for models that
# aren't in consumption_anchors.json yet.
ANCHOR_CONTRIBUTION_URL = "https://github.com/ekutner/home-connect-hass/discussions/451"


class ConsumptionAnchor(TypedDict):
    """A single model's EPREL-derived Eco-cycle consumption anchor."""

    group: str
    eco_energy_kwh: float
    eco_water_l: float
    eprel_id: int
    source: str


_anchors_cache: dict[str, ConsumptionAnchor] | None = None


def _load_anchors() -> dict[str, ConsumptionAnchor]:
    """Load and cache the bundled consumption_anchors.json."""
    global _anchors_cache
    if _anchors_cache is None:
        try:
            with ANCHORS_FILE.open(encoding="utf-8") as f:
                _anchors_cache = json.load(f)
        except (OSError, json.JSONDecodeError) as ex:
            _LOGGER.warning("Failed to load consumption_anchors.json: %s", ex)
            _anchors_cache = {}
    return _anchors_cache


def get_anchor(vib: str | None) -> ConsumptionAnchor | None:
    """Return the consumption anchor for a Home Connect model identifier (vib).

    Args:
        vib: The appliance's model identifier (``appliance.vib``), e.g.
            ``"SR85E802LE"``. Matching is case-insensitive.

    Returns:
        The matching ``ConsumptionAnchor``, or ``None`` if the model is not
        in the anchor list.
    """
    if not vib:
        return None
    return _load_anchors().get(vib.upper())
