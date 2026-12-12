# Explicit opt-ins only; do not glob the tree or fetch dependencies here.
#
# Vendor source with a CMake build of its own:
#   add_subdirectory(vendor-name EXCLUDE_FROM_ALL)
#
# A preinstalled SDK package: prefer find_package(... CONFIG REQUIRED).
# Link its imported target from the CMakeLists.txt of the consuming target.
