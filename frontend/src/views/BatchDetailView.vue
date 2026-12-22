<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import TreatmentFields from '@/modules/batches/TreatmentFields.vue'
import {
  batchStatusLabel,
  draftFromTreatment,
  formatEstimate,
  isBatchActive,
  itemStatusLabel,
  statusTone,
  treatmentFromDraft,
  treatmentSummary,
  type TreatmentDraft,
} from '@/modules/batches/treatment'
import { assetUrl } from '@/services/api'
import { useBatchesStore } from '@/stores/batches'
import { usePresetsStore } from '@/stores/presets'
import type { Batch, BatchItem } from '@/types/api'
import { formatDateTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const batches = useBatchesStore()
const presets = usePresetsStore()

const batchId = () => String(route.params.id)

onMounted(() => {
  void batches.open(batchId())
  void presets.load()
})
watch(
  () => route.params.id,
  (id) => id && void batches.open(String(id)),
)
onUnmounted(() => batches.close())

const confirmingDelete = ref(false)

/** «Retocar»: the image being edited and its form, starting from what it was run with. */
const retouchId = ref<string | null>(null)
const draft = ref<TreatmentDraft | null>(null)
const retouchError = ref<string | null>(null)

function openRetouch(batch: Batch, item: BatchItem) {
  if (!presets.defaults) return
  retouchId.value = item.id
  retouchError.value = null
  draft.value = draftFromTreatment(
    item.override ?? batch.preset,
    presets.savedPalettes,
    presets.defaults,
  )
}

function closeRetouch() {
  retouchId.value = null
  draft.value = null
}

async function applyRetouch(itemId: string) {
  if (!draft.value) return
  const override = treatmentFromDraft(draft.value, presets.savedPalettes)
  if (!override) {
    retouchError.value = 'Elige un ángulo, un efecto de color o los dos.'
    return
  }
  if (await batches.rerun(itemId, override)) closeRetouch()
}

async function rerunWithPreset(itemId: string) {
  if (await batches.rerun(itemId, null)) closeRetouch()
}

async function remove(id: string) {
  if (!confirmingDelete.value) {
    confirmingDelete.value = true
    return
  }
  confirmingDelete.value = false
  if (await batches.remove(id)) await router.push('/lotes')
}

const itemTone = statusTone
const isItemActive = (item: BatchItem) => item.status === 'queued' || item.status === 'running'
</script>

<template>
  <div class="page">
    <RouterLink to="/lotes" class="back">← Lotes</RouterLink>

    <AsyncState
      :state="batches.current"
      loading-text="Cargando el lote…"
      @retry="batches.open(batchId())"
    >
      <template #default="{ data }">
        <header class="head">
          <div class="title-block">
            <h1 class="title">{{ data.label ?? data.preset.name }}</h1>
            <p class="muted meta">
              Preset «{{ data.preset.name }}»:
              {{ treatmentSummary(data.preset, presets.palettes, presets.savedPalettes) }}
            </p>
            <p class="muted meta">
              {{ formatDateTime(data.created_at) }}
              <template v-if="data.source"> · desde {{ data.source }}</template>
            </p>
          </div>
          <div class="status">
            <UiBadge :tone="statusTone[data.status]" dot>
              {{ batchStatusLabel[data.status] }}
            </UiBadge>
            <span class="tabular">{{ data.done }}/{{ data.total }} listas</span>
            <span v-if="data.failed" class="tabular danger">{{ data.failed }} con fallo</span>
            <span v-if="data.estimated_seconds_remaining" class="muted tabular">
              Quedan {{ formatEstimate(data.estimated_seconds_remaining) }} (estimado)
            </span>
          </div>
          <div class="actions">
            <UiButton
              v-if="isBatchActive(data.status)"
              :disabled="batches.busy"
              @click="batches.cancel(data.id)"
            >
              Cancelar lote
            </UiButton>
            <UiButton v-else variant="ghost" :disabled="batches.busy" @click="remove(data.id)">
              {{ confirmingDelete ? '¿Borrar el lote y sus imágenes?' : 'Borrar lote' }}
            </UiButton>
          </div>
        </header>

        <p v-if="batches.actionError" class="error" role="alert">{{ batches.actionError }}</p>

        <ul class="grid">
          <li v-for="item in data.items" :key="item.id" class="card">
            <div class="pair">
              <figure>
                <img :src="assetUrl(item.input_thumbnail_id)" alt="Antes" loading="lazy" />
                <figcaption class="muted">Antes</figcaption>
              </figure>
              <figure>
                <img
                  v-if="item.output_thumbnail_id"
                  :src="assetUrl(item.output_thumbnail_id)"
                  alt="Después"
                  loading="lazy"
                />
                <div v-else class="placeholder muted">{{ itemStatusLabel[item.status] }}</div>
                <figcaption class="muted">Después</figcaption>
              </figure>
            </div>

            <div class="row">
              <span class="ref" :title="item.external_ref">{{ item.external_ref }}</span>
              <UiBadge :tone="itemTone[item.status]" dot>{{
                itemStatusLabel[item.status]
              }}</UiBadge>
            </div>
            <p
              v-if="item.status === 'running' && item.step && item.total_steps"
              class="muted small tabular"
            >
              Paso {{ item.step }} de {{ item.total_steps }}
            </p>
            <p v-if="item.override" class="muted small">
              Retocada:
              {{ treatmentSummary(item.override, presets.palettes, presets.savedPalettes) }}
            </p>
            <p v-if="item.error_message" class="error small">{{ item.error_message }}</p>

            <div class="actions">
              <a
                v-if="item.output_asset_id"
                class="link"
                :href="assetUrl(item.output_asset_id, true)"
              >
                Descargar
              </a>
              <RouterLink
                v-if="item.generation_id"
                class="link"
                :to="`/history/${item.generation_id}`"
              >
                En el historial
              </RouterLink>
              <UiButton
                v-if="retouchId !== item.id"
                variant="ghost"
                :disabled="isItemActive(item) || !presets.defaults"
                @click="openRetouch(data, item)"
              >
                Retocar esta imagen
              </UiButton>
            </div>

            <form
              v-if="retouchId === item.id && draft"
              class="retouch"
              aria-label="Retocar esta imagen"
              @submit.prevent="applyRetouch(item.id)"
            >
              <TreatmentFields
                v-model="draft"
                :id-prefix="`retouch-${item.id}`"
                :palettes="presets.palettes"
                :saved="presets.savedPalettes"
                :disabled="batches.rerunningId !== null"
              />
              <p class="muted small">El resultado nuevo sustituye al anterior.</p>
              <p v-if="retouchError" class="error small" role="alert">{{ retouchError }}</p>
              <div class="actions">
                <UiButton type="submit" variant="primary" :disabled="batches.rerunningId !== null">
                  Aplicar a esta imagen
                </UiButton>
                <UiButton
                  :disabled="batches.rerunningId !== null"
                  @click="rerunWithPreset(item.id)"
                >
                  Repetir con el preset
                </UiButton>
                <UiButton variant="ghost" @click="closeRetouch">Cancelar</UiButton>
              </div>
            </form>
          </li>
        </ul>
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
  font-size: var(--text-sm);
}

