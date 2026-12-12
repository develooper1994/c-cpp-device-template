#!/usr/bin/env python3
"""Create a local project from the committed template; never use the network."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
BASE = set("""
.clang-format .editorconfig .gitignore .github/workflows/ci.yml .github/workflows/release.yml
.vscode/extensions.json .vscode/settings.json
CMakeLists.txt CMakePresets.json VERSION LICENSE config/devices.json
cmake/DeviceProfiles.cmake cmake/DeviceCatalog.cmake cmake/Version.cmake cmake/VersionHeader.cmake
cmake/DeviceTemplateConfig.cmake.in cmake/build_info.h.in
cmake/toolchains/linux-aarch64.cmake cmake/toolchains/vendor-linux.cmake
app/cli.h app/cli.cpp app/main.cpp
lib/core/CMakeLists.txt lib/core/device_template/core.h lib/core/device_template/core.c lib/core/tests/core_test.c
lib/third_party/CMakeLists.txt lib/third_party/README.md
sdk.local/README.md tools/check-elf.py tools/devices.py tools/sdk_doctor.py
tools/package_device.py tests/test_package_device.py docs/device-packages.md docs/ci-cd.md
tests/cli_test.cmake tests/consumer/CMakeLists.txt docs/versioning.md docs/sdk-catalog.md
""".split())
QT = {"cmake/QtFrontend.cmake", "examples/qt/main.cpp"}
REMOTE = {".vscode/launch.json", ".vscode/tasks.json", "tools/device.py", "tests/test_device.py",
          "tools/lab_smoke.py", "docs/vscode-remote.md"}


def read_template(allowed):
    commit = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD^{commit}"],
                                     cwd=ROOT, text=True).strip()
    record = subprocess.check_output(["git", "ls-tree", "-r", "-z", commit], cwd=ROOT)
    files = []
    for item in record.decode().split("\0"):
        if not item:
            continue
        fields, path = item.split("\t", 1)
        if path in allowed:
            if fields.split()[0] not in ("100644", "100755"):
                raise ValueError(f"Non-regular template entry: {path}")
            files.append(path)
    missing = allowed - set(files)
    if missing:
        raise ValueError("Template snapshot lacks committed files: " + ", ".join(sorted(missing)))
    raw = subprocess.check_output(["git", "archive", commit, "--", *files], cwd=ROOT)
    with tarfile.open(fileobj=BytesIO(raw)) as archive:
        contents = {m.name: (archive.extractfile(m).read().decode("utf-8"), m.mode & 0o777)
                    for m in archive if m.isfile() and m.name in allowed}
    if allowed != contents.keys():
        raise ValueError("Template archive omitted committed scaffold files")
    return commit, contents


def change(files, path, transform):
    content, mode = files[path]
    files[path] = transform(content), mode


def remove_one(text, pattern, replacement=""):
    result, count = re.subn(pattern, replacement, text, flags=re.M)
    if count != 1:
        raise ValueError(f"Template feature layout changed: {pattern}")
    return result


def without_qt(cmake):
    cmake = remove_one(cmake, r'^if\(NOT DEVICE_QT STREQUAL "off"\)\n  include\(cmake/QtFrontend\.cmake\)\nendif\(\)\n',
                       'if(NOT DEVICE_QT STREQUAL "off")\n  message(FATAL_ERROR "This project was generated without Qt.")\nendif()\n')
    return remove_one(cmake, r'^    if\(TARGET device-template-qt[^\n]*\)\n(?:      [^\n]*\n)+    endif\(\)\n')


def without_qt_presets(text):
    presets = json.loads(text)
    for group in ("configurePresets", "buildPresets", "testPresets"):
        presets[group] = [p for p in presets[group] if not p["name"].startswith("host-qt")]
    return json.dumps(presets, indent=2) + "\n"


def generate(name, destination, version, devices, qt, remote):
    if not SLUG.fullmatch(name) or len(name) > 48 or name in {
        "all", "clean", "help", "install", "package", "test", "edit-cache", "rebuild-cache"
    }:
        raise ValueError("Use a non-reserved, lower-case project slug, e.g. acme-sensor.")
    if not VERSION.fullmatch(version):
        raise ValueError("Starting version must be X.Y.Z without leading zeros.")
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Destination already exists: {destination}")
    commit, files = read_template(BASE | (QT if qt else set()) | (REMOTE if remote else set()))
    template_version = files["VERSION"][0].strip()
    if not VERSION.fullmatch(template_version):
        raise ValueError("Committed template VERSION must be X.Y.Z without leading zeros.")
    catalog = json.loads(files["config/devices.json"][0])
    registered = catalog["devices"]
    selected = list(registered) if devices is None else list(dict.fromkeys(devices))
    missing = set(selected) - set(registered)
    if missing:
        raise ValueError(f"Unknown vendor devices: {', '.join(sorted(missing))}")
    catalog["devices"] = {d: registered[d] for d in selected}
    use_sdks = {d["sdk"] for d in catalog["devices"].values()}
    catalog["sdks"] = {k: v for k, v in catalog["sdks"].items() if k in use_sdks}
    if not qt:
        for d in catalog["devices"].values():
            d["qt"] = 0
        change(files, "CMakeLists.txt", without_qt)
        change(files, ".github/workflows/ci.yml", lambda s: remove_one(
            s, r'^  qt:\n(?:(?!^  [a-z][a-z0-9-]*:\s*$)[\s\S])*?(?=^  [a-z][a-z0-9-]*:\s*$)'))
        change(files, "CMakePresets.json", without_qt_presets)
    if not remote:
        change(files, ".github/workflows/ci.yml", lambda s: remove_one(
            s, r'^      - name: Check deployment helpers without SSH\n        if:[^\n]+\n        run: python3 tests/test_device\.py -v\n'))
        change(files, ".gitignore", lambda s: "\n".join(l for l in s.splitlines() if l not in {
            "/device.local.json", "/.device-state/", "!/.vscode/tasks.json", "!/.vscode/launch.json"}) + "\n")
    else:
        change(files, "docs/vscode-remote.md", lambda s: s.replace("(devices.md)", "(sdk-catalog.md)"))
    # A generated project uses the template; it is not itself a scaffold.
    change(files, ".github/workflows/ci.yml", lambda s: re.sub(
        r'^      - name: Check initial project generator\n        if:[^\n]+\n        run: python3 tests/test_new_project\.py -v\n',
        "", s, flags=re.M))
    change(files, "docs/device-packages.md", lambda s: s.replace(
        "[Cihaz ve SDK kataloğu](sdk-catalog.md).",
        "[Cihaz ve SDK kataloğu](sdk-catalog.md)."))
    files["config/devices.json"] = (json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", 0o644)
    files["VERSION"] = (version + "\n", 0o644)

    def replace(s):
        camel = "".join(part.capitalize() for part in name.split("-"))
        snake = name.replace("-", "_")
        return s.replace("DeviceTemplate", camel).replace("device-template", name).replace(
            "device_template", snake).replace("DEVICE_TEMPLATE", snake.upper())

    doc = [f"# {name}", "", "CMake 3.24+, Ninja ve bir C/C++ derleyicisi gerekir.", "",
           "```sh", "cmake --preset host-debug", "cmake --build --preset host-debug",
           "ctest --preset host-debug", "```", "", "Sürüm kaynağı: `VERSION`.",
           "[Sürümleme](docs/versioning.md) · [Cihaz ve SDK kataloğu](docs/sdk-catalog.md) · [CI/CD](docs/ci-cd.md)",
           "", "Ana uygulama: `app/`. Kendi kütüphanelerin: `lib/<ad>/`. Dış kaynak: `lib/third_party/`."]
    if qt:
        doc += ["", "Masaüstünde Qt için `host-qt5` veya `host-qt6` preset'ini kullan."]
    if remote:
        doc += ["", "[VS Code ve uzak debug](docs/vscode-remote.md)."]
    files["README.md"] = ("\n".join(doc) + "\n", 0o644)
    origin = {
        "schema": 1,
        "template_version": template_version,
        "template_commit": commit,
        "project_name": name,
        "project_version": version,
        "options": {"qt": qt, "remote": remote},
        "devices": selected,
    }
    with tempfile.TemporaryDirectory(prefix=".scaffold-", dir=destination.parent) as tmp:
        base = Path(tmp)
        for filename, (payload, mode) in files.items():
            out = base / replace(filename)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(replace(payload), encoding="utf-8")
            out.chmod(mode)
        (base / ".template-origin.json").write_text(json.dumps(origin, indent=2) + "\n", encoding="utf-8")
        subprocess.run([sys.executable, "tools/devices.py", "sync"], cwd=base, check=True)
        destination.mkdir(mode=0o700, exist_ok=False)
        try:
            for path in base.iterdir():
                shutil.move(str(path), str(destination / path.name))
        except BaseException:
            shutil.rmtree(destination)
            raise
    print(f"Created {destination}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("destination", type=Path)
    p.add_argument("--version", default="0.1.0")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--device", action="append", help="Repeat for each vendor profile; default: all")
    group.add_argument("--no-devices", action="store_true", help="Keep only open reference targets")
    p.add_argument("--qt", action="store_true")
    p.add_argument("--remote", action="store_true")
    a = p.parse_args()
    try:
        generate(a.name, a.destination, a.version, [] if a.no_devices else a.device, a.qt, a.remote)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        p.exit(1, f"new_project: {e}\n")


if __name__ == "__main__":
    main()
