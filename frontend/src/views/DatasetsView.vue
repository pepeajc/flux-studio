<script setup lang="ts">
import { onMounted, ref } from 'vue'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import DatasetCard from '@/modules/lora/DatasetCard.vue'
import { useDatasetsStore } from '@/stores/datasets'
import type { DatasetMode } from '@/types/api'

const datasets = useDatasetsStore()

// Always fresh: trainings and other sessions may change datasets in the background.
onMounted(() => void datasets.refresh())

const MAX_NAME_LENGTH = 80
const MAX_NOTES_LENGTH = 500

/** Inline creation form; the store reloads the page on success. */
const creating = ref(false)
const name = ref('')
const mode = ref<DatasetMode>('txt2img')
const notes = ref('')

const modeOptions = [
  { value: 'txt2img' as DatasetMode, label: 'Texto a imagen' },
  { value: 'edit' as DatasetMode, label: 'Edición' },
]

function toggleForm() {
  creating.value = !creating.value
  name.value = ''
  mode.value = 'txt2img'
  notes.value = ''
}

async function submit() {
  const ok = await datasets.create(name.value.trim(), mode.value, notes.value.trim() || null)
  if (ok) creating.value = false
}
</script>

<template>
  <div class="page">
    <div class="head">
      <p v-if="datasets.total > 0" class="count muted tabular">
        {{ datasets.total }} {{ datasets.total === 1 ? 'dataset' : 'datasets' }}
      </p>
      <span v-else aria-hidden="true"></span>
      <UiButton variant="primary" @click="toggleForm">
        {{ creating ? 'Cancelar' : 'Nuevo dataset' }}
      </UiButton>
    </div>

    <form v-if="creating" class="create" aria-label="Nuevo dataset" @submit.prevent="submit">
      <div class="field">
        <label for="dataset-name" class="label">Nombre</label>
        <input
          id="dataset-name"
          v-model="name"
          type="text"
          required
          :maxlength="MAX_NAME_LENGTH"
          placeholder="Por ejemplo: retratos estudio"
        />
      </div>
      <div class="field">
        <span id="dataset-mode" class="label">Modo</span>
        <UiSegmented
          v-model="mode"
          :options="modeOptions"
          label="Modo del dataset"
          name="dataset-mode"
        />
        <p class="muted hint">
          {{
            mode === 'txt2img'
              ? 'Imágenes sueltas con su descripción, para generar desde cero.'
              : 'Contexto + resultado con la instrucción, para editar con el LoRA.'
          }}
        </p>
      </div>
      <div class="field">
        <label for="dataset-notes" class="label">
          Notas <span class="muted">(opcional)</span>
        </label>
        <input
          id="dataset-notes"
          v-model="notes"
          type="text"
          :maxlength="MAX_NOTES_LENGTH"
          placeholder="Qué caracteriza a este dataset"
        />
      </div>
      <p v-if="datasets.createError" class="error" role="alert">{{ datasets.createError }}</p>
      <div class="actions">
        <UiButton type="submit" variant="primary" :disabled="datasets.creating || !name.trim()">
          {{ datasets.creating ? 'Creando…' : 'Crear dataset' }}
        </UiButton>
        <UiButton variant="ghost" @click="toggleForm">Cancelar</UiButton>
      </div>
    </form>

    <AsyncState
      :state="datasets.page"
      :is-empty="(items) => items.length === 0"
      loading-text="Cargando los datasets…"
      @retry="datasets.refresh"
    >
      <template #empty>
        <div class="empty">
          <p class="title">Aún no hay datasets</p>
          <p class="muted">
            Un dataset es el conjunto de imágenes con las que se entrena un LoRA: en «Texto a
            imagen», imágenes con su descripción; en «Edición», el contexto y el resultado esperado
            con la instrucción. Crea el primero con el botón de arriba.
          </p>
        </div>
      </template>

      <template #default="{ data }">
        <p v-if="datasets.deleteError" class="error" role="alert">{{ datasets.deleteError }}</p>
        <div class="grid">
          <DatasetCard
            v-for="item in data"
            :key="item.id"
            :item="item"
            :deleting="datasets.deletingId === item.id"
            @remove="datasets.remove(item.id)"
          />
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

.create {
  display: grid;
  gap: var(--space-4);
  max-width: 34rem;
  padding: var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.field {
  display: grid;
  gap: var(--space-2);
}

.label {
  font-size: var(--text-sm);
  font-weight: 600;
}

input[type='text'] {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-md);
}

.hint {
  font-size: var(--text-xs);
}

.actions {
  display: flex;
  gap: var(--space-2);
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr));
  gap: var(--space-4);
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
