# Third-party libraries

The template starts with no bundled dependency. Keep first-party
libraries in `lib/<name>/`, and vendored source in
`lib/third_party/<name>/`. Each should retain its own build documentation.
For vendored source, record the upstream URL, exact tag/commit,
license/notices and any local patches. Keep generated binaries, user
credentials, toolchains and licensed device SDKs outside this tree.

Register a vendor directory explicitly in this folder's CMakeLists.txt:

```cmake
add_subdirectory(vendor-name EXCLUDE_FROM_ALL)
```

Link the actual target in the CMakeLists.txt of the caller, e.g.
`target_link_libraries(device_core PRIVATE Vendor::Codec)`. Do not share
compiler flags, include paths or defines globally with an upstream
library. Ideally its headers and source remain untouched so updating
the pinned version remains reviewable.

For dependencies already installed in a target SDK, prefer
`find_package(Vendor CONFIG REQUIRED)` + its imported target, without
copying them into this repo. Test native and cross builds separately.
This template neither downloads new dependencies during configuration
nor makes unreviewed subdirectories part of the build.
