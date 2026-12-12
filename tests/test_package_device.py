import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.dont_write_bytecode = True
import package_device as package

SHA = "123456789abc" * 3 + "1234"
EXPECTED = {"schema": 1, "device": "example-armhf", "version": "1.2.3",
            "version_full": "1.2.3+g" + SHA[:12], "git_sha": SHA}


class PackageTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.build = self.root / "build"
        self.header = self.build / "generated/Release/build_info.h"
        self.header.parent.mkdir(parents=True)
        self.cache = self.build / "CMakeCache.txt"
        self.cache.write_text("DEVICE_PROFILE:STRING=example-armhf\nCMAKE_BUILD_TYPE:STRING=Release\n")
        self.header.write_text("".join(
            f'#define DEVICE_TEMPLATE_{macro} "{EXPECTED[key]}"\n'
            for macro, key in (("PROFILE", "device"), ("VERSION", "version"),
                               ("VERSION_FULL", "version_full"), ("GIT_SHA", "git_sha"))
        ))
        self.output = self.root / "out.zip"
        self.payload = self.root / "payload"
        self.payload.write_bytes(b"test fixture data" + package.build_id(EXPECTED))

    def stub_runner(self, args, **kwargs):
        if args[0] == "cmake":
            stage = Path(kwargs["env"]["DESTDIR"])
            cli = stage / "bin/device-template"
            cli.parent.mkdir()
            cli.write_bytes(self.payload.read_bytes())
            cli.chmod(0o755)
            self.assertEqual(args[args.index("--prefix") + 1], "/")
        else:
            self.assertEqual(args[-4:], ["--machine", "ARM", "--max-glibc", "2.28"])

    def test_create_round_trip_and_no_overwrite(self):
        with patch.object(package.subprocess, "run", side_effect=self.stub_runner) as run:
            package.create(self.build, self.output, "example-armhf", None, None)
            other = self.root / "other.zip"
            package.create(self.build, other, "example-armhf", None, "Release")
            package_bytes = self.output.read_bytes()
            self.assertEqual(package_bytes, other.read_bytes())
            with self.assertRaises(FileExistsError):
                package.create(self.build, self.output, "example-armhf", None, None)
            self.assertEqual(self.output.read_bytes(), package_bytes)
            self.assertEqual(run.call_count, 4)
        info = package.verify(self.output, "example-armhf")
        self.assertEqual({k: info[k] for k in EXPECTED}, EXPECTED)
        self.assertIn("bin/device-template", info["files"])
        with self.assertRaisesRegex(ValueError, "device"):
            package.verify(self.output, "host")

    def test_stale_binary_identity_cannot_be_published(self):
        self.payload.write_bytes(b"stale fixture binary")
        with patch.object(package.subprocess, "run", side_effect=self.stub_runner):
            with self.assertRaisesRegex(ValueError, "embedded build identity"):
                package.create(self.build, self.output, "example-armhf", None, None)
        self.assertFalse(self.output.exists())

    def test_build_profile_and_missing_git_macro(self):
        with self.assertRaisesRegex(ValueError, "CMake build profile"):
            package.build_details(self.build, "example-arm-qt4", None)
        original = self.header.read_text()
        self.header.write_text(original.replace('"example-armhf"', '"example-arm-qt4"'))
        with self.assertRaisesRegex(ValueError, "header profile"):
            package.build_details(self.build, "example-armhf", None)
        self.header.write_text(original.split("#define DEVICE_TEMPLATE_GIT_SHA")[0])
        with self.assertRaisesRegex(ValueError, "GIT_SHA"):
            package.build_details(self.build, "example-armhf", None)

    def test_multi_config_requires_explicit_matching_selection(self):
        with self.cache.open("a") as stream:
            stream.write("CMAKE_CONFIGURATION_TYPES:STRING=Release;Debug\n")
        with self.assertRaisesRegex(ValueError, "specify --config"):
            package.build_details(self.build, "example-armhf", None)
        self.assertEqual(package.build_details(self.build, "example-armhf", "Release")[0], "Release")

    def test_no_git_build_and_sha_consistency(self):
        self.header.write_text(self.header.read_text().replace(SHA, "").replace("+g" + SHA[:12], ""))
        self.assertIsNone(package.build_details(self.build, "example-armhf", None)[1]["git_sha"])
        with self.assertRaisesRegex(ValueError, "does not match"):
            package.metadata("example-armhf", "1.2.3", "1.2.3+g0123456789ab", SHA)

    def test_abi_failure_does_not_leave_output(self):
        def fail(args, **kwargs):
            if args[0] == "cmake":
                self.stub_runner(args, **kwargs)
            else:
                raise subprocess.CalledProcessError(1, args)

        with patch.object(package.subprocess, "run", side_effect=fail):
            with self.assertRaises(subprocess.CalledProcessError):
                package.create(self.build, self.output, "example-armhf", None, None)
        self.assertFalse(self.output.exists())
        with self.assertRaisesRegex(ValueError, "requires ELF machine"):
            package.elf_options("example-armhf", "AArch64")

    def test_staged_symlink(self):
        stage = self.root / "stage"
        stage.mkdir()
        try:
            (stage / "linked").symlink_to(self.payload)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        with self.assertRaisesRegex(ValueError, "not a regular file"):
            package.stage_files(stage)

    def test_tampered_file_bytes_or_size(self):
        package.write_archive(self.output, [("payload", self.payload)], {**EXPECTED, "entrypoint": "payload"})
        with zipfile.ZipFile(self.output) as archive:
            manifest = archive.read("manifest.json")
        for data, error in [(b"x" * self.payload.stat().st_size, "identity"), (b"x", "size")]:
            with self.subTest(data=data), zipfile.ZipFile(self.output, "w") as archive:
                archive.writestr(package.zip_info("manifest.json", 0o644), manifest)
                archive.writestr(package.zip_info("payload", 0o644), data)
            with self.assertRaisesRegex(ValueError, error):
                package.verify(self.output, "example-armhf")

    def test_reject_invalid_archive_entries(self):
        for name, mode, error in (
            ("../outside", stat.S_IFREG, "unsafe"),
            ("dir\\payload", stat.S_IFREG, "unsafe"),
            ("Z:payload", stat.S_IFREG, "unsafe"),
            ("linked", stat.S_IFLNK, "not a regular"),
            ("PAYLOAD", stat.S_IFREG, "duplicate"),
            ("payload", stat.S_IFREG, "duplicate"),
            ("payload/nested", stat.S_IFREG, "conflicting"),
            ("extra", stat.S_IFREG, "differ from manifest"),
        ):
            with self.subTest(name=name):
                package.write_archive(self.output, [("payload", self.payload)], {**EXPECTED, "entrypoint": "payload"})
                with warnings.catch_warnings(), zipfile.ZipFile(self.output, "a") as archive:
                    warnings.simplefilter("ignore", UserWarning)
                    info = package.zip_info(name, 0o644)
                    info.external_attr = (mode | 0o644) << 16
                    archive.writestr(info, b"extra")
                with self.assertRaisesRegex(ValueError, error):
                    package.verify(self.output, "example-armhf")

    def test_reject_duplicate_json_keys_and_unlisted_manifest(self):
        for manifest, error in (('{"device":"example-armhf","device":"example-armhf"}', "duplicate JSON"),
                                (json.dumps(EXPECTED), "manifest schema")):
            with zipfile.ZipFile(self.output, "w") as archive:
                archive.writestr(package.zip_info("manifest.json", 0o644), manifest)
            with self.assertRaisesRegex(ValueError, error):
                package.verify(self.output, "example-armhf")


if __name__ == "__main__":
    unittest.main()
