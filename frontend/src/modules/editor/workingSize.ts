// Working-copy size for an edit (ADR 0014). The original upload is stored untouched; the engine
// receives a downscaled copy so a huge photo does not turn into minutes of inference.
//
// `Auto` fits the engine's measured megapixels (the same limit its output respects) and never
// upscales. The presets let the user trade quality for speed. The backend enforces the hard cap.

import type { ModelInfo } from '@/types/api'

/** Mirrors `FLUX_STUDIO_MAX_WORKING_SIDE` (backend/app/core/config.py). */
export const MAX_WORKING_SIDE = 4096

export const WORKING_SIDE_PRESETS = [512, 768, 1024, 1536, 2048, 3072, 4096] as const

/** `auto` follows the engine's spec; a number is an explicit longest-side cap. */
export type WorkingSideMode = 'auto' | number

const FALLBACK_SIDE = 2048

/**
 * Longest side that fits the model's published megapixels without upscaling. Models without a
 * verified spec (and the simulated engine) fall back to 2048 px.
 */
export function suggestedWorkingSide(
  width: number,
  height: number,
  model: ModelInfo | null,
): number | null {
  if (width <= 0 || height <= 0) return null
  const longest = Math.max(width, height)
  const maxMegapixels = model?.engine_spec?.max_megapixels
  if (!maxMegapixels) return Math.min(longest, FALLBACK_SIDE, MAX_WORKING_SIDE)
  const scale = Math.sqrt((maxMegapixels * 1_000_000) / (width * height))
  if (scale >= 1) return Math.min(longest, MAX_WORKING_SIDE)
  return Math.min(Math.round(longest * scale), MAX_WORKING_SIDE)
}

/** Cap actually sent to the API; never larger than the image or the backend hard cap. */
export function effectiveWorkingSide(
  mode: WorkingSideMode,
  width: number,
  height: number,
  model: ModelInfo | null,
): number | null {
  const suggested = suggestedWorkingSide(width, height, model)
  if (suggested === null) return null
  if (mode === 'auto') return suggested
  return Math.min(mode, Math.max(width, height), MAX_WORKING_SIDE)
}
