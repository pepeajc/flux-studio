import type { EngineErrorKind, JobStatus } from '@/services/generation'
import type { ModelPreference } from './engineResolution'

export const preferenceLabel: Record<ModelPreference, string> = {
  auto: 'Auto',
  quality: 'Quality',
  fast: 'Fast',
}

export const jobStatusLabel: Record<JobStatus, string> = {
  queued: 'En cola',
  preparing: 'Preparando',
  loading_model: 'Cargando el modelo',
  running: 'Editando',
  saving: 'Guardando el resultado',
  completed: 'Edición terminada',
  failed: 'La edición falló',
  cancelled: 'Edición cancelada',
}

/** What to do about each kind of failure (plan §8: errors must be actionable and distinct). */
export const errorHint: Record<EngineErrorKind, string> = {
  not_installed: 'Instala el modelo desde Modelos o elige otro motor.',
  out_of_memory: 'Cierra otras aplicaciones, usa una imagen más pequeña o prueba con Fast.',
  license: 'Revisa en Modelos el acceso y la licencia de los pesos.',
  invalid_input: 'Revisa la imagen y la instrucción.',
  inference: 'Vuelve a intentarlo; si se repite, prueba con otro motor.',
  cancelled: '',
}

/** "foto.jpg" → "foto-editada.png" (results are always PNG). */
export function resultFileName(originalName: string): string {
  const base = originalName.replace(/\.[^.]+$/, '') || 'imagen'
  return `${base}-editada.png`
}

export function formatDuration(ms: number): string {
  const seconds = ms / 1000
  return seconds < 10
    ? `${seconds.toLocaleString('es-ES', { maximumFractionDigits: 1 })} s`
    : `${Math.round(seconds)} s`
}
