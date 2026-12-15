# can-car firmware: the CANnectivity application with can-car's own main() and status LED.
#
# Reuses CANnectivity's app sources (USB, timestamps, termination, DFU), configuration, devicetree
# bindings. The version is in VERSION here. Only main() and the LED handling differ:
#   - only CAN channels whose driver initialized are registered, so a missing MCP2515 does not take
#     the HS-CAN channel and USB down with it,
#   - a boot report over the log (RTT in the debug build),
#   - one status LED: heartbeat, CAN activity, and blink codes for faults.
#
# SPDX-License-Identifier: Apache-2.0

cmake_minimum_required(VERSION 3.28.0)

# CANnectivity is a west project next to this repository (see west.yml).
get_filename_component(CANNECTIVITY_APP_DIR ${CMAKE_CURRENT_LIST_DIR}/../../cannectivity/app ABSOLUTE)
if(NOT EXISTS ${CANNECTIVITY_APP_DIR}/src/usb.c)
  message(FATAL_ERROR "CANnectivity app not found at ${CANNECTIVITY_APP_DIR} (run west update)")
endif()

# Configuration from CANnectivity's app: prj.conf, or prj_<FILE_SUFFIX>.conf (e.g. -DFILE_SUFFIX=debug).
if(NOT DEFINED CONF_FILE)
  if(DEFINED FILE_SUFFIX AND EXISTS ${CANNECTIVITY_APP_DIR}/prj_${FILE_SUFFIX}.conf)
    set(CONF_FILE ${CANNECTIVITY_APP_DIR}/prj_${FILE_SUFFIX}.conf)
  else()
    set(CONF_FILE ${CANNECTIVITY_APP_DIR}/prj.conf)
  endif()
endif()

# The gs_usb0 node.
if(NOT DEFINED DTC_OVERLAY_FILE)
  set(DTC_OVERLAY_FILE ${CANNECTIVITY_APP_DIR}/app.overlay)
endif()

# The cannectivity / cannectivity-channel bindings.
list(APPEND DTS_ROOT ${CANNECTIVITY_APP_DIR})

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})

project(can-car LANGUAGES C)

# Build variant shown in the boot report (set by scripts/build.sh).
if(NOT DEFINED CAN_CAR_VARIANT)
  set(CAN_CAR_VARIANT "unknown")
endif()
target_compile_definitions(app PRIVATE CAN_CAR_VARIANT="${CAN_CAR_VARIANT}")

target_include_directories(app PRIVATE ${CANNECTIVITY_APP_DIR}/src)

target_sources(app PRIVATE
  src/main.c
  ${CANNECTIVITY_APP_DIR}/src/usb.c
)

target_sources_ifdef(CONFIG_CAN_CAR_STATUS_LED app PRIVATE
  src/status_led.c
)

target_sources_ifdef(CONFIG_CANNECTIVITY_TIMESTAMP_COUNTER app PRIVATE
  ${CANNECTIVITY_APP_DIR}/src/timestamp-counter.c
)

target_sources_ifdef(CONFIG_CANNECTIVITY_TIMESTAMP_UPTIME app PRIVATE
  ${CANNECTIVITY_APP_DIR}/src/timestamp-uptime.c
)

target_sources_ifdef(CONFIG_CANNECTIVITY_TERMINATION_GPIO app PRIVATE
  ${CANNECTIVITY_APP_DIR}/src/termination.c
)

target_sources_ifdef(CONFIG_CANNECTIVITY_DFU_SUPPORT app PRIVATE
  ${CANNECTIVITY_APP_DIR}/src/dfu.c
)
