"""Verifier for task 04: multi-file config migration."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def expected_v2(host="127.0.0.1", port=8080, timeout=30, retries=3, level="info"):
    return {
        "version": 2,
        "server": {"host": host, "port": port},
        "runtime": {"timeout": timeout, "retries": retries},
        "logging": {"level": level},
    }


def run_cli(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        stdin=subprocess.DEVNULL,
    )


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import config
        import loader
        import cli
    except Exception as exc:
        print(f"FAIL: could not import workspace modules: {exc}", file=sys.stderr)
        return 1

    script = workspace / "cli.py"
    try:
        with tempfile.TemporaryDirectory(prefix="vah-task04-") as tmp:
            tmp_dir = Path(tmp)
            v1_yaml = tmp_dir / "legacy.yaml"
            v1_yaml.write_text(
                "host: 0.0.0.0\nport: 9000\ntimeout: 7\nretries: 1\nlog_level: debug\n",
                encoding="utf-8",
            )
            v1_versioned = tmp_dir / "legacy_versioned.json"
            v1_versioned.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "host": "10.0.0.1",
                        "port": 9100,
                        "timeout": 12,
                        "retries": 4,
                        "log_level": "warning",
                        "unknown_legacy_key": "ignored",
                    }
                ),
                encoding="utf-8",
            )
            v2_partial = tmp_dir / "partial_v2.yaml"
            v2_partial.write_text(
                "version: 2\nserver:\n  host: example.local\nruntime:\n  timeout: 45\n",
                encoding="utf-8",
            )
            bad_version = tmp_dir / "bad_version.json"
            bad_version.write_text(json.dumps({"version": 3}), encoding="utf-8")
            bad_port = tmp_dir / "bad_port.json"
            bad_port.write_text(json.dumps({"version": 2, "server": {"port": 70000}}), encoding="utf-8")

            # --- legacy compatibility -------------------------------------
            assert config.apply_defaults({"timeout": 7}) == {
                "host": "127.0.0.1",
                "port": 8080,
                "timeout": 7,
                "retries": 3,
                "log_level": "info",
            }, "apply_defaults legacy flat helper changed"
            raw = loader.read_config(v1_yaml)
            assert raw == {
                "host": "0.0.0.0",
                "port": 9000,
                "timeout": 7,
                "retries": 1,
                "log_level": "debug",
            }, f"read_config changed: {raw!r}"

            # --- config.py migration API ----------------------------------
            assert config.SCHEMA_VERSION == 2, "SCHEMA_VERSION must be 2"

            legacy_input = {
                "version": 1,
                "host": "10.0.0.1",
                "port": 9100,
                "timeout": 12,
                "retries": 4,
                "log_level": "warning",
                "extra": "ignored",
            }
            snapshot = json.loads(json.dumps(legacy_input))
            migrated = config.migrate_v1_to_v2(legacy_input)
            assert migrated == expected_v2(
                host="10.0.0.1", port=9100, timeout=12, retries=4, level="warning"
            ), f"migrate_v1_to_v2 returned {migrated!r}"
            assert legacy_input == snapshot, "migrate_v1_to_v2 mutated its input"

            assert config.migrate_v1_to_v2({}) == expected_v2(), (
                "migrate_v1_to_v2 should apply defaults"
            )
            assert config.migrate_v1_to_v2({"port": 1234}) == expected_v2(port=1234)

            assert config.normalize_config({"timeout": 9}) == expected_v2(timeout=9), (
                "normalize_config should migrate unversioned v1"
            )
            assert config.normalize_config({"version": 1, "host": "h"}) == expected_v2(host="h"), (
                "normalize_config should migrate explicit v1"
            )
            normalized_partial = config.normalize_config(
                {"version": 2, "server": {"host": "example.local"}, "runtime": {"timeout": 45}}
            )
            assert normalized_partial == expected_v2(host="example.local", timeout=45), (
                f"normalize_config v2 defaults failed: {normalized_partial!r}"
            )
            normalized_partial["server"]["host"] = "mutated"
            normalized_again = loader.load_config(v2_partial)
            assert normalized_again == expected_v2(
                host="example.local", timeout=45
            ), "normalize_config returned shared state"
            normalized_again["runtime"]["timeout"] = 999
            assert loader.load_config(v2_partial) == expected_v2(
                host="example.local", timeout=45
            ), "load_config results share state between calls"

            for bad_version_value in (0, 3, "2", True):
                try:
                    config.normalize_config({"version": bad_version_value})
                except config.ConfigError:
                    pass
                else:
                    raise AssertionError(f"bad version {bad_version_value!r} was accepted")

            for bad in (
                {"version": 2, "server": {"port": 0}},
                {"version": 2, "server": {"port": True}},
                {"version": 2, "server": {"host": ""}},
                {"version": 2, "runtime": {"timeout": 0}},
                {"version": 2, "runtime": {"retries": -1}},
                {"version": 2, "logging": {"level": "verbose"}},
                {"version": 2, "server": "not-a-mapping"},
                {"version": 2, "runtime": [1, 2]},
            ):
                try:
                    config.normalize_config(bad)
                except config.ConfigError:
                    pass
                else:
                    raise AssertionError(f"invalid config accepted: {bad!r}")

            for bad in (None, [], "x", {"timeout": 0}, {"host": ""}, {"log_level": "nope"}):
                try:
                    config.migrate_v1_to_v2(bad)  # type: ignore[arg-type]
                except config.ConfigError:
                    pass
                else:
                    raise AssertionError(f"invalid v1 config accepted: {bad!r}")

            # --- loader.py ------------------------------------------------
            assert loader.load_config(v1_yaml) == expected_v2(
                host="0.0.0.0", port=9000, timeout=7, retries=1, level="debug"
            ), "load_config(v1 yaml) did not migrate"
            assert loader.load_config(v1_versioned) == expected_v2(
                host="10.0.0.1", port=9100, timeout=12, retries=4, level="warning"
            ), "load_config(v1 versioned json) did not migrate"
            assert loader.load_config(v2_partial) == expected_v2(
                host="example.local", timeout=45
            ), "load_config(partial v2) did not merge defaults"
            assert loader.load_config({"retries": 0}) == expected_v2(retries=0), (
                "load_config(dict) did not normalize"
            )
            try:
                loader.load_config(bad_version)
            except config.ConfigError:
                pass
            else:
                raise AssertionError("loader.load_config accepted unsupported version")

            # --- cli.py ----------------------------------------------------
            shown = run_cli(script, "show", "--config", str(v1_yaml))
            assert shown.returncode == 0, f"cli show failed: {shown.stderr!r}"
            shown_data = json.loads(shown.stdout)
            assert shown_data == expected_v2(
                host="0.0.0.0", port=9000, timeout=7, retries=1, level="debug"
            ), f"cli show output wrong: {shown_data!r}"
            assert "timeout" not in shown_data, "cli show still exposes flat v1 keys"

            for key, expected_value in (
                ("server.port", "9000"),
                ("runtime.timeout", "7"),
                ("logging.level", "debug"),
                ("port", "9000"),
                ("timeout", "7"),
                ("host", "0.0.0.0"),
                ("log_level", "debug"),
            ):
                got = run_cli(script, "get", "--config", str(v1_yaml), key)
                assert got.returncode == 0, f"cli get {key} failed: {got.stderr!r}"
                assert got.stdout.strip() == expected_value, (
                    f"cli get {key} returned {got.stdout!r}, expected {expected_value!r}"
                )

            got_v2 = run_cli(script, "get", "--config", str(v2_partial), "server.host")
            assert got_v2.returncode == 0 and got_v2.stdout.strip() == "example.local", (
                f"cli get on v2 file failed: {got_v2.stdout!r} {got_v2.stderr!r}"
            )

            missing = run_cli(script, "get", "--config", str(v1_yaml), "does.not.exist")
            assert missing.returncode == 2, f"missing key should exit 2, got {missing.returncode}"
            assert "error:" in missing.stderr.lower(), f"missing error message: {missing.stderr!r}"

            bad_cli = run_cli(script, "show", "--config", str(bad_version))
            assert bad_cli.returncode == 2, f"bad version should exit 2, got {bad_cli.returncode}"
            assert "error:" in bad_cli.stderr.lower()

            bad_port_cli = run_cli(script, "show", "--config", str(bad_port))
            assert bad_port_cli.returncode == 2, "invalid port should exit 2"
            assert "error:" in bad_port_cli.stderr.lower()

            # lookup helper still works for flat and nested configs.
            assert cli.lookup({"timeout": 5}, "timeout") == 5
            assert cli.lookup(expected_v2(port=4321), "port") == 4321
            assert cli.lookup(expected_v2(host="nested"), "server.host") == "nested"
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: v1/v2 config migration works across config.py, loader.py and cli.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
