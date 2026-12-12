# Debian/Ubuntu reference SDK (aarch64-linux-gnu-*). This is not a device SDK.
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER aarch64-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER aarch64-linux-gnu-g++)
# Debian's driver knows its own multiarch layout; forcing --sysroot here
# would incorrectly relocate absolute paths in its GNU ld scripts.
set(DEVICE_AARCH64_ROOT "/usr/aarch64-linux-gnu" CACHE PATH "Reference target root")
if(NOT IS_ABSOLUTE "${DEVICE_AARCH64_ROOT}" OR NOT IS_DIRECTORY "${DEVICE_AARCH64_ROOT}")
  message(FATAL_ERROR "Install the reference cross SDK or set DEVICE_AARCH64_ROOT.")
endif()
set(CMAKE_FIND_ROOT_PATH "${DEVICE_AARCH64_ROOT}")
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
list(APPEND CMAKE_TRY_COMPILE_PLATFORM_VARIABLES DEVICE_AARCH64_ROOT)
option(DEVICE_AARCH64_QEMU "Run non-GUI target tests under qemu-aarch64" ON)
if(DEVICE_AARCH64_QEMU AND NOT CMAKE_CROSSCOMPILING_EMULATOR)
  find_program(DEVICE_QEMU qemu-aarch64 REQUIRED)
  set(CMAKE_CROSSCOMPILING_EMULATOR "${DEVICE_QEMU};-L;${DEVICE_AARCH64_ROOT}"
      CACHE STRING "Reference target test runner")
endif()
