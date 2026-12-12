#!/usr/bin/env python3
"""Check an ELF without executing it or loading its dependencies."""
import argparse
import os
import re
import subprocess
import sys


def readelf(tool, elf, flags):
    return subprocess.run([tool, flags, "--", elf], env={**os.environ, "LC_ALL": "C"},
                          check=True, capture_output=True, text=True).stdout


def version(s):
    parts = tuple(map(int, s.split(".")))
    return parts + (0,) * max(0, 4 - len(parts))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("elf")
    p.add_argument("--readelf", default="readelf", help="GNU readelf executable")
    p.add_argument("--machine", help="exact readelf name, e.g. ARM or AArch64")
    p.add_argument("--interpreter", help="require this exact ELF interpreter")
    p.add_argument("--float-abi", choices=("hard", "soft"), help="check ARM ELF flags")
    p.add_argument("--max-glibc", help="maximum required GLIBC version, e.g. 2.28")
    p.add_argument("--max-glibcxx", help="maximum required GLIBCXX version")
    p.add_argument("--no-rpath", action="store_true", help="reject RPATH and RUNPATH")
    a = p.parse_args()
    for limit in (a.max_glibc, a.max_glibcxx):
        if limit and not re.fullmatch(r"[0-9]+(?:\.[0-9]+){0,3}", limit):
            p.error("version limits must be dot-separated integers")
    try:
        h, prog, dyn, ver = (readelf(a.readelf, a.elf, f) for f in ("-hW", "-lW", "-dW", "-VW"))
    except (OSError, subprocess.CalledProcessError) as exc:
        print((getattr(exc, "stderr", None) or str(exc)).strip(), file=sys.stderr)
        return 1
    machines = re.findall(r"^\s*Machine:\s*(.+)$", h, re.M)
    if len(machines) != 1 or not re.search(r"^\s*Type:\s*(EXEC|DYN)\b", h, re.M):
        print("Expected one ELF executable/shared object, not an archive or object file.", file=sys.stderr)
        return 1

    machine = machines[0].strip()
    loader = re.search(r"Requesting program interpreter:\s*([^\]]+)", prog)
    interpreter = loader.group(1).strip() if loader else None
    needs = ver.partition("Version needs section")[2]
    versions = {}
    for name in ("GLIBC", "GLIBCXX", "CXXABI"):
        required = re.findall(rf"\bName:\s+{name}_([0-9]+(?:\.[0-9]+)*)\b", needs)
        versions[name] = max(required, key=version) if required else None
    dependencies = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dyn)
    rpaths = re.findall(r"\((?:RPATH|RUNPATH)\).*?\[([^\]]*)\]", dyn)
    print(f"machine={machine} interpreter={interpreter or '-'}")
    print(" ".join(f"{k}={v or '-'}" for k, v in versions.items()))
    print(f"needed={','.join(dependencies) or '-'} rpath={';'.join(rpaths) or '-'}")
    problems = []
    if a.machine and machine != a.machine:
        problems.append(f"expected machine {a.machine}, got {machine}")
    if a.interpreter and interpreter != a.interpreter:
        problems.append(f"expected interpreter {a.interpreter}, got {interpreter or '-'}")
    if a.float_abi and (machine != "ARM" or f"{a.float_abi}-float ABI" not in h):
        problems.append(f"expected explicit ARM {a.float_abi}-float ELF flags")
    for name, limit in (("GLIBC", a.max_glibc), ("GLIBCXX", a.max_glibcxx)):
        got = versions[name]
        if limit and got and version(got) > version(limit):
            problems.append(f"{name}_{got} exceeds configured maximum {name}_{limit}")
    if a.max_glibc and re.search(r"\bName:\s+GLIBC_PRIVATE\b", needs):
        problems.append("binary imports unsupported GLIBC_PRIVATE symbols")
    if a.no_rpath and rpaths:
        problems.append("unexpected RPATH/RUNPATH")
    for problem in problems:
        print(problem, file=sys.stderr)
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
