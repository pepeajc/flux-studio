#!/usr/bin/env bash
# B-24 control: the adapter on its own base (Klein Base), same prompts and seed as b24_transfer.sh.
# Usage (backend stopped, repo root): scripts/b24_control.sh <adapter.safetensors>
set -euo pipefail
ADAPTER="$1"
OUT=models/benchmarks/b24/transfer
BIN=backend/.venv/bin/mflux-generate-flux2
COMMON=(--model models/FLUX.2-klein-base-4B --base-model flux2-klein-base-4b --quantize 4
  --mlx-cache-limit-gb 2 --low-ram --width 768 --height 432 --steps 50 --seed 42)
"$BIN" "${COMMON[@]}" --lora "$ADAPTER" 1.0 --output "$OUT/ctrl-court-lora1.0.png" \
  --prompt "Two basketball players jumping for a rebound under the hoop in a packed arena"
"$BIN" "${COMMON[@]}" --lora "$ADAPTER" 1.0 --output "$OUT/ctrl-courtwc-lora1.0.png" \
  --prompt "A watercolor illustration of a basketball game: two players jumping for a rebound under the hoop, soft translucent washes, loose brush strokes and visible paper texture."
