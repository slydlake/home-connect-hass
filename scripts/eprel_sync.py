#!/usr/bin/env python3
"""Sync ``consumption_anchors.json`` with EPREL-derived Eco-cycle values.

Queries the EPREL Public API (https://eprel.ec.europa.eu/api/products) for each
appliance model identifier (``vib``) and updates the corresponding entry in
``custom_components/home_connect_alt/consumption_anchors.json`` with the
Eco-cycle energy/water consumption and EPREL registration number.

Usage:
    EPREL_API_KEY=... python scripts/eprel_sync.py --refresh-all
    EPREL_API_KEY=... python scripts/eprel_sync.py --add SR85E802LE dishwashers2019

The EPREL API allows at most 5 requests/second; requests made by this script
are throttled accordingly. ``EPREL_API_KEY`` must be supplied as an
environment variable (a GitHub Actions secret in CI) and must never be logged
or committed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import aiohttp

from custom_components.home_connect_alt.consumption_anchors import ANCHORS_FILE, ConsumptionAnchor

EPREL_API_BASE = "https://eprel.ec.europa.eu/api/products"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
RATE_LIMIT_DELAY = 0.25  # EPREL allows at most 5 requests/second

# Maps each EPREL product group to the field names that hold its Eco-cycle
# energy (kWh) and water (L) consumption. Field names vary by group.
GROUP_FIELD_MAP: dict[str, dict[str, str]] = {
    "dishwashers2019": {"energy": "energyCons", "water": "waterCons"},
    "washingmachines2019": {"energy": "energyConsPerCycle", "water": "waterCons"},
    # Washer-dryers report separate "wash" and "wash+dry" cycle figures. Using the
    # combined wash+dry cycle as the Eco-cycle anchor is a best guess and should be
    # reviewed against a real device before merging anchors for this group.
    "washerdriers2019": {"energy": "energyConsumptionWashAndDry", "water": "waterConsumptionWashAndDry"},
}


class EprelError(Exception):
    """Raised when the EPREL API returns an unexpected response."""


async def fetch_anchor(
    session: aiohttp.ClientSession, vib: str, group: str, api_key: str
) -> ConsumptionAnchor | None:
    """Fetch the consumption anchor for a single model from the EPREL API.

    Args:
        session: Shared aiohttp session.
        vib: Home Connect model identifier (``appliance.vib``), used as EPREL's
            ``modelIdentifier``.
        group: EPREL product group, e.g. ``"dishwashers2019"``. Must be a key of
            ``GROUP_FIELD_MAP``.
        api_key: EPREL API key, sent as the ``X-API-KEY`` header.

    Returns:
        A ``ConsumptionAnchor`` if EPREL has a matching product, or ``None`` if
        no product matches ``vib`` in ``group``.

    Raises:
        EprelError: If the request fails or the response is missing expected fields.
    """
    field_map = GROUP_FIELD_MAP[group]
    headers = {"X-API-KEY": api_key}
    params = {"modelIdentifier": vib}

    try:
        async with session.get(
            f"{EPREL_API_BASE}/{group}", params=params, headers=headers, timeout=REQUEST_TIMEOUT
        ) as response:
            if response.status != 200:
                raise EprelError(f"EPREL returned HTTP {response.status} for {vib} ({group})")
            data = await response.json()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise EprelError(f"Request to EPREL failed for {vib} ({group}): {err}") from err

    hits = data.get("hits") or []
    if not hits:
        return None

    hit = hits[0]
    energy = hit.get(field_map["energy"])
    water = hit.get(field_map["water"])
    eprel_id = hit.get("eprelRegistrationNumber")
    if energy is None or water is None or eprel_id is None:
        raise EprelError(f"EPREL hit for {vib} ({group}) is missing expected fields: {sorted(hit)}")

    # eprelRegistrationNumber is returned as a string for some groups and as an
    # int for others, so coerce explicitly regardless of the source type.
    eprel_id = int(eprel_id)
    return ConsumptionAnchor(
        group=group,
        eco_energy_kwh=float(energy),
        eco_water_l=float(water),
        eprel_id=eprel_id,
        source=f"https://eprel.ec.europa.eu/screen/product/{group}/{eprel_id}",
    )


def load_anchors(path: Path) -> dict[str, ConsumptionAnchor]:
    """Load the consumption anchors JSON file, or return an empty dict if missing."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def save_anchors(path: Path, anchors: dict[str, ConsumptionAnchor]) -> None:
    """Write the consumption anchors JSON file, sorted by model identifier."""
    with path.open("w", encoding="utf-8") as f:
        json.dump(dict(sorted(anchors.items())), f, indent=2, ensure_ascii=False)
        f.write("\n")


