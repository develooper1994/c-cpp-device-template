#include <stdio.h>
#include <string.h>
#include "device_template/core.h"

int main(int argc, char **argv)
{
    if (argc != 3 || strcmp(device_template_profile(), argv[1]) != 0 ||
        strcmp(device_template_version(), argv[2]) != 0) {
        fputs("Unexpected build profile or version\n", stderr);
        return 1;
    }
    return 0;
}
