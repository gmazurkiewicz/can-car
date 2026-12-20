#!/usr/bin/env bash
# Flash a Zephyr ELF into the Arduino UNO Q's STM32U585 over SSH.
#
# The board's Linux side is the debug probe: its OpenOCD drives SWD through
# GPIOs (/opt/openocd/openocd_gpiod.cfg). This overwrites the Arduino sketch
# loader at 0x08000000; restore it on the board with
#   arduino-cli burn-bootloader -b arduino:zephyr:unoq -P jlink
#
# Usage: scripts/unoq-flash.sh path/to/zephyr.elf    (host: $UNOQ_HOST, default unoq)
set -euo pipefail

host=${UNOQ_HOST:-unoq}
elf=${1:?usage: $0 path/to/zephyr.elf}
[[ -f $elf ]] || { echo "no such file: $elf" >&2; exit 1; }

remote=/tmp/can-car-flash.elf
scp -q "$elf" "$host:$remote"

# gpiochip1 line 37 is BOOT0: it must be low, otherwise the MCU starts the ST
# ROM bootloader instead of the firmware.
ssh "$host" "set -e
gpioset -c gpiochip1 -t0 37=0
if ! out=\$(/opt/openocd/bin/openocd -s /opt/openocd -f openocd_gpiod.cfg \
	-c 'reset_config srst_only srst_nogate srst_push_pull connect_assert_srst' \
	-c 'init; reset halt; flash write_image erase $remote' \
	-c 'if {[catch {verify_image $remote}]} {echo VERIFY_FAILED; shutdown error}' \
	-c 'reset run; shutdown' 2>&1); then
	echo \"\$out\" >&2
	rm -f $remote
	exit 1
fi
rm -f $remote"
echo "flashed and verified: $elf"
