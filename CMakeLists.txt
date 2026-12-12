cmake_minimum_required(VERSION 3.24)
include(cmake/Version.cmake)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/VERSION")
device_read_version("${CMAKE_CURRENT_SOURCE_DIR}/VERSION" DEVICE_BASE_VERSION)
project(DeviceTemplate VERSION "${DEVICE_BASE_VERSION}" LANGUAGES C CXX)
include(GNUInstallDirs)
include(CTest)
include(CMakePackageConfigHelpers)

set(CMAKE_C_STANDARD 99 CACHE STRING "Default C standard (override in a user preset)")
set(CMAKE_CXX_STANDARD 98 CACHE STRING "Default C++ standard (override in a user preset)")

set(DEVICE_PROFILE "host" CACHE STRING "Build target identity")
set(DEVICE_QT "off" CACHE STRING "Qt Widgets frontend: off, 4, 5 or 6")
set_property(CACHE DEVICE_QT PROPERTY STRINGS off 4 5 6)
include(cmake/DeviceProfiles.cmake)
device_check_profile()
option(DEVICE_STRICT "Treat warnings in template targets as errors" ON)
option(DEVICE_SANITIZERS "Enable ASan + UBSan for native GCC/Clang" OFF)
if(DEVICE_SANITIZERS AND (CMAKE_CROSSCOMPILING OR NOT CMAKE_C_COMPILER_ID MATCHES "^(GNU|Clang)$"
                         OR NOT CMAKE_CXX_COMPILER_ID MATCHES "^(GNU|Clang)$"))
  message(FATAL_ERROR "DEVICE_SANITIZERS is for native GCC/Clang only.")
endif()

function(device_defaults target)
  set_target_properties(${target} PROPERTIES
    C_STANDARD_REQUIRED YES C_EXTENSIONS NO
    CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS NO)
  if(MSVC)
    target_compile_options(${target} PRIVATE /W4)
    if(DEVICE_STRICT)
      target_compile_options(${target} PRIVATE /WX)
    endif()
  elseif(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(${target} PRIVATE -Wall -Wextra -pedantic)
    if(DEVICE_STRICT)
      target_compile_options(${target} PRIVATE -Werror)
    endif()
  endif()
  if(DEVICE_SANITIZERS)
    if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
      # Avoid Linux ASan shadow-map/PIE collisions in native CI. Not release flags.
      target_compile_options(${target} PRIVATE -fno-pie)
      target_link_options(${target} PRIVATE -no-pie)
    endif()
    target_compile_options(${target} PRIVATE -fsanitize=address,undefined -fno-omit-frame-pointer)
    target_link_options(${target} PRIVATE -fsanitize=address,undefined)
  endif()
endfunction()

find_package(Git QUIET)
set(DEVICE_RELEASE_TAG "" CACHE STRING "Optionally verify a vMAJOR.MINOR.PATCH release tag")
set(device_build_header_dir "${CMAKE_CURRENT_BINARY_DIR}/generated/$<CONFIG>")
set(device_build_header "${device_build_header_dir}/build_info.h")
add_custom_target(device_version_header
  COMMAND "${CMAKE_COMMAND}"
    "-DSOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}"
    "-DOUTPUT_HEADER=${device_build_header}"
    "-DDEVICE_PROFILE=${DEVICE_PROFILE}"
    "-DBASE_VERSION=${PROJECT_VERSION}"
    "-DGIT_EXECUTABLE=${GIT_EXECUTABLE}"
    "-DRELEASE_TAG=${DEVICE_RELEASE_TAG}"
    -P "${CMAKE_CURRENT_SOURCE_DIR}/cmake/VersionHeader.cmake"
  BYPRODUCTS "${device_build_header}"
  VERBATIM)
set(DEVICE_CORE_PROFILE "${DEVICE_PROFILE}")
set(DEVICE_CORE_VERSION "${PROJECT_VERSION}")
add_subdirectory(lib/third_party EXCLUDE_FROM_ALL)
add_subdirectory(lib/core)

function(device_install_runtime_path target)
  get_target_property(linkage device_core TYPE)
  if(UNIX AND linkage STREQUAL "SHARED_LIBRARY")
    file(RELATIVE_PATH lib_from_bin "${CMAKE_INSTALL_FULL_BINDIR}" "${CMAKE_INSTALL_FULL_LIBDIR}")
    if(APPLE)
      set(origin "@loader_path")
    else()
      set(origin "\$ORIGIN")
    endif()
    set_target_properties(${target} PROPERTIES INSTALL_RPATH "${origin}/${lib_from_bin}")
  endif()
endfunction()

add_executable(device-template app/main.cpp app/cli.cpp)
add_dependencies(device-template device_version_header)
target_include_directories(device-template PRIVATE "${device_build_header_dir}")
device_defaults(device-template)
target_link_libraries(device-template PRIVATE DeviceTemplate::core)
device_install_runtime_path(device-template)

if(NOT DEVICE_QT STREQUAL "off")
  include(cmake/QtFrontend.cmake)
endif()

if(BUILD_TESTING)
  if(NOT CMAKE_CROSSCOMPILING OR CMAKE_CROSSCOMPILING_EMULATOR)
    foreach(case IN ITEMS device version rejects-unknown)
      add_test(NAME "cli.${case}" COMMAND "${CMAKE_COMMAND}"
        "-DEXECUTABLE=$<TARGET_FILE:device-template>"
        "-DEMULATOR=${CMAKE_CROSSCOMPILING_EMULATOR}"
        "-DCASE=${case}" "-DPROFILE=${DEVICE_PROFILE}" "-DVERSION_HEADER=${device_build_header}"
        -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cli_test.cmake")
    endforeach()
    if(TARGET device-template-qt AND NOT CMAKE_CROSSCOMPILING AND NOT DEVICE_QT STREQUAL "4")
      add_test(NAME qt.smoke COMMAND device-template-qt --smoke)
      set_tests_properties(qt.smoke PROPERTIES TIMEOUT 20 ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
    endif()
  else()
    message(STATUS "Device binaries built only; run tests on the board or configure CMAKE_CROSSCOMPILING_EMULATOR.")
  endif()
endif()

set(package_dir "${CMAKE_INSTALL_LIBDIR}/cmake/DeviceTemplate")
configure_package_config_file(cmake/DeviceTemplateConfig.cmake.in
  "${CMAKE_CURRENT_BINARY_DIR}/DeviceTemplateConfig.cmake"
  INSTALL_DESTINATION "${package_dir}")
# Exact versions until a documented compatibility contract exists.
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/DeviceTemplateConfigVersion.cmake"
  VERSION "${PROJECT_VERSION}" COMPATIBILITY ExactVersion)
install(FILES LICENSE DESTINATION "${CMAKE_INSTALL_DATADIR}/device-template")
install(TARGETS device_core device-template EXPORT DeviceTemplateTargets
  ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}"
  LIBRARY DESTINATION "${CMAKE_INSTALL_LIBDIR}"
  RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}")
install(FILES lib/core/device_template/core.h DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/device_template")
install(EXPORT DeviceTemplateTargets NAMESPACE DeviceTemplate:: DESTINATION "${package_dir}")
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/DeviceTemplateConfig.cmake"
              "${CMAKE_CURRENT_BINARY_DIR}/DeviceTemplateConfigVersion.cmake"
        DESTINATION "${package_dir}")