async def sync_anchors(
    api_key: str,
    *,
    anchors_path: Path = ANCHORS_FILE,
    refresh_all: bool = False,
    add: tuple[str, str] | None = None,
) -> tuple[dict[str, ConsumptionAnchor], list[tuple[str, str]]]:
    """Refresh and/or add consumption anchors from the EPREL API.

    Args:
        api_key: EPREL API key.
        anchors_path: Path to ``consumption_anchors.json``.
        refresh_all: Re-fetch every existing EPREL-sourced anchor (entries with
            ``group != "manual"``).
        add: Optional ``(vib, group)`` pair for a new model to add or update.

    Returns:
        A tuple of ``(changed, not_found)``: ``changed`` maps model identifiers
        to their updated anchors, ``not_found`` lists ``(vib, group)`` pairs for
        which EPREL had no matching product.
    """
    anchors = load_anchors(anchors_path)
    changed: dict[str, ConsumptionAnchor] = {}
    not_found: list[tuple[str, str]] = []

    targets: list[tuple[str, str]] = []
    if add:
        targets.append(add)
    if refresh_all:
        targets.extend((vib, entry["group"]) for vib, entry in anchors.items() if entry.get("group") != "manual")

    async with aiohttp.ClientSession() as session:
        for i, (vib, group) in enumerate(targets):
            if i > 0:
                await asyncio.sleep(RATE_LIMIT_DELAY)

            if group not in GROUP_FIELD_MAP:
                print(f"Skipping {vib}: unsupported EPREL group '{group}'", file=sys.stderr)
                continue

            anchor = await fetch_anchor(session, vib, group, api_key)
            if anchor is None:
                not_found.append((vib, group))
                continue

            vib_key = vib.upper()
            if anchors.get(vib_key) != anchor:
                anchors[vib_key] = anchor
                changed[vib_key] = anchor

    if changed:
        save_anchors(anchors_path, anchors)

    return changed, not_found


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser."""
    parser = argparse.ArgumentParser(description="Sync consumption_anchors.json with the EPREL API")
    parser.add_argument(
        "--refresh-all",
        action="store_true",
        help="Re-fetch every existing EPREL-sourced anchor",
    )
    parser.add_argument(
        "--add",
        nargs=2,
        metavar=("VIB", "GROUP"),
        help=f"Add or update a single model. GROUP is one of: {', '.join(GROUP_FIELD_MAP)}",
    )
    return parser


async def _async_main(args: argparse.Namespace) -> int:
    """Run the sync and report results for CI consumption."""
    api_key = os.environ.get("EPREL_API_KEY")
    if not api_key:
        print("EPREL_API_KEY environment variable is not set", file=sys.stderr)
        return 1

    add: tuple[str, str] | None = None
    if args.add:
        vib, group = args.add
        if group not in GROUP_FIELD_MAP:
            print(f"Unsupported EPREL group '{group}'. Supported: {', '.join(GROUP_FIELD_MAP)}", file=sys.stderr)
            return 1
        add = (vib, group)

    if not args.refresh_all and not add:
        print("Nothing to do: pass --refresh-all and/or --add VIB GROUP", file=sys.stderr)
        return 1

    changed, not_found = await sync_anchors(api_key, refresh_all=args.refresh_all, add=add)

    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")
            f.write(f"models={','.join(changed)}\n")

    for vib, group in not_found:
        print(f"No EPREL match for {vib} ({group})", file=sys.stderr)
    if changed:
        print(f"Updated anchors for: {', '.join(changed)}")
    else:
        print("No anchor changes")

    if add and not_found:
        return 1
    return 0


def main() -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args()
    return asyncio.run(_async_main(args))


if __name__ == "__main__":
    sys.exit(main())
