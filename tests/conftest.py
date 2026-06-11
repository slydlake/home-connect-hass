"""Shared fixtures for the home_connect_alt consumption-estimate tests."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest

import custom_components
from custom_components.home_connect_alt.common import Configuration


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom integrations from the workspace."""
    yield


@pytest.fixture(autouse=True)
def fix_custom_components_namespace() -> Generator[None]:
    """Ensure HA only scans real custom_components directories during tests."""
    workspace_custom_components = Path(__file__).resolve().parents[1] / "custom_components"
    original_path = custom_components.__path__
    custom_components.__path__ = [str(workspace_custom_components)]
    try:
        yield
    finally:
        custom_components.__path__ = original_path


@pytest.fixture(autouse=True)
def _global_configuration(hass) -> Generator[None]:
    """Provide the hass instance to Configuration.safe_haId lookups."""
    Configuration.set_global_config(hass, {})
    yield
    Configuration._global_config = None
