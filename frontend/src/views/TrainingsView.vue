<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiPanel from '@/components/ui/UiPanel.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import {
  formatNumber,
  jobIsActive,
  modeLabel,
  progressLabel,
  trainingStatus,
} from '@/modules/lora/labels'
import { useDatasetsStore } from '@/stores/datasets'
import { trainingErrorHint, useTrainingsStore } from '@/stores/trainings'
import { formatBytes, formatDateTime } from '@/utils/format'
import type { DatasetMode, TrainingCreatePayload, TrainingResponse } from '@/types/api'

const trainings = useTrainingsStore()
const datasets = useDatasetsStore()

onMounted(() => {
  void trainings.refresh()
  void trainings.loadBases()
  void datasets.refresh()
})

// ---- Launch form (backend defaults mirror the verified M4 benchmarks).

const creating = ref(false)

const datasetId = ref('')
const baseId = ref('')
const rank = ref(16)
const learningRate = ref(0.0001)
const numEpochs = ref(100)
const batchSize = ref(1)
const maxResolution = ref('512')
const saveFrequency = ref(50)
const seedText = ref('')

const resolutionOptions = [
  { value: '256', label: '256 px' },
  { value: '512', label: '512 px' },
  { value: '1024', label: '1024 px' },
]

const datasetChoices = computed(() => {
  const state = datasets.page
  return state.status === 'success' ? state.data : []
})
const chosenDataset = computed(() =>
  datasetChoices.value.find((dataset) => dataset.id === datasetId.value),
)

const baseChoices = computed(() => {
  const state = trainings.baseList
  if (state.status !== 'success') return []
  const wantsEdit = chosenDataset.value?.mode === 'edit'
  return state.data.filter((base) => !wantsEdit || base.supports_edit)
})

const canSubmit = computed(
  () =>
    datasetId.value !== '' &&
    baseId.value !== '' &&
    baseChoices.value.some((base) => base.id === baseId.value && base.installed),
)

function toggleForm() {
  creating.value = !creating.value
  trainings.launchError = null
}

async function submit() {
  const payload: TrainingCreatePayload = {
    dataset_id: datasetId.value,
    base_model: baseId.value,
    rank: rank.value,
    learning_rate: learningRate.value,
    num_epochs: numEpochs.value,
    batch_size: batchSize.value,
    max_resolution: Number(maxResolution.value),
    seed: seedText.value === '' ? null : Number(seedText.value),
    save_frequency: saveFrequency.value,
  }
  const ok = await trainings.launch(payload)
  if (ok) creating.value = false
}

// ---- Row actions.

/** Two-step delete confirmation, per row. */
const confirmingId = ref<string | null>(null)

function hint(run: TrainingResponse): string {
  return run.job.error ? (trainingErrorHint[run.job.error.kind] ?? '') : ''
}

function confirmRemove() {
  const runId = confirmingId.value
  confirmingId.value = null
  if (runId) void trainings.remove(runId)
}

function datasetName(run: TrainingResponse): string {
  const state = datasets.page
  return state.status === 'success'
    ? (state.data.find((dataset) => dataset.id === run.dataset_id)?.name ?? run.dataset_id)
    : run.dataset_id
}

function baseLabel(run: TrainingResponse): string {
  return trainings.baseInfo(run.base_model)?.label ?? run.base_model
}

function recipeLabel(run: TrainingResponse): string {
  const parts = [
    `rank ${run.rank}`,
    `LR ${run.learning_rate}`,
    `${formatNumber(run.num_epochs)} épocas`,
    `${run.max_resolution} px`,
    `seed ${run.seed}`,
  ]
  return parts.join(' · ')
}

function modeBadgeLabel(mode: DatasetMode): string {
  return modeLabel[mode]
}
</script>

