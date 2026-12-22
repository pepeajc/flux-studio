<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import TreatmentFields from '@/modules/batches/TreatmentFields.vue'
import {
  draftFromTreatment,
  emptyDraft,
  formatEstimate,
  treatmentFromDraft,
  treatmentSummary,
  type TreatmentDraft,
} from '@/modules/batches/treatment'
import { usePresetsStore } from '@/stores/presets'
import type { Preset } from '@/types/api'

const presets = usePresetsStore()

onMounted(() => void presets.load())

const MAX_NAME_LENGTH = 60

/** The open form: a new preset (`editingId` null) or an existing one. */
const formOpen = ref(false)
const editingId = ref<string | null>(null)
const name = ref('')
const draft = ref<TreatmentDraft | null>(null)
const formError = ref<string | null>(null)
const confirmingId = ref<string | null>(null)

function openNew() {
  if (!presets.defaults) return
  editingId.value = null
  name.value = ''
  draft.value = emptyDraft(presets.defaults)
  formError.value = null
  formOpen.value = true
}

function openEdit(preset: Preset) {
  if (!presets.defaults) return
  editingId.value = preset.id
  name.value = preset.name
  draft.value = draftFromTreatment(preset, presets.savedPalettes, presets.defaults)
  formError.value = null
  formOpen.value = true
}

function closeForm() {
  formOpen.value = false
  draft.value = null
}

async function submit() {
  if (!draft.value) return
  const treatment = treatmentFromDraft(draft.value, presets.savedPalettes)
  if (!treatment) {
    formError.value = 'Elige un ángulo, un efecto de color o los dos.'
    return
  }
  formError.value = null
  const saved = await presets.save({ name: name.value.trim(), ...treatment }, editingId.value)
  if (saved) closeForm()
}

async function confirmRemove(id: string) {
  if (confirmingId.value !== id) {
    confirmingId.value = id
    return
  }
  confirmingId.value = null
  await presets.remove(id)
}
</script>

<template>
  <div class="page">
    <div class="head">
      <p class="muted intro">
        Un preset junta un ángulo de cámara y un efecto de color con nombre. ContentCreator lo elige
        al mandar las imágenes de un artículo y cada <RouterLink to="/lotes">lote</RouterLink>
        guarda su propia copia.
      </p>
      <UiButton
        variant="primary"
        :disabled="!presets.defaults"
        @click="formOpen ? closeForm() : openNew()"
      >
        {{ formOpen ? 'Cancelar' : 'Nuevo preset' }}
      </UiButton>
    </div>

    <form
      v-if="formOpen && draft"
      class="form"
      :aria-label="editingId ? 'Editar preset' : 'Nuevo preset'"
      @submit.prevent="submit"
    >
      <div class="field">
        <label for="preset-name" class="label">Nombre</label>
        <input
          id="preset-name"
          v-model="name"
          type="text"
          required
          :maxlength="MAX_NAME_LENGTH"
          placeholder="Por ejemplo: Portada NBA"
        />
      </div>
      <TreatmentFields
        v-model="draft"
        id-prefix="preset"
        :palettes="presets.palettes"
        :saved="presets.savedPalettes"
        :disabled="presets.saving"
      />
      <p v-if="editingId" class="muted hint">Los lotes ya creados conservan su copia.</p>
      <p v-if="formError || presets.saveError" class="error" role="alert">
        {{ formError ?? presets.saveError }}
      </p>
      <div class="actions">
        <UiButton type="submit" variant="primary" :disabled="presets.saving || !name.trim()">
          {{ presets.saving ? 'Guardando…' : editingId ? 'Guardar cambios' : 'Crear preset' }}
        </UiButton>
        <UiButton variant="ghost" @click="closeForm">Cancelar</UiButton>
      </div>
    </form>

    <AsyncState
      :state="presets.state"
      :is-empty="(items) => items.length === 0"
      loading-text="Cargando los presets…"
      @retry="presets.load"
    >
      <template #empty>
        <div class="empty">
          <p class="title">Aún no hay presets</p>
          <p class="muted">Crea el primero con el botón de arriba.</p>
        </div>
      </template>

      <template #default="{ data }">
        <p v-if="presets.deleteError" class="error" role="alert">{{ presets.deleteError }}</p>
        <ul class="list">
          <li v-for="preset in data" :key="preset.id" class="card">
            <div class="info">
              <p class="name">
                {{ preset.name }}
                <UiBadge v-if="preset.uses_angle_engine" tone="warning">Ángulo</UiBadge>
              </p>
              <p class="muted summary">
                {{ treatmentSummary(preset, presets.palettes, presets.savedPalettes) }}
              </p>
              <p class="muted hint">
                {{ formatEstimate(preset.estimated_seconds_per_image) }} por imagen
              </p>
            </div>
            <div class="actions">
              <UiButton :disabled="!presets.defaults" @click="openEdit(preset)">Editar</UiButton>
              <UiButton
                variant="ghost"
                :disabled="presets.deletingId === preset.id"
                @click="confirmRemove(preset.id)"
              >
                {{ confirmingId === preset.id ? '¿Borrar?' : 'Borrar' }}
              </UiButton>
            </div>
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

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
}

.intro {
  max-width: 60ch;
  font-size: var(--text-sm);
}

.form {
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

.actions {
  display: flex;
  gap: var(--space-2);
}

.list {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.info {
  display: grid;
  gap: var(--space-1);
}

.name {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-weight: 600;
}

.summary {
  font-size: var(--text-sm);
}

.hint {
  font-size: var(--text-xs);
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
