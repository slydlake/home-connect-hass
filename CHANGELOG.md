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
