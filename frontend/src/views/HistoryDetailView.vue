<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiPanel from '@/components/ui/UiPanel.vue'
import { useRemote } from '@/composables/useRemote'
import BeforeAfter from '@/modules/editor/BeforeAfter.vue'
import {
  cameraAngleLabel,
  errorHint,
  formatDuration,
  preferenceLabel,
} from '@/modules/editor/labels'
import { formatDate, historyStatus } from '@/modules/history/labels'
import { api, assetUrl, toApiError } from '@/services/api'
import type { EngineErrorKind } from '@/services/generation'
import { useEditorStore } from '@/stores/editor'
import { useEffectsStore } from '@/stores/effects'
import type { GenerationResponse } from '@/types/api'

const route = useRoute()
const generationId = computed(() => String(route.params.id))

const generation = useRemote(() => api.getHistoryItem(generationId.value))
watch(generationId, () => void generation.load(), { immediate: true })

const router = useRouter()
const editor = useEditorStore()
const effects = useEffectsStore()
const opening = ref(false)
const openError = ref<string | null>(null)

/** Reopens this edit in the editor (B-13): its result to keep editing, or its original to retry. */
async function openInEditor(data: GenerationResponse, mode: 'continue' | 'repeat') {
  opening.value = true
  openError.value = null
  try {
    if (await editor.loadFromGeneration(data, mode)) await router.push('/editor')
    else openError.value = editor.imageError ?? 'No se pudo abrir la imagen en el editor.'
  } catch (error) {
    openError.value = toApiError(error).message
  } finally {
    opening.value = false
  }
}

/** Sends this edit's result to Efectos to colour it there (any adjusted photo, any engine). */
async function openInEffects(data: GenerationResponse) {
  if (!data.output) return
  opening.value = true
  openError.value = null
  try {
    await effects.setFile(await api.fetchAssetFile(data.output))
    if (effects.image === null) openError.value = effects.loadError ?? 'No se pudo abrir la imagen.'
    else await router.push('/efectos')
  } catch (error) {
    openError.value = toApiError(error).message
  } finally {
    opening.value = false
  }
}

function hint(kind: string): string {
  return errorHint[kind as EngineErrorKind] ?? ''
}
</script>

<template>
  <div class="page">
    <RouterLink to="/history" class="back">← Historial</RouterLink>

    <AsyncState
      :state="generation.state.value"
      loading-text="Cargando la edición…"
      @retry="generation.load"
    >
      <template #default="{ data }">
        <div class="detail">
          <section class="stage" aria-label="Imagen">
            <BeforeAfter
              v-if="data.output"
              :before="assetUrl(data.input.id)"
              :after="assetUrl(data.output.id)"
              :width="data.input.width"
              :height="data.input.height"
            />
            <img v-else :src="assetUrl(data.input.id)" alt="Imagen original" draggable="false" />
          </section>

          <UiPanel :title="data.prompt">
            <p v-if="data.job.error" class="error" role="alert">
              {{ data.job.error.message }}
              <span class="muted">{{ hint(data.job.error.kind) }}</span>
            </p>

            <dl class="facts">
              <dt class="muted">Estado</dt>
              <dd>
                <UiBadge :tone="historyStatus(data).tone" dot>{{
                  historyStatus(data).label
                }}</UiBadge>
              </dd>
              <dt class="muted">Fecha</dt>
              <dd class="tabular">{{ formatDate(data.created_at) }}</dd>
              <dt class="muted">Motor</dt>
              <dd>
                {{ data.engine?.name ?? 'Sin asignar' }}
                <UiBadge v-if="data.engine?.simulated">Simulado</UiBadge>
              </dd>
              <dt class="muted">Pedido</dt>
              <dd>{{ preferenceLabel[data.model_preference] }}</dd>
              <template v-if="data.angle">
                <dt class="muted">Ángulo</dt>
                <dd>{{ cameraAngleLabel[data.angle] }}</dd>
              </template>
              <template v-if="data.effect">
                <dt class="muted">Efecto</dt>
                <dd>
                  {{ data.effect.palette ?? 'Colores propios' }} ·
                  <span class="tabular">{{ Math.round(data.effect.intensity * 100) }} %</span>
                  <template v-if="data.effect.foci?.length">
                    ·
                    {{
                      data.effect.foci.length === 1
                        ? 'foco de luz'
                        : `${data.effect.foci.length} focos de luz`
                    }}
                  </template>
                </dd>
              </template>
              <dt class="muted">Semilla</dt>
              <dd class="tabular">
                {{ data.seed_used ?? data.parameters.seed ?? 'Aleatoria' }}
              </dd>
              <dt class="muted">Pasos</dt>
              <dd class="tabular">{{ data.parameters.steps }}</dd>
              <dt class="muted">Fidelidad</dt>
              <dd class="tabular">{{ data.parameters.guidance.toLocaleString('es-ES') }}</dd>
              <template v-if="data.duration_ms !== null">
                <dt class="muted">Duración</dt>
                <dd class="tabular">{{ formatDuration(data.duration_ms) }}</dd>
              </template>
              <dt class="muted">Original</dt>
              <dd class="tabular">
                {{ data.input.filename }}, {{ data.input.width }} × {{ data.input.height }} px
              </dd>
            </dl>

            <div class="reopen">
              <UiButton
                v-if="data.output"
                variant="primary"
                :disabled="opening || editor.isRunning"
                @click="openInEditor(data, 'continue')"
              >
                Seguir editando el resultado
              </UiButton>
              <UiButton v-if="data.output" :disabled="opening" @click="openInEffects(data)">
                Aplicar efecto de color
              </UiButton>
              <UiButton
                :disabled="opening || editor.isRunning"
                @click="openInEditor(data, 'repeat')"
              >
                Repetir con otros ajustes
              </UiButton>
              <p v-if="editor.isRunning" class="muted hint">
                Hay una edición en curso en el editor.
              </p>
              <p v-if="openError" class="error" role="alert">{{ openError }}</p>
            </div>

            <a v-if="data.output" class="download" :href="assetUrl(data.output.id, true)" download>
              Descargar resultado
            </a>
          </UiPanel>
        </div>
      </template>
    </AsyncState>
  </div>
</template>

<style scoped>
.page {
  display: grid;
  gap: var(--space-4);
}

.back {
  justify-self: start;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  text-decoration: none;
}

.back:hover {
  color: var(--color-text);
}

.detail {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 22rem;
  gap: var(--space-4);
  align-items: start;
}

/* Same box-sizing trick as the editor: the comparator fits the stage at the image's ratio. */
.stage {
  display: grid;
  place-items: center;
  height: min(70vh, 40rem);
  padding: var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
  container-type: size;
}

.stage img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: var(--space-2) var(--space-4);
  font-size: var(--text-sm);
}

.facts dd {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  overflow-wrap: anywhere;
}

.error {
  color: var(--color-danger);
  font-size: var(--text-sm);
}

.download {
  display: inline-flex;
  justify-self: start;
  align-items: center;
  height: 2rem;
  padding: 0 var(--space-3);
  border-radius: var(--radius-control);
  background: var(--color-accent);
  color: var(--color-accent-contrast);
  font-size: var(--text-sm);
  font-weight: 500;
  text-decoration: none;
  white-space: nowrap;
}

@media (max-width: 960px) {
  .detail {
    grid-template-columns: 1fr;
  }
}

.reopen {
  display: grid;
  justify-items: start;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.hint {
  font-size: var(--text-xs);
}
</style>
