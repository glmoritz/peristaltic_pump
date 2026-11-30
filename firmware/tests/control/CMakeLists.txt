# Closed-loop test of the level controller (src/control.c) against a
# simulated reservoir, as a ztest suite:
#   west twister -T tests/control -p native_sim      (or west build + run)
cmake_minimum_required(VERSION 3.20.0)

set(WORKSPACE_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/../../../../../modules
    CACHE PATH "zephyr_container workspace/modules")
list(APPEND ZEPHYR_EXTRA_MODULES ${WORKSPACE_MODULES}/libfixmath)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(test_control)

set(FW ${CMAKE_CURRENT_SOURCE_DIR}/../..)
target_include_directories(app PRIVATE ${FW}/src)
target_sources(app PRIVATE src/test_control.c ${FW}/src/control.c)

# The controller must not touch floating point: compiled without access to
# the FPU registers, any float in it is a compile error.
set_source_files_properties(${FW}/src/control.c PROPERTIES COMPILE_OPTIONS
    "-mgeneral-regs-only;-Wconversion;-Wsign-conversion")