.head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: var(--space-3) var(--space-4);
  align-items: start;
}

.title-block {
  display: grid;
  gap: var(--space-1);
}

.title {
  margin: 0;
  font-size: var(--text-xl);
}

.meta {
  font-size: var(--text-sm);
}

.status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
  font-size: var(--text-sm);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.head .actions {
  grid-column: 2;
  grid-row: 1;
  justify-content: flex-end;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(20rem, 1fr));
  gap: var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

.card {
  display: grid;
  align-content: start;
  gap: var(--space-2);
  padding: var(--space-3);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.pair {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-2);
}

figure {
  display: grid;
  gap: var(--space-1);
  margin: 0;
}

figure img,
.placeholder {
  width: 100%;
  aspect-ratio: 4 / 3;
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  object-fit: contain;
}

.placeholder {
  display: grid;
  place-items: center;
  font-size: var(--text-xs);
}

figcaption {
  font-size: var(--text-xs);
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.ref {
  overflow: hidden;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.small {
  font-size: var(--text-xs);
}

.link {
  font-size: var(--text-sm);
}

.retouch {
  display: grid;
  gap: var(--space-3);
  padding-top: var(--space-3);
  border-top: 1px solid var(--color-line);
}

.error {
  color: var(--color-danger);
  font-size: var(--text-sm);
}

.danger {
  color: var(--color-danger);
}
</style>
