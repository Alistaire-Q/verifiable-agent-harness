# Task 04 — Migrate the configuration schema across three files

The project has three cooperating modules in `workspace/`:

- `config.py` holds defaults, validation, and `ConfigError`.
- `loader.py` reads YAML/JSON configuration files (or mappings).
- `cli.py` exposes `show --config PATH` and `get --config PATH KEY`.

Today everything uses the flat **v1** schema with top-level keys `host`, `port`,
`timeout`, `retries`, and `log_level`. Migrate the system to the nested **v2**
schema below without breaking the public legacy helpers or CLI behavior.

## Target v2 schema

```json
{
  "version": 2,
  "server": {"host": "127.0.0.1", "port": 8080},
  "runtime": {"timeout": 30, "retries": 3},
  "logging": {"level": "info"}
}
```

## Required behavior

### `config.py`

- Keep `DEFAULTS` (flat v1 defaults), `LEGACY_KEYS`, `ConfigError`,
  `apply_defaults(raw)` and `validate_flat(cfg)` working exactly as before for
  flat v1 inputs. `apply_defaults` must keep returning the flat v1 dictionary.
- Set `SCHEMA_VERSION = 2`.
- Add `migrate_v1_to_v2(raw)`:
  - accepts a flat v1 mapping (with or without `"version": 1`) and returns a
    complete, fresh v2 dictionary with defaults applied;
  - ignores unknown legacy keys;
  - validates all values (same rules as v1: valid host, integer port 1..65535,
    positive integer timeout, non-negative integer retries, known log level);
  - does not mutate the input; raises `ConfigError` for non-mappings or invalid
    values.
- Add `normalize_config(raw)`:
  - non-mapping input raises `ConfigError`;
  - no `"version"` key or `"version": 1` migrates as v1;
  - `"version": 2` validates the nested structure and fills any missing
    sections/keys from v2 defaults, returning a fresh dictionary;
  - any other version raises `ConfigError`;
  - nested sections must be mappings and values must pass the same validation
    rules.

### `loader.py`

- Keep `read_config(source)` unchanged (raw mapping from a mapping or YAML file;
  empty file becomes `{}`; a non-mapping root is an error).
- Change `load_config(source)` to return `normalize_config(read_config(source))`
  (a v2 dictionary) for mappings and files.

### `cli.py`

- `show --config PATH` prints the normalized v2 configuration as sorted,
  indented JSON and exits 0.
- `get --config PATH KEY` prints a scalar value (or compact sorted JSON for
  dict/list values) and exits 0. `KEY` supports:
  - dotted v2 paths such as `server.port`, `runtime.timeout`, `logging.level`;
  - legacy flat aliases `host`, `port`, `timeout`, `retries`, `log_level`;
  - missing keys print an `error: ...` message to stderr and exit 2.
- Invalid configuration files print `error: ...` to stderr and exit 2.
- Keep the `lookup(cfg, key)` helper working for both flat and nested configs.
