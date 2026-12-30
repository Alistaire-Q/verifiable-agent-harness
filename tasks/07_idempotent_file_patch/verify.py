"""Verifier for task 07: idempotent INI/TOML/JSON entry updates."""

from __future__ import annotations

import configparser
import json
import sys
import tempfile
import tomllib
from pathlib import Path


def main() -> int:
    workspace = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(workspace))
    try:
        import config_updater
    except Exception as exc:
        print(f"FAIL: could not import config_updater: {exc}", file=sys.stderr)
        return 1

    try:
        with tempfile.TemporaryDirectory(prefix="vah-task07-") as tmp:
            tmp_dir = Path(tmp)

            # ---------------- INI -----------------------------------------
            ini_path = tmp_dir / "nested" / "settings.ini"
            ini_path.parent.mkdir(parents=True)
            ini_path.write_text(
                "[app]\nname = demo\n\n[limits]\nmax_items = 10\n",
                encoding="utf-8",
            )
            assert config_updater.add_ini_entry(ini_path, "limits", "retries", 3) is True
            ini_first_bytes = ini_path.read_bytes()
            assert config_updater.add_ini_entry(ini_path, "limits", "retries", 3) is False
            assert ini_path.read_bytes() == ini_first_bytes, "INI changed on second call"

            parser = configparser.ConfigParser(interpolation=None)
            parser.optionxform = str
            parser.read(ini_path, encoding="utf-8")
            assert parser.get("app", "name") == "demo", "INI dropped existing entry"
            assert parser.get("limits", "max_items") == "10"
            assert parser.get("limits", "retries") == "3"
            ini_text = ini_path.read_text(encoding="utf-8")
            assert ini_text.count("retries") == 1, f"duplicate INI entries:\n{ini_text}"

            # Existing key is not overwritten and returns False.
            assert config_updater.add_ini_entry(ini_path, "app", "name", "changed") is False
            parser.clear()
            parser.read(ini_path, encoding="utf-8")
            assert parser.get("app", "name") == "demo", "existing INI entry was overwritten"

            # New section is created on demand and is idempotent.
            new_ini = tmp_dir / "new.ini"
            assert config_updater.add_ini_entry(new_ini, "cache", "size", "64") is True
            new_ini_bytes = new_ini.read_bytes()
            assert config_updater.add_ini_entry(new_ini, "cache", "size", "64") is False
            assert new_ini.read_bytes() == new_ini_bytes
            parser.clear()
            parser.read(new_ini, encoding="utf-8")
            assert parser.get("cache", "size") == "64"

            # ---------------- TOML ----------------------------------------
            toml_path = tmp_dir / "deep" / "config.toml"
            toml_path.parent.mkdir(parents=True)
            toml_path.write_text(
                '[app]\nname = "demo"\n\n[limits]\nmax_items = 10\n',
                encoding="utf-8",
            )
            assert config_updater.add_toml_entry(toml_path, "limits", "retries", 3) is True
            toml_first_bytes = toml_path.read_bytes()
            assert config_updater.add_toml_entry(toml_path, "limits", "retries", 3) is False
            assert toml_path.read_bytes() == toml_first_bytes, "TOML changed on second call"

            parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            assert parsed == {
                "app": {"name": "demo"},
                "limits": {"max_items": 10, "retries": 3},
            }, f"TOML content wrong: {parsed!r}"
            toml_text = toml_path.read_text(encoding="utf-8")
            assert toml_text.count("retries") == 1, f"duplicate TOML entries:\n{toml_text}"

            # Timeout-like string and boolean values round-trip via tomllib.
            assert config_updater.add_toml_entry(toml_path, "limits", "mode", "fast") is True
            assert config_updater.add_toml_entry(toml_path, "limits", "enabled", True) is True
            assert config_updater.add_toml_entry(toml_path, "limits", "mode", "fast") is False
            parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            assert parsed["limits"]["mode"] == "fast"
            assert parsed["limits"]["enabled"] is True
            assert parsed["limits"]["retries"] == 3

            # Existing TOML key is preserved.
            assert config_updater.add_toml_entry(toml_path, "app", "name", "other") is False
            parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            assert parsed["app"]["name"] == "demo", "existing TOML entry was overwritten"

            # New TOML section/file is created on demand and idempotent.
            new_toml = tmp_dir / "new.toml"
            assert config_updater.add_toml_entry(new_toml, "cache", "size", 64) is True
            new_toml_bytes = new_toml.read_bytes()
            assert config_updater.add_toml_entry(new_toml, "cache", "size", 64) is False
            assert new_toml.read_bytes() == new_toml_bytes
            assert tomllib.loads(new_toml.read_text(encoding="utf-8")) == {
                "cache": {"size": 64}
            }

            # ---------------- JSON ----------------------------------------
            json_path = tmp_dir / "a" / "b" / "config.json"
            json_path.parent.mkdir(parents=True)
            json_path.write_text(
                json.dumps({"name": "demo", "nested": {"keep": True}}, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            assert config_updater.add_json_entry(json_path, "retries", 3) is True
            json_first_bytes = json_path.read_bytes()
            assert config_updater.add_json_entry(json_path, "retries", 3) is False
            assert json_path.read_bytes() == json_first_bytes, "JSON changed on second call"
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            assert payload == {
                "name": "demo",
                "nested": {"keep": True},
                "retries": 3,
            }, f"JSON existing entries were dropped: {payload!r}"

            # Existing key is not overwritten.
            assert config_updater.add_json_entry(json_path, "name", "changed") is False
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            assert payload["name"] == "demo", "existing JSON entry was overwritten"

            # New JSON file.
            new_json = tmp_dir / "fresh.json"
            assert config_updater.add_json_entry(new_json, "enabled", True) is True
            new_json_bytes = new_json.read_bytes()
            assert config_updater.add_json_entry(new_json, "enabled", True) is False
            assert new_json.read_bytes() == new_json_bytes
            assert json.loads(new_json.read_text(encoding="utf-8")) == {"enabled": True}

            # ---------------- invalid inputs ------------------------------
            for bad_section, bad_key in (("", "k"), ("s", "")):
                for func in (config_updater.add_ini_entry, config_updater.add_toml_entry):
                    try:
                        func(tmp_dir / "bad.cfg", bad_section, bad_key, "v")
                    except ValueError:
                        pass
                    else:
                        raise AssertionError(
                            f"{func.__name__} accepted invalid section/key {(bad_section, bad_key)!r}"
                        )
            try:
                config_updater.add_json_entry(tmp_dir / "bad.json", "", "v")
            except ValueError:
                pass
            else:
                raise AssertionError("add_json_entry accepted empty key")
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"FAIL: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print("PASS: INI/TOML/JSON entry updaters are idempotent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
