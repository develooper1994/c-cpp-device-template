#ifndef DEVICE_TEMPLATE_CORE_H
#define DEVICE_TEMPLATE_CORE_H

#if defined(_WIN32) && defined(DEVICE_TEMPLATE_CORE_SHARED)
#  if defined(device_core_EXPORTS)
#    define DEVICE_TEMPLATE_CORE_API __declspec(dllexport)
#  else
#    define DEVICE_TEMPLATE_CORE_API __declspec(dllimport)
#  endif
#else
#  define DEVICE_TEMPLATE_CORE_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

DEVICE_TEMPLATE_CORE_API const char *device_template_profile(void);
DEVICE_TEMPLATE_CORE_API const char *device_template_version(void);

#ifdef __cplusplus
}
#endif
#endif