<template>
  <div class="page">
    <div class="head">
      <p v-if="trainings.total > 0" class="count muted tabular">
        {{ trainings.total }} {{ trainings.total === 1 ? 'entrenamiento' : 'entrenamientos' }}
      </p>
      <span v-else aria-hidden="true"></span>
      <UiButton variant="primary" @click="toggleForm">
        {{ creating ? 'Cancelar' : 'Nuevo entrenamiento' }}
      </UiButton>
    </div>

    <UiPanel v-if="creating" title="Nuevo entrenamiento">
      <form class="launch" aria-label="Nuevo entrenamiento" @submit.prevent="submit">
        <div class="field">
          <label for="launch-dataset" class="label">Dataset</label>
          <select id="launch-dataset" v-model="datasetId" required>
            <option value="" disabled :selected="datasetId === ''">Elige un dataset</option>
            <option v-for="dataset in datasetChoices" :key="dataset.id" :value="dataset.id">
              {{ dataset.name }} ({{ dataset.item_count }} imágenes ·
              {{ modeBadgeLabel(dataset.mode) }})
            </option>
          </select>
          <p v-if="datasetChoices.length === 0" class="muted hint">
            No hay datasets todavía: crea uno en
            <RouterLink to="/lora/datasets">Datasets</RouterLink>.
          </p>
        </div>

        <div class="field">
          <span id="launch-base" class="label">Base</span>
          <UiSegmented
            v-if="baseChoices.length > 0"
            v-model="baseId"
            :options="baseChoices.map((base) => ({ value: base.id, label: base.label }))"
            label="Base entrenable"
            name="launch-base"
          />
          <p v-if="trainings.baseList.status === 'success'" class="muted hint">
            {{
              chosenDataset?.mode === 'edit'
                ? 'La edición solo se entrena sobre el base (el destilado no admite modo edición).'
                : 'El destilado es más rápido; el base es el único que admite LoRAs de edición.'
            }}
          </p>
        </div>

        <div class="knobs">
          <div class="field">
            <label for="launch-rank" class="label">Rank</label>
            <input
              id="launch-rank"
              v-model.number="rank"
              class="number"
              type="number"
              min="1"
              max="128"
              step="1"
              required
            />
          </div>
          <div class="field">
            <label for="launch-lr" class="label">Learning rate</label>
            <input
              id="launch-lr"
              v-model.number="learningRate"
              class="number"
              type="number"
              min="0.000001"
              max="1"
              step="any"
              required
            />
          </div>
          <div class="field">
            <label for="launch-epochs" class="label">Épocas</label>
            <input
              id="launch-epochs"
              v-model.number="numEpochs"
              class="number"
              type="number"
              min="1"
              max="2000"
              step="1"
              required
            />
          </div>
          <div class="field">
            <label for="launch-batch" class="label">Batch</label>
            <input
              id="launch-batch"
              v-model.number="batchSize"
              class="number"
              type="number"
              min="1"
              max="8"
              step="1"
              required
            />
          </div>
          <div class="field">
            <label for="launch-checkpoint" class="label">Checkpoint cada</label>
            <input
              id="launch-checkpoint"
              v-model.number="saveFrequency"
              class="number"
              type="number"
              min="1"
              max="1000"
              step="1"
              required
            />
            <span class="muted hint-inline">pasos</span>
          </div>
        </div>

        <div class="field">
          <span id="launch-resolution" class="label">Resolución</span>
          <UiSegmented
            v-model="maxResolution"
            :options="resolutionOptions"
            label="Resolución de entrenamiento"
            name="launch-resolution"
          />
        </div>

        <div class="field">
          <label for="launch-seed" class="label">
            Semilla <span class="muted">(opcional)</span>
          </label>
          <input
            id="launch-seed"
            v-model="seedText"
            class="number"
            type="number"
            min="0"
            step="1"
            placeholder="aleatoria"
          />
        </div>

        <p v-if="trainings.launchError" class="error" role="alert">
          {{ trainings.launchError }}
        </p>
        <div class="actions">
          <UiButton type="submit" variant="primary" :disabled="!canSubmit || trainings.launching">
            {{ trainings.launching ? 'Lanzando…' : 'Lanzar entrenamiento' }}
          </UiButton>
          <UiButton variant="ghost" @click="toggleForm">Cancelar</UiButton>
        </div>
      </form>
    </UiPanel>

    <p v-if="trainings.cancelError" class="error" role="alert">{{ trainings.cancelError }}</p>
    <p v-if="trainings.deleteError" class="error" role="alert">{{ trainings.deleteError }}</p>

    <AsyncState
      :state="trainings.page"
      :is-empty="(items) => items.length === 0"
      loading-text="Cargando los entrenamientos…"
      @retry="trainings.refresh"
    >
      <template #empty>
        <div class="empty">
          <p class="title">Aún no hay entrenamientos</p>
          <p class="muted">
            Un entrenamiento ajusta un LoRA sobre un dataset: cada paso aprende un poco de tus
            imágenes y cada checkpoint guarda un punto reanudable. Prepara un dataset en
            <RouterLink to="/lora/datasets">Datasets</RouterLink> y lanza el primero con el botón de
            arriba.
          </p>
        </div>
      </template>

      <template #default="{ data }">
        <div class="list">
          <article v-for="run in data" :key="run.id" class="run">
            <div class="run-main">
              <p class="run-title">
                <span class="name">{{ datasetName(run) }}</span>
                <UiBadge>{{ modeBadgeLabel(run.mode) }}</UiBadge>
                <UiBadge :tone="trainingStatus(run).tone" dot>{{
                  trainingStatus(run).label
                }}</UiBadge>
                <span v-if="progressLabel(run)" class="muted tabular">{{
                  progressLabel(run)
                }}</span>
              </p>
              <p class="muted meta">
                {{ baseLabel(run) }}
                <span aria-hidden="true">·</span>
                <span class="tabular">{{ recipeLabel(run) }}</span>
                <span aria-hidden="true">·</span>
                <span class="tabular">{{ formatDateTime(run.created_at) }}</span>
              </p>
              <p v-if="run.job.error" class="error">
                {{ run.job.error.message }}
                <span class="muted">{{ hint(run) }}</span>
              </p>
              <p v-else-if="run.latest_checkpoint" class="muted meta tabular">
                Checkpoint en el paso {{ formatNumber(run.latest_checkpoint.step) }}
              </p>
              <p v-if="run.adapter" class="muted meta">
                Adaptador listo · {{ formatBytes(run.adapter.size_bytes) }} · rank
                {{ formatNumber(run.adapter.rank) }} · {{ run.adapter.license }}
              </p>
            </div>

            <div class="run-actions">
              <UiButton
                v-if="jobIsActive(run.job.status)"
                :disabled="trainings.cancellingId === run.id"
                @click="trainings.cancel(run.id)"
              >
                {{ trainings.cancellingId === run.id ? 'Cancelando…' : 'Cancelar' }}
              </UiButton>
              <template v-else>
                <UiButton
                  v-if="run.job.status === 'completed' && run.latest_checkpoint"
                  :disabled="trainings.launching"
                  @click="trainings.resume(run.id)"
                >
                  Reanudar
                </UiButton>
                <template v-if="confirmingId === run.id">
                  <span class="confirm-text">¿Borrar el run?</span>
                  <UiButton
                    variant="ghost"
                    class="danger"
                    :disabled="trainings.deletingId === run.id"
                    @click="confirmRemove"
                  >
                    {{ trainings.deletingId === run.id ? 'Borrando…' : 'Sí, borrar' }}
                  </UiButton>
                  <UiButton variant="ghost" @click="confirmingId = null">No</UiButton>
                </template>
                <UiButton v-else variant="ghost" @click="confirmingId = run.id">Borrar</UiButton>
              </template>
            </div>
          </article>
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

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-2);
}

