# Unit test of the firmware update decisions (src/ota_manifest.c):
#   west twister -T tests/ota -p native_sim      (or west build + run)
cmake_minimum_required(VERSION 3.20.0)

set(WORKSPACE_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/../../../../../modules
    CACHE PATH "zephyr_container workspace/modules")
list(APPEND ZEPHYR_EXTRA_MODULES ${WORKSPACE_MODULES}/libfixmath)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(test_ota)

set(FW ${CMAKE_CURRENT_SOURCE_DIR}/../..)
target_include_directories(app PRIVATE ${FW}/src)
target_sources(app PRIVATE src/test_ota.c ${FW}/src/ota_manifest.c)
