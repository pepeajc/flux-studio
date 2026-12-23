import type { EngineErrorKind, JobStatus } from '@/services/generation'
import type { CameraAngle, LoraSummary } from '@/types/api'
import { formatDateTime } from '@/utils/format'
import type { ModelPreference } from './engineResolution'

export const preferenceLabel: Record<ModelPreference, string> = {
  auto: 'Auto',
  quality: 'Quality',
  fast: 'Fast',
  angles: 'Ángulos',
  cloud: 'Nube',
}

/** Predefined angles of the angle engine, in the order the selector shows them. */
export const CAMERA_ANGLES: readonly CameraAngle[] = [
  'left45',
  'right45',
  'low30',
  'high30',
  'high60',
  'left45low30',
  'right45low30',
  'left45high30',
]

export const cameraAngleLabel: Record<CameraAngle, string> = {
  left45: '45° a la izquierda',
  right45: '45° a la derecha',
  low30: 'Desde abajo (30°)',
  high30: 'Desde arriba (30°)',
  high60: 'Desde muy arriba (60°)',
  left45low30: '45° a la izquierda, desde abajo',
  right45low30: '45° a la derecha, desde abajo',
  left45high30: '45° a la izquierda, desde arriba',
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
  auth: 'Revisa las credenciales de Cloudflare en el backend (token y cuenta).',
  quota: 'La cuota gratuita de Cloudflare se agota por día; se reinicia a las 00:00 UTC.',
  content:
    'Cloudflare bloqueó la imagen por sus filtros de contenido; prueba otra foto o instrucción.',
  invalid_input: 'Revisa la imagen y la instrucción.',
  inference: 'Vuelve a intentarlo; si se repite, prueba con otro motor.',
  cancelled: '',
  interrupted: 'Vuelve a lanzarla desde el editor.',
  connection:
    'Comprueba que el backend sigue arrancado. La edición puede haber terminado: búscala en Historial.',
}

export function formatDuration(ms: number): string {
  const seconds = ms / 1000
  return seconds < 10
    ? `${seconds.toLocaleString('es-ES', { maximumFractionDigits: 1 })} s`
    : `${Math.round(seconds)} s`
}

/** How an adapter reads in the editor's selector: what it learned and the only base it runs on,
 *  so a dataset named like an engine is not mistaken for one (B-27). */
export function loraOptionLabel(
  lora: Pick<LoraSummary, 'dataset_name' | 'base_label' | 'created_at'>,
): string {
  return `${lora.dataset_name} · sobre ${lora.base_label} · ${formatDateTime(lora.created_at)}`
}
