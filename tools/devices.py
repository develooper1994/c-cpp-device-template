#!/usr/bin/env python3
"""Maintain device/SDK catalog and regenerate only its vendor CMake presets."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "config/devices.json"
PRESETS = ROOT / "CMakePresets.json"
KEY = "template.local/catalog"
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z")
ARCH = {"arm": "ARM", "aarch64": "AArch64", "x86_64": "Advanced Micro Devices X86-64",
        "riscv64": "RISC-V"}
VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){1,3}\Z")


def validate(catalog):
    if set(catalog) != {"schema", "sdks", "devices"} or catalog["schema"] != 1:
        raise ValueError("Expected a schema 1 devices catalog.")
    prefixes = set()
    for sdk, row in catalog["sdks"].items():
        p = row.get("env_prefix", "")
        if (not SLUG.fullmatch(sdk) or set(row) != {"env_prefix", "label"}
                or not row["label"] or not re.fullmatch(r"SDK_[A-Z0-9_]+", p) or p in prefixes):
            raise ValueError(f"Invalid or duplicate SDK configuration: {sdk}.")
        prefixes.add(p)
    for device, row in catalog["devices"].items():
        if (not SLUG.fullmatch(device) or device in {"host", "linux-aarch64", "vendor-linux"}
                or device.endswith("-debug") or row.get("sdk") not in catalog["sdks"]
                or type(row.get("qt")) is not int or row["qt"] not in {0, 4, 5, 6}
                or not set(row) <= {"sdk", "qt", "architecture", "max_glibc"}
                or ("architecture" in row and row["architecture"] not in ARCH)
                or ("max_glibc" in row and not VERSION.fullmatch(row["max_glibc"]))):
            raise ValueError(f"Invalid device configuration: {device}.")


def load_catalog():
    c = json.loads(CATALOG.read_text(encoding="utf-8"))
    validate(c)
    return c


def encoded(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def save(path, content):
    if path.read_text(encoding="utf-8") == content:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                     prefix=".devices-", delete=False, newline="\n") as out:
        pending = Path(out.name)
        out.write(content)
    try:
        pending.chmod(path.stat().st_mode & 0o777)
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def render(catalog, original):
    p = json.loads(original)
    for section in ("configurePresets", "buildPresets"):
        p[section] = [x for x in p[section] if not x.get("vendor", {}).get(KEY, {}).get("generated")]
    tracked = {x["name"] for x in p["configurePresets"] + p["buildPresets"]}
    for device in catalog["devices"]:
        for name in (device, device + "-debug"):
            if name in tracked:
                raise ValueError(f"Catalog profile '{name}' conflicts with an existing preset.")
            tracked.add(name)
            config = {"name": name, "inherits": "vendor-linux" if name == device else device}
            config["cacheVariables"] = ({"DEVICE_PROFILE": device} if name == device else
                                        {"CMAKE_BUILD_TYPE": "Debug", "BUILD_TESTING": True})
            mark = {"vendor": {KEY: {"generated": True}}}
            p["configurePresets"].append({**config, **mark})
            p["buildPresets"].append({"name": name, "configurePreset": name, **mark})
    return encoded(p)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    s = cli.add_subparsers(dest="action", required=True)
    s.add_parser("list")
    s.add_parser("sync").add_argument("--check", action="store_true")
    sdk = s.add_parser("add-sdk")
    sdk.add_argument("name")
    sdk.add_argument("--env-prefix")
    sdk.add_argument("--label")
    dev = s.add_parser("add-device")
    dev.add_argument("name")
    dev.add_argument("--sdk", required=True)
    dev.add_argument("--qt", type=int, choices=(0, 4, 5, 6), default=0)
    dev.add_argument("--architecture", choices=ARCH)
    dev.add_argument("--max-glibc")
    a = cli.parse_args()
    try:
        cat = load_catalog()
        if a.action == "list":
            for name, profile in cat["devices"].items():
                info = cat["sdks"][profile["sdk"]]
                print(f"{name:14} {info['env_prefix']}_TOOLCHAIN   Qt={profile['qt'] or 'off'}")
            return
        if a.action == "add-sdk":
            if a.name in cat["sdks"]:
                raise ValueError("SDK already exists.")
            cat["sdks"][a.name] = {"label": a.label or a.name, "env_prefix": a.env_prefix or
                                 "SDK_" + a.name.upper().replace("-", "_")}
        if a.action == "add-device":
            if a.name in cat["devices"]:
                raise ValueError("Device already exists.")
            row = {"sdk": a.sdk, "qt": a.qt}
            if a.architecture:
                row["architecture"] = a.architecture
            if a.max_glibc:
                row["max_glibc"] = a.max_glibc
            cat["devices"][a.name] = row
        validate(cat)
        old = PRESETS.read_text(encoding="utf-8")
        new = render(cat, old)
        if a.action == "sync" and a.check:
            if new != old:
                raise ValueError("Presets are out of sync. Run python3 tools/devices.py sync.")
        else:
            if a.action != "sync":
                save(CATALOG, encoded(cat))
            save(PRESETS, new)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        cli.exit(1, f"devices: {error}\n")


if __name__ == "__main__":
    main()
