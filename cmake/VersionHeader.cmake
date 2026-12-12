# Run at build time so switching Git branches/commits needs no CMake reconfigure.
function(read_git result_var rc_var)
  execute_process(
    COMMAND "${CMAKE_COMMAND}" -E env GIT_OPTIONAL_LOCKS=0 "${GIT_EXECUTABLE}"
            -c core.fsmonitor=false -C "${SOURCE_DIR}" ${ARGN}
    RESULT_VARIABLE rc
    OUTPUT_VARIABLE value
    OUTPUT_STRIP_TRAILING_WHITESPACE
    ERROR_QUIET
    TIMEOUT 10
  )
  set("${result_var}" "${value}" PARENT_SCOPE)
  set("${rc_var}" "${rc}" PARENT_SCOPE)
endfunction()

set(DEVICE_TEMPLATE_VERSION_FULL "${BASE_VERSION}")
set(sha "")
set(dirty "")
if(GIT_EXECUTABLE)
  read_git(git_root root_rc rev-parse --show-toplevel)
  if(root_rc STREQUAL "0" AND git_root)
    file(REAL_PATH "${SOURCE_DIR}" source_real)
    file(REAL_PATH "${git_root}" git_real)
    if(CMAKE_HOST_WIN32)
      string(TOLOWER "${source_real}" source_real)
      string(TOLOWER "${git_real}" git_real)
    endif()
    # Do not identify a source archive by an enclosing, unrelated repository.
    if(source_real STREQUAL git_real)
      read_git(git_sha sha_rc rev-parse --verify HEAD)
      string(LENGTH "${git_sha}" sha_length)
      if(sha_rc STREQUAL "0" AND git_sha MATCHES "^[0-9a-f]+$"
         AND (sha_length EQUAL 40 OR sha_length EQUAL 64))
        set(sha "${git_sha}")
        read_git(ignored dirty diff --quiet --no-ext-diff --no-textconv HEAD --)
        string(SUBSTRING "${sha}" 0 12 short_sha)
        set(DEVICE_TEMPLATE_VERSION_FULL "${BASE_VERSION}+g${short_sha}")
        if(dirty STREQUAL "1")
          string(APPEND DEVICE_TEMPLATE_VERSION_FULL ".dirty")
        elseif(NOT dirty STREQUAL "0")
          string(APPEND DEVICE_TEMPLATE_VERSION_FULL ".unknown")
        endif()
      endif()
    endif()
  endif()
endif()
if(RELEASE_TAG)
  if(NOT RELEASE_TAG STREQUAL "v${BASE_VERSION}")
    message(FATAL_ERROR "Release tag must be v${BASE_VERSION} (matches VERSION).")
  endif()
  if(NOT sha OR NOT dirty STREQUAL "0")
    message(FATAL_ERROR "Release verification needs a Git checkout with no tracked changes.")
  endif()
  read_git(tag_sha tag_rc rev-parse --verify "refs/tags/${RELEASE_TAG}^{commit}")
  if(NOT tag_rc STREQUAL "0" OR NOT tag_sha STREQUAL sha)
    message(FATAL_ERROR "Tag ${RELEASE_TAG} must exist and refer to the checked-out commit.")
  endif()
endif()
configure_file("${SOURCE_DIR}/cmake/build_info.h.in" "${OUTPUT_HEADER}" @ONLY)
