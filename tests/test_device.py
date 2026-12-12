"""Local shell/argument tests; never contacts an SSH target."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

S = importlib.util.spec_from_file_location("device", Path(__file__).resolve().parents[1] / "tools/device.py")
device = importlib.util.module_from_spec(S)
sys.dont_write_bytecode = True
S.loader.exec_module(device)


class DeviceTests(unittest.TestCase):
    def write_config(self, directory, **updates):
        cfg = dict(sshHost="test-device", profile="example-armhf", buildPreset="example-armhf-debug", machine="ARM")
        cfg.update(updates)
        file = Path(directory) / "device.json"
        file.write_text(json.dumps(cfg))
        return file

    def test_validate_local_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            file = self.write_config(directory)
            self.assertEqual(device.read_config(file)["binary"], "device-template")
            for update in (dict(sshHost="-oProxyCommand"), dict(buildPreset="../outside"),
                           dict(env={"INVALID=NAME": "value"}), dict(args=["line\nbreak"]),
                           dict(gdbserver="/path;to-command")):
                with self.subTest(update=update), self.assertRaises(ValueError):
                    device.read_config(self.write_config(directory, **update))

    def test_debug_uses_one_ssh_stdio_transport_and_quoted_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = device.read_config(self.write_config(
                directory, args=["it's a value", "code; not a command"],
                env={"LD_LIBRARY_PATH": "/local path;/vendor"}))
            root = "/tmp/device-template.Ab12Cd34"
            rem = device.remote_command(cfg, root, True)
            self.assertEqual(shlex.split(rem), [
                "cd", root, "&&", "exec", "env", "LD_LIBRARY_PATH=/local path;/vendor",
                "gdbserver", "-", root + "/app", "it's a value", "code; not a command"])
            ssh = device.ssh_args(cfg, rem)
            self.assertIn("StrictHostKeyChecking=yes", ssh)
            self.assertIn("ClearAllForwardings=yes", ssh)
            self.assertEqual(ssh[-2:], ["test-device", rem])

    def test_stage_verifies_payload_and_does_not_overwrite(self):
        data = b"test binary bytes\0\r\n"
        with tempfile.TemporaryDirectory() as directory:
            cmd = device.STAGE.replace("/tmp/device-template.", directory + "/device-template.")
            cmd = cmd % (len(data), hashlib.sha256(data).hexdigest())
            results = [subprocess.run(["sh", "-c", cmd], input=data, check=True,
                                      capture_output=True) for _ in range(2)]
            destinations = [p.stdout.decode().split()[0] for p in results]
            self.assertNotEqual(*destinations)
            for location in destinations:
                app = Path(location) / "app"
                self.assertEqual(app.read_bytes(), data)
                self.assertEqual(app.stat().st_mode & 0o777, 0o700)
            result = subprocess.run(["sh", "-c", cmd], input=data[:-1], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(len(list(Path(directory).iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
