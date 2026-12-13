#!/usr/bin/env bash
# B-24: the Klein Base adapter applied on FAST (distilled klein-4b), same prompts and seed.
# Usage (backend stopped, from the repo root): [KEYS="court fox courtwc"] scripts/b24_transfer.sh <adapter.safetensors>
set -euo pipefail
ADAPTER="$1"
OUT=models/benchmarks/b24/transfer
BIN=backend/.venv/bin/mflux-generate-flux2
COMMON=(--model models/FLUX.2-klein-4B --base-model flux2-klein-4b --quantize 4
  --mlx-cache-limit-gb 2 --low-ram --small-text-encoder --width 768 --height 432 --steps 4 --seed 42)
declare -A PROMPTS=(
  [court]="Two basketball players jumping for a rebound under the hoop in a packed arena"
  [fox]="A red fox standing in the snow in a pine forest"
  [courtwc]="A watercolor illustration of a basketball game: two players jumping for a rebound under the hoop, soft translucent washes, loose brush strokes and visible paper texture."
)
for key in ${KEYS:-court fox}; do
  "$BIN" "${COMMON[@]}" --prompt "${PROMPTS[$key]}" --output "$OUT/$key-base.png"
  for scale in 1.0 1.5; do
    "$BIN" "${COMMON[@]}" --prompt "${PROMPTS[$key]}" --lora "$ADAPTER" "$scale" \
      --output "$OUT/$key-lora$scale.png"
  done
done
