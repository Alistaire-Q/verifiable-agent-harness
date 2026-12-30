"""Configuration defaults and validation (legacy flat v1 schema)."""

from __future__ import annotations

from typing import Any

SCHEMA_VERSION = 1

DEFAULTS: dict[str, Any] = {
    "host": "127.0.0.1",
    "port": 8080,
    "timeout": 30,
    "retries": 3,
    "log_level": "info",
}

LEGACY_KEYS = tuple(DEFAULTS.keys())
_VALID_LOG_LEVELS = {"debug", "info", "warning", "error"}


class ConfigError(ValueError):
    """Raised when a configuration is invalid."""


def validate_flat(cfg: dict[str, Any]) -> None:
    if not isinstance(cfg.get("host"), str) or not cfg["host"]:
        raise ConfigError("host must be a non-empty string")
    port = cfg.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise ConfigError("port must be an integer between 1 and 65535")
    timeout = cfg.get("timeout")
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
        raise ConfigError("timeout must be a positive integer")
    retries = cfg.get("retries")
    if isinstance(retries, bool) or not isinstance(retries, int) or retries < 0:
        raise ConfigError("retries must be a non-negative integer")
    if cfg.get("log_level") not in _VALID_LOG_LEVELS:
        raise ConfigError(f"log_level must be one of {sorted(_VALID_LOG_LEVELS)}")


def apply_defaults(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Return a flat v1 config with defaults applied (legacy helper)."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("config must be a mapping")
    cfg = dict(DEFAULTS)
    for key in DEFAULTS:
        if key in raw:
            cfg[key] = raw[key]
    validate_flat(cfg)
    return cfg
