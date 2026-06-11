# Changelog

## [Unreleased]

### Added

- `consumption_anchors.json` + `consumption_anchors.py`: EPREL-derived Eco-cycle
  kWh/L anchors per appliance model (vib), used to convert
  `EnergyForecast`/`WaterForecast` percentages to absolute kWh/L.
- `sensor.py`: new `EnergyForecastEstimateSensor`/`WaterForecastEstimateSensor`
  (`device_class: energy`/`water`) that convert the `EnergyForecast`/
  `WaterForecast` percentage options into absolute kWh/L using the appliance's
  consumption anchor and the Eco-cycle forecast percentage, which is cached
  across restarts via `RestoreEntity`.
- `sensor.py`: manual per-appliance Eco-cycle anchor fallback (`eco_energy_kwh`/
  `eco_water_l` under `appliance_settings.<haId>` in the integration options)
  for models not in `consumption_anchors.json`. Logs an info hint with a link
  to the community anchor list when no anchor (EPREL or manual) is available.
