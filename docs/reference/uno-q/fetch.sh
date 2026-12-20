#!/usr/bin/env bash
# Download the official Arduino UNO Q (ABX00162) documents into this folder.
set -euo pipefail
cd "$(dirname "$0")"
base=https://docs.arduino.cc/resources
for doc in datasheets/ABX00162-ABX00173-datasheet.pdf \
	schematics/ABX00162-schematics.pdf \
	pinouts/ABX00162-full-pinout.pdf; do
	curl -sSfL -o "$(basename "$doc")" "$base/$doc"
	echo "downloaded $(basename "$doc")"
done
