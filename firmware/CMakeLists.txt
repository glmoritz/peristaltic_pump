# Peristaltic condensate pump firmware (design.md §6).
#
#   board esp32c3_supermini : the real pump (TMC2209 step/dir, GPIO sensors, Wi-Fi)
#   board native_sim        : simulated tank + motor, host network, same code
cmake_minimum_required(VERSION 3.20.0)

# Shared modules of the zephyr_container workspace (libfixmath). This repo
# lives in <workspace>/projects/peristaltic_pump; override for another layout.
set(WORKSPACE_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/../../../modules
    CACHE PATH "zephyr_container workspace/modules")
if(NOT EXISTS ${WORKSPACE_MODULES}/libfixmath/zephyr/module.yaml)
    message(FATAL_ERROR "libfixmath not found in ${WORKSPACE_MODULES}: "
                        "set -DWORKSPACE_MODULES=<zephyr_container>/workspace/modules")
endif()
list(APPEND ZEPHYR_EXTRA_MODULES ${WORKSPACE_MODULES}/libfixmath)

# Wi-Fi provisioning: the captive-portal module on the device, a stub on the
# host (whose network is reached through offloaded sockets).
if(BOARD MATCHES "native_sim")
    list(APPEND ZEPHYR_EXTRA_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/modules/wifi_prov_sim)
else()
    list(APPEND ZEPHYR_EXTRA_MODULES ${CMAKE_CURRENT_SOURCE_DIR}/modules/wifi_prov)
endif()

# The pump boots through MCUboot (sysbuild.conf). A plain image would not fit
# its flash layout nor take updates.
if(BOARD MATCHES "esp32c3" AND NOT SYSBUILD)
    message(FATAL_ERROR "build for the pump with: west build --sysbuild -b ${BOARD}")
endif()

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(peristaltic_pump)

target_sources(app PRIVATE
    src/main.c          # start-up only
    src/ctl_task.c      # control thread: the 100 ms cycle
    src/control.c       # level controller (pure)
    src/pump.c          # flow <-> motor microsteps
    src/level.c         # sensor debounce
    src/params.c        # tunables and saved state
    src/persist.c       # storage work queue
    src/ota.c           # firmware update state machine
    src/ota_manifest.c  # release manifest, version order (pure)
    src/pumpnet.c       # network thread: Wi-Fi, NTP, MQTT, HA
    src/netcfg.c        # network settings
    src/cmnd.c          # Tasmota-style commands
    src/report.c        # JSON reports
    src/timesync.c      # NTP, local time
    src/app_shell.c     # shell
)

if(CONFIG_PUMP_SIM)
    target_sources(app PRIVATE src/sim.c)
else()
    target_sources(app PRIVATE
        src/motor_stepper.c
        src/level_gpio.c
        src/tmc2209.c   # driver registers over UART (diagnostics)
    )
endif()

# No floating point in the application (firmware-guidelines.md, "Numbers").
# On a CPU without an FPU every float operation becomes a call into libgcc's
# soft-float routines, so any such call in our code or in libfixmath fails
# the build. Runs on every build of an FPU-less RISC-V target.
if(CONFIG_RISCV AND NOT CONFIG_FPU)
    add_custom_target(no_float_check ALL
        COMMAND ${CMAKE_COMMAND}
                -DNM=${CMAKE_NM}
                -DLIBS=$<TARGET_FILE:app>$<SEMICOLON>$<TARGET_FILE:libfixmath>
                -P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/check_no_float.cmake
        COMMENT "Checking the application for floating point"
        VERBATIM)
    add_dependencies(no_float_check app libfixmath)
endif()
