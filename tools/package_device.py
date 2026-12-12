#!/usr/bin/env python3
"""Package a reviewed CMake build locally; verify integrity, not authenticity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
import devices

MANIFEST = "manifest.json"
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}\Z")
SHA = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
PATH_PART = re.compile(r"[A-Za-z0-9_.+-]+\Z")
MANIFEST_LIMIT = 1024 * 1024


def archive_path(name):
    for part in name.split("/"):
        if (not PATH_PART.fullmatch(part) or part.endswith(".") or
                re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", part.split(".")[0], re.I)):
            raise ValueError(f"unsafe archive path: {name!r}")
    return name


def register_path(names, name):
    key = archive_path(name).lower()
    if key in names:
        raise ValueError(f"duplicate archive path: {name!r}")
    names.add(key)


def reject_path_conflicts(names):
    for name in names:
        parts = name.split("/")
        if any("/".join(parts[:i]) in names for i in range(1, len(parts))):
            raise ValueError(f"conflicting archive path: {name!r}")


def metadata(device, version, version_full, git_sha):
    if not isinstance(device, str) or not devices.SLUG.fullmatch(device):
        raise ValueError("invalid device profile")
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("version must be MAJOR.MINOR.PATCH")
    if git_sha is not None:
        if not isinstance(git_sha, str) or not SHA.fullmatch(git_sha):
            raise ValueError("expected a full lowercase Git SHA")
        base = version + "+g" + git_sha[:12]
        if version_full not in (base, base + ".dirty", base + ".unknown"):
            raise ValueError("full version does not match Git SHA")
    elif version_full != version:
        raise ValueError("full version without Git must equal base version")


def cache_value(cache, key, default=None):
    values = re.findall(r"^" + key + r":[^=\n]+=([^\n]*)$", cache, re.M)
    if len(values) > 1:
        raise ValueError(f"duplicate CMake cache key: {key}")
    return values[0] if values else default


def checked_file(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"not a regular file: {path}")
    return path


def build_details(root, device, config):
    if root.is_symlink():
        raise ValueError("build directory must not be a symbolic link")
    cache = checked_file(root / "CMakeCache.txt").read_text(encoding="utf-8")
    profile = cache_value(cache, "DEVICE_PROFILE")
    if profile != device:
        raise ValueError(f"CMake build profile {profile!r} does not match {device!r}")
    configs = cache_value(cache, "CMAKE_CONFIGURATION_TYPES", "")
    default = cache_value(cache, "CMAKE_BUILD_TYPE", "")
    if configs and (not config or config not in configs.split(";")):
        raise ValueError(f"specify --config from: {configs}")
    if not configs and config is not None and config != default:
        raise ValueError(f"--config must match the single-config build type {default!r}")
    selected = config or default
    if selected and not re.fullmatch(r"[A-Za-z0-9_-]+", selected):
        raise ValueError("unsupported CMake configuration name")
    header_root = root / "generated"
    if header_root.is_symlink() or (selected and (header_root / selected).is_symlink()):
        raise ValueError("generated header directory must not be a symbolic link")
    header = checked_file(header_root / selected / "build_info.h").read_text(encoding="utf-8")

    def macro(name):
        values = re.findall(r'^#define DEVICE_TEMPLATE_' + name + r' "([^"\n]*)"$', header, re.M)
        if len(values) != 1:
            raise ValueError(f"expected DEVICE_TEMPLATE_{name}; rebuild with the current template")
        return values[0]

    if macro("PROFILE") != device:
        raise ValueError("generated header profile does not match the expected device")
    version, full, sha = macro("VERSION"), macro("VERSION_FULL"), macro("GIT_SHA") or None
    metadata(device, version, full, sha)
    bindir = archive_path(cache_value(cache, "CMAKE_INSTALL_BINDIR", "bin"))
    return selected, {"schema": 1, "device": device, "version": version,
                      "version_full": full, "git_sha": sha,
                      "entrypoint": f"{bindir}/device-template"}


def elf_options(device, machine):
    row = devices.load_catalog()["devices"].get(device, {})
    known = devices.ARCH.get(row.get("architecture"))
    if device == "linux-aarch64":
        known = devices.ARCH["aarch64"]
    elif device == "host" and sys.platform.startswith("linux"):
        known = devices.ARCH.get(platform.machine().lower())
    if known and machine and known != machine:
        raise ValueError(f"device {device} requires ELF machine {known}")
    machine = known or machine
    if not machine:
        raise ValueError(f"device {device} has no known ELF machine; specify --machine")
    flags = ["--machine", machine]
    if "max_glibc" in row:
        flags += ["--max-glibc", row["max_glibc"]]
    return flags


def stage_files(stage):
    files = []
    names = {MANIFEST}
    for folder, dirs, entries in os.walk(stage):
        for directory in dirs:
            path = Path(folder) / directory
            if not stat.S_ISDIR(path.lstat().st_mode):
                raise ValueError(f"not a regular directory: {path}")
        for entry in entries:
            path = checked_file(Path(folder) / entry)
            name = path.relative_to(stage).as_posix()
            register_path(names, name)
            files.append((name, path))
    reject_path_conflicts(names)
    return sorted(files)


def build_id(manifest):
    return f"DEVICE_BUILD_ID:{manifest['device']}:{manifest['version_full']}:{manifest['git_sha'] or ''}\0".encode("ascii")


def copy_hash(source, target=None, marker=None):
    digest = hashlib.sha256()
    size = 0
    tail, found = b"", marker is None
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        digest.update(chunk)
        size += len(chunk)
        if not found:
            joined = tail + chunk
            found = marker in joined
            tail = joined[-(len(marker) - 1):]
        if target is not None:
            target.write(chunk)
    if not found:
        raise ValueError("embedded build identity does not match package metadata; rebuild")
    return {"sha256": digest.hexdigest(), "size": size}


def zip_info(name, mode):
    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | mode) << 16
    return info


def write_archive(target, files, manifest):
    records = {}
    # Stored files avoid compression-version variability and permit streaming.
    with zipfile.ZipFile(target, "w") as archive:
        for name, path in files:
            mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
            with path.open("rb") as source, archive.open(zip_info(name, mode), "w", force_zip64=True) as out:
                records[name] = copy_hash(source, out)
        content = (json.dumps({**manifest, "files": records}, sort_keys=True,
                              separators=(",", ":")) + "\n").encode("utf-8")
        if len(content) > MANIFEST_LIMIT:
            raise ValueError("package manifest is too large")
        archive.writestr(zip_info(MANIFEST, 0o644), content)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def verify(path, device):
    with zipfile.ZipFile(checked_file(path)) as archive:
        entries = {}
        names = set()
        for info in archive.infolist():
            name = info.orig_filename
            register_path(names, name)
            if (info.create_system != 3 or not stat.S_ISREG(info.external_attr >> 16) or
                    (info.external_attr >> 16) & 0o7777 not in (0o644, 0o755) or
                    info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 1):
                raise ValueError(f"not a regular unencrypted stored ZIP entry: {name!r}")
            entries[name] = info
        reject_path_conflicts(names)
        if MANIFEST not in entries or entries[MANIFEST].file_size > MANIFEST_LIMIT:
            raise ValueError("missing or oversized manifest")
        manifest = json.loads(archive.read(entries.pop(MANIFEST)), object_pairs_hook=unique_object)
        if (not isinstance(manifest, dict) or
                set(manifest) != {"schema", "device", "version", "version_full", "git_sha", "entrypoint", "files"} or
                type(manifest["schema"]) is not int or manifest["schema"] != 1):
            raise ValueError("invalid package manifest schema")
        if manifest["device"] != device:
            raise ValueError("package device does not match expected device")
        metadata(device, manifest["version"], manifest["version_full"], manifest["git_sha"])
        entrypoint = manifest["entrypoint"]
        if not isinstance(entrypoint, str) or entrypoint not in entries:
            raise ValueError("package entrypoint is missing")
        records = manifest["files"]
        if not isinstance(records, dict) or not records or set(records) != set(entries):
            raise ValueError("package files differ from manifest")
        for name, expected in records.items():
            if (not isinstance(expected, dict) or set(expected) != {"sha256", "size"} or
                    not isinstance(expected["sha256"], str) or not HASH.fullmatch(expected["sha256"]) or
                    type(expected["size"]) is not int or expected["size"] != entries[name].file_size):
                raise ValueError(f"invalid hash or size for {name!r}")
            with archive.open(entries[name]) as source:
                if copy_hash(source, marker=build_id(manifest) if name == entrypoint else None) != expected:
                    raise ValueError(f"package contents differ from manifest: {name!r}")
    return manifest


def create(build_dir, output, device, machine, config):
    if os.path.lexists(output):
        raise FileExistsError(f"output already exists: {output}")
    selected, manifest = build_details(build_dir, device, config)
    flags = elf_options(device, machine)
    env = os.environ.copy()
    env.pop("CMAKE_INSTALL_MODE", None)
    with tempfile.TemporaryDirectory(prefix="device-package-") as scratch:
        stage = Path(scratch) / "stage"
        stage.mkdir()
        # DESTDIR also stages ordinary absolute CMake install destinations.
        # The build itself and any custom install script still must be trusted.
        env["DESTDIR"] = str(stage)
        command = ["cmake", "--install", str(build_dir.absolute()), "--prefix", "/"]
        if selected:
            command += ["--config", selected]
        subprocess.run(command, check=True, env=env)
        files = stage_files(stage)
        cli = dict(files).get(manifest["entrypoint"])
        if cli is None:
            raise ValueError("installed Linux CLI not found")
        checker = Path(__file__).with_name("check-elf.py")
        subprocess.run([sys.executable, str(checker), str(cli), *flags], check=True)
        with tempfile.TemporaryDirectory(prefix=".device-package-", dir=output.parent) as publish:
            pending = Path(publish) / "package.zip"
            write_archive(pending, files, manifest)
            verify(pending, device)
            os.link(pending, output)  # Atomic and fails if another process created output.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("create", help="stage a trusted Linux CMake build and check its CLI ABI")
    make.add_argument("--build-dir", type=Path, required=True)
    make.add_argument("--output", type=Path, required=True)
    make.add_argument("--machine", help="exact GNU readelf machine name if not known")
    make.add_argument("--config", help="CMake configuration (required for multi-config builds)")
    read = sub.add_parser("verify", help="validate manifest and every ZIP entry without extraction")
    read.add_argument("package", type=Path)
    for action in (make, read):
        action.add_argument("--device", required=True, help="expected device profile")
    args = parser.parse_args()
    try:
        if args.action == "create":
            create(args.build_dir, args.output, args.device, args.machine, args.config)
            print(f"Created {args.output}")
        else:
            info = verify(args.package, args.device)
            print(f"Verified {info['device']} {info['version_full']} ({len(info['files'])} files)")
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        parser.exit(1, f"package-device: {error}\n")


if __name__ == "__main__":
    main()
