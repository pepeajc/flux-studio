import type { BadgeTone } from '@/components/ui/UiBadge.vue'
import type { Capability, ModelProfile, RuntimeStatus } from '@/types/api'

/** User-facing names. Profiles keep their product names (see docs/glossary.md). */
export const profileLabel: Record<ModelProfile, string> = {
  quality: 'Quality',
  fast: 'Fast',
  training: 'Training',
  angles: 'Ángulos',
}

export const profileDescription: Record<ModelProfile, string> = {
  quality: 'Prioriza la calidad del resultado.',
  fast: 'Más ligero, para iterar rápido.',
  training: 'Base para entrenar LoRAs.',
  angles: 'Cambia el ángulo de cámara; solo se elige a mano.',
}

export const capabilityLabel: Record<Capability, string> = {
  image_edit: 'Edición de imagen',
  lora_training: 'Entrenamiento LoRA',
}

export const runtimeStatus: Record<RuntimeStatus, { label: string; tone: BadgeTone }> = {
  not_installed: { label: 'No instalado', tone: 'neutral' },
  available: { label: 'Instalado', tone: 'accent' },
  loading: { label: 'Cargando', tone: 'warning' },
  loaded: { label: 'Cargado', tone: 'success' },
  error: { label: 'Error', tone: 'danger' },
}
