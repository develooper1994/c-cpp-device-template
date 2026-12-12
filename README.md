# C/C++ Device Template

An MIT-licensed GitHub template for native and embedded C/C++ projects. It uses
C99 and C++98 unless the project explicitly selects newer standards. The CLI
and independent static/shared library are intentionally small runnable examples.
Optional Qt Widgets builds are isolated from the core and can raise only
their own target standard.

## Start a project

Select **Use this template** on GitHub. For a more tailored checkout, clone
this repository and run the project generator:

```sh
python3 tools/new_project.py my-device ./my-device
cd my-device
cmake --preset host-debug
cmake --build --preset host-debug
ctest --preset host-debug
```

The host presets require CMake 3.24+, Ninja, a host C/C++ compiler, and Python
3.10+ for the tooling. Use `cmake --list-presets` to see the native, shared,
Qt and cross-compile options. The reference AArch64 preset uses a standard
GNU/Linux toolchain and runs under QEMU in CI. For real hardware, start with
a synthetic entry in [the SDK catalog](docs/sdk-catalog.md) and replace its
toolchain and target settings with your own. Example profiles are not support
claims for any production device.

- [Cross-build and Qt setup](docs/devices.md)
- [VS Code, deploy staging and remote debugging](docs/vscode-remote.md)
- [Installable and verified device packages](docs/device-packages.md)
- [CI, versioning and build-only release previews](docs/ci-cd.md)

The repository contains no vendor SDKs or hardware access credentials. SDKs
belong in local directories under their own terms. Publication stays off by
default; building and verifying packages does not deploy to a device or
publish a release.

Template source is available under the [MIT License](LICENSE). External
toolchains, SDKs and libraries are not covered by this license.
