#!/usr/bin/env bash
set -e

DEVICE="/dev/ttyACM0"

mpremote connect "$DEVICE" fs cp -rf src/touchstone/. :
mpremote connect "$DEVICE" reset
