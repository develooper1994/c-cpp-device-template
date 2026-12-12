#include "cli.h"
#include <cstring>
#include <iostream>
#include "build_info.h"
#include "device_template/core.h"

int run_cli(int argc, char **argv)
{
    if (argc == 2 && std::strcmp(argv[1], "--version") == 0) {
        std::cout << "device-template " << DEVICE_TEMPLATE_VERSION_FULL << '\n';
        return 0;
    }
    if (argc == 2 && std::strcmp(argv[1], "--build-id") == 0) {
        // Offline packaging compares this identity without running a target binary.
        std::cout << "DEVICE_BUILD_ID:" DEVICE_TEMPLATE_PROFILE ":"
                     DEVICE_TEMPLATE_VERSION_FULL ":" DEVICE_TEMPLATE_GIT_SHA
                  << '\n';
        return 0;
    }
    if (argc == 2 && std::strcmp(argv[1], "--device") == 0) {
        std::cout << device_template_profile() << '\n';
        return 0;
    }
    if (argc == 1 || (argc == 2 && std::strcmp(argv[1], "--help") == 0)) {
        std::cout << "Usage: device-template [--device | --version | --build-id | --help]\n";
        return 0;
    }
    std::cerr << "Invalid arguments. See --help.\n";
    return 2;
}
