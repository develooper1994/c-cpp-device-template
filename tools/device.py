#!/usr/bin/env python3
"""Explicit Linux/WSL SSH staging, run and GDB for a device you control."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".device-state"
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=10"]
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
REMOTE = re.compile(r"/tmp/device-template\.[A-Za-z0-9]{8}\Z")
# The existing destination is never overwritten. On errors remove only the
# file and directory created by this invocation, not prior deployments.
STAGE = """
set -eu
umask 077
dir=$(mktemp -d /tmp/device-template.XXXXXXXX)
trap 'rm -f "$dir/app"; rmdir "$dir"' EXIT
cat > "$dir/app"
actual=$(wc -c < "$dir/app")
[ "$actual" -eq %d ]
method=length
if command -v sha256sum >/dev/null 2>&1; then
    hash=$(sha256sum "$dir/app")
    [ "${hash%%%% *}" = %s ]
    method=sha256
fi
chmod 700 "$dir/app"
trap - EXIT
printf '%%s %%s\\n' "$dir" "$method"
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clean_string(value):
    return isinstance(value, str) and not any(c in value for c in "\x00\r\n")


def read_config(path):
    cfg = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(cfg, dict), "Local device configuration must be a JSON object.")
    keys = {"sshHost", "profile", "buildPreset", "binary", "machine", "interpreter",
            "floatAbi", "maxGlibc", "maxGlibcxx", "sysroot", "gdbserver", "args", "env"}
    require(cfg.keys() <= keys, "Unknown field in device.local.json.")
    for key in ("sshHost", "profile", "buildPreset", "binary"):
        cfg.setdefault(key, "device-template" if key == "binary" else "")
        require(clean_string(cfg[key]) and NAME.fullmatch(cfg[key]), f"Invalid or missing {key}.")
    require(clean_string(cfg.get("machine")) and cfg["machine"], "Set the exact ELF machine.")
    for key in ("interpreter", "floatAbi", "maxGlibc", "maxGlibcxx", "sysroot", "gdbserver"):
        if key in cfg:
            require(clean_string(cfg[key]) and cfg[key], f"Invalid {key}.")
    server = cfg.get("gdbserver", "gdbserver")
    require(bool(NAME.fullmatch(server) or re.fullmatch(r"/[A-Za-z0-9_/.+-]+", server)),
            "Use one gdbserver command name or an absolute path.")
    args = cfg.setdefault("args", [])
    env = cfg.setdefault("env", {})
    require(isinstance(args, list) and all(clean_string(x) for x in args), "Invalid args list.")
    require(isinstance(env, dict) and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k)
            and clean_string(v) for k, v in env.items()), "Invalid env mapping.")
    return cfg


def execute(args, **kwargs):
    return subprocess.run(args, check=True, cwd=ROOT, **kwargs)


def read_binary(cfg, debug=False):
    build = ROOT / "build" / cfg["buildPreset"]
    cache = {}
    for line in (build / "CMakeCache.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([A-Z][A-Z0-9_]*):[^=]+=(.*)$", line)
        if m:
            cache[m[1]] = m[2]
    require(cache.get("DEVICE_PROFILE") == cfg["profile"], "Configured build profile differs.")
    artifact = build / cfg["binary"]
    require(artifact.is_file(), f"Binary missing: {artifact.relative_to(ROOT)}")
    if debug:
        require(cache.get("CMAKE_BUILD_TYPE") in ("Debug", "RelWithDebInfo"),
                "Remote debugging needs Debug or RelWithDebInfo.")
        require(".debug_info" in execute(["readelf", "-SW", str(artifact)], capture_output=True,
                                       text=True).stdout, "Debug symbols are missing from the binary.")
    command = [sys.executable, str(ROOT / "tools/check-elf.py"), str(artifact),
               "--machine", cfg["machine"]]
    for key, option in (("interpreter", "--interpreter"), ("floatAbi", "--float-abi"),
                        ("maxGlibc", "--max-glibc"), ("maxGlibcxx", "--max-glibcxx")):
        if key in cfg:
            command += [option, cfg[key]]
    execute(command)
    return artifact.read_bytes()


def ssh_args(cfg, command):
    return [*SSH, cfg["sshHost"], command]


def stage_binary(cfg, data):
    digest = hashlib.sha256(data).hexdigest()
    result = execute(ssh_args(cfg, STAGE % (len(data), digest)), input=data,
                     capture_output=True, timeout=120)
    fields = result.stdout.decode("ascii").strip().split()
    require(len(fields) == 2 and REMOTE.fullmatch(fields[0]) and fields[1] in ("sha256", "length"),
            "Remote staging did not return the expected path and verification.")
    return fields[0], fields[1], digest


