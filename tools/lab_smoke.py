#!/usr/bin/env python3
"""Explicitly stage, run, stop in main, then remove the starter app on one lab device."""
import argparse
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
sys.dont_write_bytecode = True
from device import ROOT, debug_commands, execute, read_binary, read_config, remote_command
from device import require, ssh_args, stage_binary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=ROOT / "device.local.json")
    p.add_argument("--lab", metavar="SSH_ALIAS", required=True,
                   help="must match the configured, authorized test device")
    p.add_argument("--build", action="store_true")
    p.add_argument("--gdb", default="gdb-multiarch")
    p.add_argument("--dry-run", action="store_true", help="validate intent without SSH or building")
    a = p.parse_args()
    try:
        cfg = read_config(a.config)
        require(cfg["sshHost"] == a.lab, "--lab must exactly match sshHost.")
        require(cfg["binary"] == "device-template", "This smoke check targets only the starter CLI.")
        require(cfg["profile"] not in ("host", "linux-aarch64"), "Select a vendor device profile.")
        cfg["args"] = ["--device"]
        if a.dry_run:
            print(f"No connection: {a.lab}, {cfg['profile']}, preset {cfg['buildPreset']}.")
            return
        # Fail before any network action if the local debugger or sysroot is missing.
        execute([a.gdb, "--version"], capture_output=True)
        debug_commands(cfg, "/tmp/device-template.00000000")
        if a.build:
            execute(["cmake", "--preset", cfg["buildPreset"]])
            execute(["cmake", "--build", "--preset", cfg["buildPreset"]])
        data = read_binary(cfg, debug=True)
        directory, method, _ = stage_binary(cfg, data)
        print(f"Staged {a.lab}:{directory}/app ({method} checked).", flush=True)
        try:
            r = execute(ssh_args(cfg, remote_command(cfg, directory)), capture_output=True,
                        text=True, timeout=25)
            require(r.stdout.strip() == cfg["profile"], "Device did not report the expected profile.")
            with tempfile.TemporaryDirectory(prefix="device-lab-debug-") as d:
                path = Path(d)
                symbols = path / "symbols"
                symbols.write_bytes(data)
                gdb = path / "smoke.gdb"
                gdb.write_text("\n".join([
                    "set confirm off", "set debuginfod enabled off", "set remotetimeout 8",
                    "tbreak main", "commands", "  silent", '  printf "LAB_MAIN_REACHED\\n"',
                    "  kill", "end", *debug_commands(cfg, directory), "continue", ""
                ]), encoding="utf-8")
                r = execute([a.gdb, "-q", "-nx", "-nh", "-batch", "-x", str(gdb), str(symbols)],
                            capture_output=True, text=True, timeout=55)
                require(re.search(r"^LAB_MAIN_REACHED$", r.stdout, re.M),
                        "GDB did not stop at main on the device.")
                print("Profile and breakpoint at main passed.", flush=True)
        finally:
            quoted = shlex.quote(directory)
            execute(ssh_args(cfg, f"rm -f {quoted}/app && rmdir {quoted}"), timeout=20)
            print(f"Removed only the temporary lab deployment: {directory}.")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if getattr(error, "stderr", None):
            out = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr
            print(out.strip(), file=sys.stderr)
        p.exit(1, f"lab_smoke: {error}\n")


if __name__ == "__main__":
    main()
