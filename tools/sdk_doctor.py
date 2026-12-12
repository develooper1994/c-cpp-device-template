#!/usr/bin/env python3
"""Check a local SDK in a temporary build directory. Never connect to a device."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile
sys.dont_write_bytecode = True
from devices import ARCH, ROOT, load_catalog


def execute(args, **kwargs):
    return subprocess.run(args, check=True, cwd=ROOT, timeout=180, **kwargs)


def cache_values(build):
    entries = {}
    for line in (build / "CMakeCache.txt").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z][A-Za-z0-9_]*):[^=]+=(.*)$", line)
        if match:
            entries[match[1]] = match[2]
    return entries


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("preset", help="CMake configure preset, including personal presets")
    p.add_argument("--configure-only", action="store_true", help="skip linked ELF and glibc checks")
    p.add_argument("--max-glibc", help="override expected device glibc maximum")
    p.add_argument("-D", dest="defs", action="append", default=[], metavar="NAME=VALUE",
                   help="extra CMake cache option; repeat as needed")
    a = p.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="device-sdk-check-") as d:
            path = Path(d)
            execute(["cmake", "--preset", a.preset, "-B", d, *("-D" + item for item in a.defs)])
            c = cache_values(path)
            profile = c.get("DEVICE_PROFILE", "host")
            row = load_catalog()["devices"].get(profile, {})
            print(f"Profile={profile}, Qt={c.get('DEVICE_QT', 'off')}", flush=True)
            for key in ("CMAKE_C_COMPILER", "CMAKE_CXX_COMPILER", "DEVICE_VENDOR_TOOLCHAIN",
                        "DEVICE_TARGET_ROOT", "CMAKE_SYSROOT", "QT_QMAKE_EXECUTABLE", "QT_HOST_PATH"):
                if c.get(key):
                    print(f"{key}={c[key]}", flush=True)
            for language in ("C", "CXX"):
                for f in path.glob(f"CMakeFiles/*/CMake{language}Compiler.cmake"):
                    m = re.search(r'set\(CMAKE_' + language + r'_COMPILER "([^"]*)"\)', f.read_text())
                    if m and not c.get(f"CMAKE_{language}_COMPILER"):
                        print(f"CMAKE_{language}_COMPILER={m[1]}", flush=True)
            if a.configure_only:
                print("Configure passed. Binary and ABI were not checked.")
                return
            qt = c.get("DEVICE_QT", "off") != "off"
            targets = ["device-template"] + (["device-template-qt"] if qt else [])
            execute(["cmake", "--build", d, "--config", "Debug", "--target", *targets])
            expect_arch = "aarch64" if profile == "linux-aarch64" else row.get("architecture")
            max_glibc = a.max_glibc or row.get("max_glibc")
            if profile == "host" and sys.platform != "linux":
                print("Native build passed. ELF checks are Linux-only.")
                return
            for target in targets:
                candidate = path / target
                if not candidate.is_file():
                    candidate = path / "Debug" / target
                cmd = [sys.executable, str(ROOT / "tools/check-elf.py"), str(candidate)]
                if expect_arch:
                    cmd += ["--machine", ARCH[expect_arch]]
                if max_glibc:
                    cmd += ["--max-glibc", max_glibc]
                execute(cmd)
            if not expect_arch and profile != "host":
                print("No expected machine is set: ELF machine was reported, not compared.")
            if not max_glibc:
                print("No device glibc maximum is set: GLIBC imports were reported, not compared.")
            print("Local SDK and build checks passed. Nothing was run on a device.")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        p.exit(1, f"sdk_doctor: {error}\n")


if __name__ == "__main__":
    main()
