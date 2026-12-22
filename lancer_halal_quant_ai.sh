#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -m halal_quant.dashboard_server
