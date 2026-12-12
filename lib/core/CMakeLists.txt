cmake_minimum_required(VERSION 3.24)

if(CMAKE_CURRENT_SOURCE_DIR STREQUAL CMAKE_SOURCE_DIR)
  project(DeviceTemplateCore LANGUAGES C)
  set(core_standalone ON)
  include(CTest)
  include(GNUInstallDirs)
  set(CMAKE_C_STANDARD 99 CACHE STRING "Default C standard")
  set(DEVICE_CORE_PROFILE standalone)
  # Optional product metadata; the standalone library has no release of its own.
  set(DEVICE_CORE_VERSION unknown)
endif()

option(BUILD_SHARED_LIBS "Build libraries as shared when no type is requested" OFF)
set(DEVICE_CORE_LINKAGE AUTO CACHE STRING "Core library type: AUTO, STATIC or SHARED")
set_property(CACHE DEVICE_CORE_LINKAGE PROPERTY STRINGS AUTO STATIC SHARED)
if(DEVICE_CORE_LINKAGE STREQUAL "AUTO")
  add_library(device_core device_template/core.c)
elseif(DEVICE_CORE_LINKAGE MATCHES "^(STATIC|SHARED)$")
  add_library(device_core ${DEVICE_CORE_LINKAGE} device_template/core.c)
else()
  message(FATAL_ERROR "DEVICE_CORE_LINKAGE must be AUTO, STATIC or SHARED.")
endif()
get_target_property(core_type device_core TYPE)
if(core_type STREQUAL "SHARED_LIBRARY")
  target_compile_definitions(device_core PUBLIC DEVICE_TEMPLATE_CORE_SHARED)
  if(WIN32 AND NOT core_standalone)
    # Keep the DLL next to the app and tests for the native loader.
    set_target_properties(device_core PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}")
  endif()
endif()
add_library(DeviceTemplate::core ALIAS device_core)
set_target_properties(device_core PROPERTIES EXPORT_NAME core
  C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
target_include_directories(device_core
  PUBLIC $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
         $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)
target_compile_definitions(device_core PRIVATE
  "DEVICE_CORE_PROFILE=\"${DEVICE_CORE_PROFILE}\""
  "DEVICE_CORE_VERSION=\"${DEVICE_CORE_VERSION}\"")
if(COMMAND device_defaults)
  device_defaults(device_core)
endif()

if(BUILD_TESTING)
  add_executable(device-core-test tests/core_test.c)
  if(WIN32 AND core_type STREQUAL "SHARED_LIBRARY" AND NOT core_standalone)
    set_target_properties(device-core-test PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}")
  endif()
  target_link_libraries(device-core-test PRIVATE DeviceTemplate::core)
  if(COMMAND device_defaults)
    device_defaults(device-core-test)
  endif()
  if(NOT CMAKE_CROSSCOMPILING OR CMAKE_CROSSCOMPILING_EMULATOR)
    add_test(NAME core COMMAND device-core-test "${DEVICE_CORE_PROFILE}" "${DEVICE_CORE_VERSION}")
  endif()
endif()

if(core_standalone)
  install(TARGETS device_core EXPORT DeviceTemplateCoreTargets
    ARCHIVE DESTINATION "${CMAKE_INSTALL_LIBDIR}"
    LIBRARY DESTINATION "${CMAKE_INSTALL_LIBDIR}"
    RUNTIME DESTINATION "${CMAKE_INSTALL_BINDIR}")
  install(FILES device_template/core.h DESTINATION "${CMAKE_INSTALL_INCLUDEDIR}/device_template")
  install(EXPORT DeviceTemplateCoreTargets NAMESPACE DeviceTemplate::
    FILE DeviceTemplateCoreConfig.cmake DESTINATION "${CMAKE_INSTALL_LIBDIR}/cmake/DeviceTemplateCore")
endif()
