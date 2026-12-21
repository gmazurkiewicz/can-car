# SPDX-License-Identifier: Apache-2.0
# canlink: CAN <-> UART bridge firmware for the Arduino UNO Q's STM32U585.
cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(canlink)

target_sources(app PRIVATE
	src/main.c
	src/link.c
	src/canif.c
	src/cobs.c
)