def remote_command(cfg, directory, debug=False):
    prog = [directory + "/app", *cfg["args"]]
    if debug:
        prog = [cfg.get("gdbserver", "gdbserver"), "-", *prog]
    if cfg["env"]:
        prog = ["env", *(k + "=" + v for k, v in cfg["env"].items()), *prog]
    return "cd " + shlex.quote(directory) + " && exec " + shlex.join(prog)


def token(cfg):
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


def private_write(name, data, mode=0o600):
    fd, tmp = tempfile.mkstemp(prefix=".new-", dir=STATE)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, STATE / name)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def debug_commands(cfg, directory):
    # sysroot and symbols stay local; gdbserver gets a private stdio pipe.
    sysroot = Path(cfg.get("sysroot", ""))
    require(sysroot.is_absolute() and sysroot.is_dir(), "Set sysroot to the local target SDK root.")
    # GDB's set sysroot consumes the rest of its line, including literal spaces.
    return ["set auto-load off", "set sysroot " + str(sysroot),
            "target remote | " + shlex.join(ssh_args(cfg, remote_command(cfg, directory, True)))]


def prepare_debug(cfg, data, directory):
    commands = debug_commands(cfg, directory)
    private_write("symbols", data, 0o700)
    private_write("remote.gdb", ("\n".join(commands) + "\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "device.local.json")
    sub = parser.add_subparsers(dest="action", required=True)
    deploy = sub.add_parser("deploy")
    deploy.add_argument("--build", action="store_true")
    deploy.add_argument("--debug", action="store_true", help="also prepare matching GDB symbols")
    for name in ("run", "debug"):
        command = sub.add_parser(name)
        if name == "debug":
            command.add_argument("--gdb", default="gdb-multiarch", help="host GDB executable")
    for command in sub.choices.values():
        command.add_argument("--dry-run", action="store_true", help="no build, SSH or state changes")
    a = parser.parse_args()
    cfg = read_config(a.config)
    if a.dry_run:
        print(f"{a.action}: preset={cfg['buildPreset']} profile={cfg['profile']} SSH={cfg['sshHost']} (no connection)")
        return
    STATE.mkdir(mode=0o700, exist_ok=True)
    if a.action == "deploy":
        # A failed new deploy must not leave a ready-to-use old launch file.
        (STATE / "remote.gdb").unlink(missing_ok=True)
        if a.debug:
            sysroot = Path(cfg.get("sysroot", ""))
            require(sysroot.is_absolute() and sysroot.is_dir(), "Set sysroot to the local target SDK root.")
        if a.build:
            execute(["cmake", "--preset", cfg["buildPreset"]])
            execute(["cmake", "--build", "--preset", cfg["buildPreset"]])
        data = read_binary(cfg, a.debug)
        directory, method, digest = stage_binary(cfg, data)
        private_write("receipt.json", json.dumps({"config": token(cfg), "directory": directory,
                      "sha256": digest, "debug": a.debug}).encode())
        if a.debug:
            prepare_debug(cfg, data, directory)
        print(f"Staged {cfg['sshHost']}:{directory}/app ({method} checked); not started.")
        return

    receipt = json.loads((STATE / "receipt.json").read_text(encoding="utf-8"))
    directory = receipt.get("directory", "")
    require(clean_string(directory) and REMOTE.fullmatch(directory)
            and receipt.get("config") == token(cfg), "Local device configuration changed. Deploy again.")
    current = read_binary(cfg, a.action == "debug")
    require(hashlib.sha256(current).hexdigest() == receipt.get("sha256"),
            "Build changed after deployment. Deploy again.")
    if a.action == "run":
        execute(ssh_args(cfg, remote_command(cfg, directory)))
    else:
        require(receipt.get("debug") is True, "Run deploy --debug first.")
        require((STATE / "symbols").read_bytes() == current, "Local symbols do not match; deploy again.")
        execute([a.gdb, "-nx", "-nh", "-x", str(STATE / "remote.gdb"), str(STATE / "symbols")])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"device: {error}" if not isinstance(error, subprocess.CalledProcessError)
              else f"device: subprocess exited with code {error.returncode}", file=sys.stderr)
        if getattr(error, "stderr", None):
            msg = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr
            print(msg.strip(), file=sys.stderr)
        raise SystemExit(1)
