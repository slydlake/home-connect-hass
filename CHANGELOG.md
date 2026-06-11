# Changelog

## [Unreleased]

### Fixed

- `consumption_anchors.py`: load `consumption_anchors.json` once at import
  time instead of lazily on first `get_anchor()` call, fixing a "blocking
  call to open() inside the event loop" warning triggered from
  `add_appliance`.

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
- `scripts/eprel_sync.py`: CLI to sync `consumption_anchors.json` with the EPREL
  API (`--refresh-all` / `--add VIB GROUP`), with group-specific field mapping
  for `dishwashers2019`/`washingmachines2019`/`washerdriers2019`, ≤5 req/s rate
  limiting, and `GITHUB_OUTPUT` integration for CI.
- `.github/workflows/update-anchors.yml`: weekly (and manually-triggerable) job
  that runs `eprel_sync.py --refresh-all` and opens a PR with updated anchors.
- `.github/workflows/add-anchor-model.yml` +
  `.github/ISSUE_TEMPLATE/new-anchor-model.yml`: issue form for requesting a new
  appliance model; a workflow resolves it via EPREL and opens a PR (or comments
  on the issue if no EPREL match is found).
