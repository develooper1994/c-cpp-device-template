include_guard()

function(device_catalog_get out role id field)
  get_filename_component(catalog_path
    "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/../config/devices.json" ABSOLUTE)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${catalog_path}")
  file(READ "${catalog_path}" catalog)
  string(JSON value ERROR_VARIABLE err GET "${catalog}" "${role}" "${id}" "${field}")
  if(NOT err STREQUAL "NOTFOUND")
    set(value "")
  endif()
  set(${out} "${value}" PARENT_SCOPE)
endfunction()
