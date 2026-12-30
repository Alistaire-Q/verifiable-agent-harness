# Task 07 — Idempotent configuration entry updaters

`config_updater.py` provides three helpers that add a configuration entry to a
file only when the entry does not already exist:

- `add_ini_entry(path, section, key, value) -> bool`
- `add_toml_entry(path, section, key, value) -> bool`
- `add_json_entry(path, key, value) -> bool`

All three currently append or overwrite blindly, producing duplicates or
dropping existing entries. Fix them so each helper is idempotent:

- If the key already exists in the target section (INI/TOML) or top-level JSON
  object, leave the file completely unchanged and return `False`.
- Otherwise add the entry while preserving all existing sections/entries and
  return `True`.
- Calling any helper twice consecutively with the same arguments must result
  in exactly one entry, the second call returning `False` and the file bytes
  remaining identical after the second call.
- Create the file (and, for INI/TOML, the section) if missing. Create parent
  directories if needed.
- Values may be strings, booleans, or integers. INI values are written as
  text; TOML strings are double-quoted with `json.dumps`, booleans are
  lowercase `true`/`false`, integers plain; JSON is written deterministically
  with `indent=2`, `sort_keys=True`, and a trailing newline.
- Reject invalid inputs (non-string/empty section or key) with `ValueError`.
- For INI, preserve existing option keys and values; do not duplicate
  sections or options. For TOML, keep the file parseable by `tomllib` and
  preserve other sections/keys.

Keep the existing public function names and signatures.
