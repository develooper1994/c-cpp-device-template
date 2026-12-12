import importlib.util
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def generate(*args):
    return subprocess.run([sys.executable, str(ROOT / "tools/new_project.py"), *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


class NewProjectTests(unittest.TestCase):
    def test_archive_uses_the_resolved_commit_for_both_reads(self):
        spec = importlib.util.spec_from_file_location("new_project", ROOT / "tools/new_project.py")
        generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)
        expected = git("rev-parse", "HEAD^{commit}")
        with patch.object(generator.subprocess, "check_output",
                          wraps=subprocess.check_output) as calls:
            commit, files = generator.read_template({"VERSION"})
        self.assertEqual(commit, expected)
        self.assertEqual(files["VERSION"][0].strip(), git("show", f"{expected}:VERSION"))
        self.assertEqual([call.args[0] for call in calls.call_args_list], [
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            ["git", "ls-tree", "-r", "-z", expected],
            ["git", "archive", expected, "--", "VERSION"],
        ])

    def test_profile_and_version_and_pruning(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d, "out")
            cmd = generate("acme-sensor", out, "--device", "example-armhf", "--version", "1.2.3")
            self.assertEqual(cmd.returncode, 0, cmd.stdout + cmd.stderr)
            self.assertEqual((out / "VERSION").read_text().strip(), "1.2.3")
            origin_path = out / ".template-origin.json"
            before = origin_path.read_bytes()
            commit = git("rev-parse", "HEAD^{commit}")
            self.assertEqual(json.loads(before), {
                "schema": 1,
                "template_version": git("show", f"{commit}:VERSION"),
                "template_commit": commit,
                "project_name": "acme-sensor",
                "project_version": "1.2.3",
                "options": {"qt": False, "remote": False},
                "devices": ["example-armhf"],
            })
            for name in ("tools/package_device.py", "tests/test_package_device.py", "docs/ci-cd.md",
                         ".github/workflows/release.yml"):
                self.assertTrue((out / name).is_file(), name)
            release = (out / ".github/workflows/release.yml").read_text()
            self.assertIn("uses: ./.github/workflows/ci.yml", release)
            self.assertIn("acme-sensor-linux-aarch64.zip", release)
            self.assertNotIn("device-template", release)
            ci = (out / ".github/workflows/ci.yml").read_text()
            self.assertIn("workflow_call:", ci)
            self.assertNotIn("test_new_project.py", ci)
            self.assertNotIn("  qt:\n", ci)
            self.assertIn("project(AcmeSensor", (out / "CMakeLists.txt").read_text())
            self.assertTrue((out / "lib/core/acme_sensor/core.h").is_file())
            data = json.loads((out / "config/devices.json").read_text())
            self.assertEqual(set(data["devices"]), {"example-armhf"})
            self.assertEqual(data["devices"]["example-armhf"]["qt"], 0)
            for name in ("examples/qt/main.cpp", "tools/device.py", ".vscode/launch.json",
                         "device.local.json", ".git", "build", "tools/new_project.py"):
                self.assertFalse((out / name).exists(), name)
            self.assertNotEqual(generate("acme-sensor", out, "--version", "2.0.0").returncode, 0)
            self.assertEqual((out / "VERSION").read_text().strip(), "1.2.3")
            self.assertEqual(origin_path.read_bytes(), before)

    def test_opt_in_and_bad_configuration(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d, "out")
            cmd = generate("test-kit", out, "--no-devices", "--qt", "--remote")
            self.assertEqual(cmd.returncode, 0, cmd.stdout + cmd.stderr)
            for name in ("examples/qt/main.cpp", "tools/device.py", ".vscode/launch.json"):
                self.assertTrue((out / name).is_file(), name)
            self.assertEqual(json.loads((out / "config/devices.json").read_text())["devices"], {})
            origin = json.loads((out / ".template-origin.json").read_text())
            self.assertEqual(origin["options"], {"qt": True, "remote": True})
            self.assertEqual(origin["devices"], [])
            for extra in (("--device", "missing-profile"), ("--version", "01.1.0")):
                rejected = Path(d, "should-not-exist")
                self.assertNotEqual(generate("test-kit", rejected, *extra).returncode, 0)
                self.assertFalse(rejected.exists())


if __name__ == "__main__":
    unittest.main()