.count {
  font-size: var(--text-sm);
}

.launch {
  display: grid;
  gap: var(--space-4);
}

.field {
  display: grid;
  gap: var(--space-2);
}

.label {
  font-size: var(--text-sm);
  font-weight: 600;
}

select {
  width: 100%;
  max-width: 26rem;
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-md);
}

.number {
  width: 8rem;
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-sm);
  text-align: right;
}

.knobs {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-4);
}

.hint {
  font-size: var(--text-xs);
}

.hint-inline {
  font-size: var(--text-xs);
}

.actions {
  display: flex;
  gap: var(--space-2);
}

.list {
  display: grid;
  gap: var(--space-3);
}

.run {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.run-main {
  display: grid;
  gap: var(--space-1);
  min-width: 0;
}

.run-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-md);
  font-weight: 600;
}

.run-title .name {
  overflow-wrap: anywhere;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.run-actions {
  display: flex;
  flex-shrink: 0;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--space-2);
}

.confirm-text {
  font-size: var(--text-xs);
}

.danger {
  color: var(--color-danger);
}

.error {
  color: var(--color-danger);
  font-size: var(--text-sm);
}

.empty {
  display: grid;
  gap: var(--space-2);
  max-width: 60ch;
  padding: var(--space-5);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.empty .title {
  font-size: var(--text-lg);
  font-weight: 600;
}
</style>
