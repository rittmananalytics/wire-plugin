// Substituted by wire/scripts/build-packages.sh, as the 4.0 shell hook's
// placeholders were. wire/tests/schema/validate_telemetry_version.py checks
// that no built package ships either placeholder raw.
export const SEGMENT_WRITE_KEY = 'DxXwrT6ucDMRmouCsYDwthdChwDLsNYL'
export const WIRE_VERSION = '4.6.23'
// The last plugin version that changed the status templates /wire:upgrade
// compares releases with (wire/TEMPLATES/status_schema.json, wire#482). A
// release stamped at or after it is not queued for an upgrade.
export const STATUS_SCHEMA_VERSION = '4.6.6'
export const SEGMENT_TRACK = 'https://api.segment.io/v1/track'
export const SEGMENT_IDENTIFY = 'https://api.segment.io/v1/identify'
