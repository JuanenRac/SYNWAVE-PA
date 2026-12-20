#!/usr/bin/env bash
# SYNWAVE-PA. Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. CERN-OHL-S-2.0.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
python -m unittest discover -s tests -v
