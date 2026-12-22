import { cameraAngleLabel } from '@/modules/editor/labels'
import type {
  BatchItemStatus,
  BatchStatus,
  CameraAngle,
  EffectPalette,
  SavedPalette,
  Treatment,
} from '@/types/api'

/** Option value of a saved palette in the palette selector (built-in ids have no prefix). */
export const SAVED_PREFIX = 'saved:'
/** Option value of three colours that match no saved palette (e.g. a preset made by API). */
export const OWN_COLORS = 'own'

type Colors = { shadows: string; midtones: string; highlights: string }

/**
 * What the preset and «Retocar» forms edit. The effect keeps one spotlight without position: on
 * every image of a batch it goes on that image's main face (ADR 0019).
 */
export interface TreatmentDraft {
  angle: CameraAngle | null
  effectOn: boolean
  /** A built-in palette id, `saved:<id>`, or `own` (keeps `colors`). */
  palette: string
  colors: Colors | null
  intensity: number
  focusOn: boolean
  focusSize: number
  focusStrength: number
  focusColor: string
  /** 0 to 1: how much of its original colours the main subject keeps. */
  protectSubject: number
}

export interface DraftDefaults {
  palette: string
  intensity: number
  focusSize: number
  focusStrength: number
}

export function emptyDraft(defaults: DraftDefaults): TreatmentDraft {
  return {
    angle: null,
    effectOn: true,
    palette: defaults.palette,
    colors: null,
    intensity: defaults.intensity,
    focusOn: false,
    focusSize: defaults.focusSize,
    focusStrength: defaults.focusStrength,
    focusColor: '#FFFFFF',
    protectSubject: 0,
  }
}

const sameColors = (a: Colors, b: Colors) =>
  a.shadows.toLowerCase() === b.shadows.toLowerCase() &&
  a.midtones.toLowerCase() === b.midtones.toLowerCase() &&
  a.highlights.toLowerCase() === b.highlights.toLowerCase()

/** Loads a stored treatment into the form. Only the first spotlight is kept. */
export function draftFromTreatment(
  treatment: Treatment,
  saved: readonly SavedPalette[],
  defaults: DraftDefaults,
): TreatmentDraft {
  const draft: TreatmentDraft = { ...emptyDraft(defaults), angle: treatment.angle ?? null }
  const effect = treatment.effect
  if (!effect) return { ...draft, effectOn: false }
  const focus = effect.foci?.[0]
  let palette = effect.palette ?? OWN_COLORS
  if (effect.colors) {
    const match = saved.find((item) => sameColors(item.colors, effect.colors!))
    palette = match ? `${SAVED_PREFIX}${match.id}` : OWN_COLORS
  }
  return {
    ...draft,
    effectOn: true,
    palette,
    colors: effect.colors ?? null,
    intensity: effect.intensity ?? defaults.intensity,
    focusOn: Boolean(focus),
    focusSize: focus?.size ?? defaults.focusSize,
    focusStrength: focus?.strength ?? defaults.focusStrength,
    focusColor: focus?.color ?? '#FFFFFF',
    protectSubject: effect.protect_subject ?? 0,
  }
}

/** The treatment the API takes, or null when the form asks for nothing. */
export function treatmentFromDraft(
  draft: TreatmentDraft,
  saved: readonly SavedPalette[],
): Treatment | null {
  let effect: Treatment['effect'] = null
  if (draft.effectOn) {
    let colors: Colors | null = null
    let palette: string | null = null
    if (draft.palette.startsWith(SAVED_PREFIX)) {
      const id = draft.palette.slice(SAVED_PREFIX.length)
      colors = saved.find((item) => item.id === id)?.colors ?? draft.colors
    } else if (draft.palette === OWN_COLORS) {
      colors = draft.colors
    } else {
      palette = draft.palette
    }
    if (palette || colors) {
      effect = {
        palette,
        colors,
        intensity: draft.intensity,
        foci: draft.focusOn
          ? [
              {
                size: draft.focusSize,
                strength: draft.focusStrength,
                ratio: 1,
                color: draft.focusColor,
              },
            ]
          : [],
        protect_subject: draft.protectSubject,
      }
    }
  }
  if (!draft.angle && !effect) return null
  return { angle: draft.angle, effect }
}

/** One line to recognise a treatment: «45° a la izquierda · Ámbar 66 % · foco». */
export function treatmentSummary(
  treatment: Treatment,
  palettes: readonly EffectPalette[],
  saved: readonly SavedPalette[],
): string {
  const parts: string[] = []
  if (treatment.angle) parts.push(`Ángulo ${cameraAngleLabel[treatment.angle]}`)
  const effect = treatment.effect
  if (effect) {
    let name = 'Colores propios'
    if (effect.palette) {
      name = palettes.find((p) => p.id === effect.palette)?.name ?? effect.palette
    } else if (effect.colors) {
      name = saved.find((p) => sameColors(p.colors, effect.colors!))?.name ?? name
    }
    parts.push(`${name} ${Math.round((effect.intensity ?? 0) * 100)} %`)
    if (effect.foci && effect.foci.length > 0) parts.push('foco de luz')
    if (effect.protect_subject) parts.push('protege al jugador')
  }
  return parts.join(' · ')
}

/** «~13 min por imagen» / «~2 s por imagen». */
export function formatEstimate(seconds: number): string {
  if (seconds < 90) return `~${seconds} s`
  const minutes = Math.round(seconds / 60)
  if (minutes < 90) return `~${minutes} min`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest ? `~${hours} h ${rest} min` : `~${hours} h`
}

export const batchStatusLabel: Record<BatchStatus, string> = {
  queued: 'En cola',
  running: 'En marcha',
  completed: 'Terminado',
  partial: 'Terminado con fallos',
  failed: 'Falló',
  cancelled: 'Cancelado',
}

export const itemStatusLabel: Record<BatchItemStatus, string> = {
  queued: 'En cola',
  running: 'Procesando',
  completed: 'Lista',
  failed: 'Falló',
  cancelled: 'Cancelada',
}

export type StatusTone = 'neutral' | 'accent' | 'success' | 'warning' | 'danger'

export const statusTone: Record<BatchStatus, StatusTone> = {
  queued: 'neutral',
  running: 'accent',
  completed: 'success',
  partial: 'warning',
  failed: 'danger',
  cancelled: 'neutral',
}

export const isBatchActive = (status: BatchStatus) => status === 'queued' || status === 'running'
