<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterLink } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { LORA_SCALE, MAX_PROMPT_LENGTH, useEditorStore } from '@/stores/editor'
import { useLorasStore } from '@/stores/loras'
import { formatDateTime } from '@/utils/format'
import { MODEL_PREFERENCES } from './engineResolution'
import { CAMERA_ANGLES, cameraAngleLabel, preferenceLabel } from './labels'
import {
  clampParameter,
  engineLimitsHint,
  fixedParametersSummary,
  MAX_SEED,
  randomSeed,
  type EditorParameterSpec,
} from './parameters'

const editor = useEditorStore()
const loras = useLorasStore()

onMounted(() => void loras.load())

// With a LoRA the adapter fixes the engine, so the preference cannot be changed.
const preferenceOptions = computed(() =>
  MODEL_PREFERENCES.map((value) => ({
    value,
    label: preferenceLabel[value],
    disabled: editor.selectedLora !== null || editor.isRunning,
  })),
)

function setLoraScale(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  editor.loraScale = Math.min(LORA_SCALE.max, Math.max(LORA_SCALE.min, value))
}

const adjustableSpecs = computed(() => editor.parameterSpecs.filter((spec) => spec.adjustable))
const fixedSummary = computed(() => fixedParametersSummary(editor.resolution.model))
const limitsHint = computed(() => engineLimitsHint(editor.resolution.model))

const randomSeedEnabled = computed({
  get: () => editor.parameters.seed === null,
  set: (random: boolean) => {
    editor.parameters.seed = random ? null : randomSeed()
  },
})

function setSeed(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  editor.parameters.seed = Number.isInteger(value)
    ? Math.min(MAX_SEED, Math.max(0, value))
    : editor.parameters.seed
}

function setNumber(spec: EditorParameterSpec, event: Event) {
  editor.parameters[spec.key] = clampParameter(
    spec,
    Number((event.target as HTMLInputElement).value),
  )
}

const promptLength = computed(() => editor.prompt.length)
</script>

<template>
  <form class="sidebar" aria-label="Edición" @submit.prevent="editor.run">
    <div v-if="!editor.usesAngles" class="field">
      <label for="prompt" class="label">Instrucción</label>
      <textarea
        id="prompt"
        v-model="editor.prompt"
        rows="5"
        :maxlength="MAX_PROMPT_LENGTH"
        :disabled="editor.isRunning"
        placeholder="Por ejemplo: cambia el cielo por un atardecer y deja a la persona igual"
        @keydown.meta.enter.prevent="editor.run"
        @keydown.ctrl.enter.prevent="editor.run"
      />
      <p class="hint muted tabular">
        <span>⌘ + Intro para editar</span>
        <span>{{ promptLength }} / {{ MAX_PROMPT_LENGTH }}</span>
      </p>
    </div>

    <div class="field">
      <span id="engine-label" class="label">Motor</span>
      <UiSegmented
        v-model="editor.preference"
        :options="preferenceOptions"
        label="Motor"
        name="engine"
      />
      <p class="hint muted">{{ editor.resolution.reason }}</p>
      <p v-if="editor.resolution.simulated" class="notice">
        En desarrollo se usará el motor simulado: el resultado no es una edición real.
      </p>
      <p v-if="limitsHint" class="hint muted">{{ limitsHint }}</p>
    </div>

    <div v-if="editor.usesAngles" class="field">
      <label for="camera-angle" class="label">Ángulo de cámara</label>
      <select
        id="camera-angle"
        v-model="editor.cameraAngle"
        class="select"
        :disabled="editor.isRunning"
      >
        <option v-for="angle in CAMERA_ANGLES" :key="angle" :value="angle">
          {{ cameraAngleLabel[angle] }}
        </option>
      </select>
      <p class="hint muted">
        Gira la cámara y conserva la escena. No usa instrucción: para cambiar la luz, edita después
        el resultado con Fast o Quality.
      </p>
      <p class="notice">
        Tarda unos 13 minutos por edición y usa más memoria de la que tiene el equipo (swap): cierra
        otras aplicaciones antes.
      </p>
    </div>

    <div v-else class="field">
      <label for="lora" class="label">LoRA</label>
      <AsyncState
        :state="loras.loras"
        :is-empty="(list) => list.length === 0"
        loading-text="Cargando adaptadores…"
        @retry="loras.load"
      >
        <template #default="{ data }">
          <select id="lora" v-model="editor.loraId" class="select" :disabled="editor.isRunning">
            <option :value="null">Ninguno</option>
            <option v-for="lora in data" :key="lora.id" :value="lora.id">
              {{ lora.dataset_name }} · {{ formatDateTime(lora.created_at) }}
            </option>
          </select>
        </template>
        <template #empty>
          <p class="hint muted">
            <span>
              Aún no hay adaptadores. Entrena uno en
              <RouterLink :to="{ name: 'lora-trainings' }">Entrenamientos</RouterLink>.
            </span>
          </p>
        </template>
      </AsyncState>
      <template v-if="editor.selectedLora">
        <p class="hint muted">
          Entrenado sobre {{ editor.selectedLora.base_label }} · rango
          {{ editor.selectedLora.rank }}
        </p>
        <label for="lora-scale" class="label row">
          Intensidad
          <input
            class="number small tabular"
            type="number"
            :min="LORA_SCALE.min"
            :max="LORA_SCALE.max"
            :step="LORA_SCALE.step"
            :value="editor.loraScale"
            :disabled="editor.isRunning"
            aria-label="Intensidad, valor exacto"
            @change="setLoraScale"
          />
        </label>
        <input
          id="lora-scale"
          type="range"
          :min="LORA_SCALE.min"
          :max="LORA_SCALE.max"
          :step="LORA_SCALE.step"
          :value="editor.loraScale"
          :disabled="editor.isRunning"
          @input="setLoraScale"
        />
        <p class="hint muted">
          1 aplica el adaptador tal como se entrenó y 0 lo anula. Cambiar de adaptador o de
          intensidad recarga el motor.
        </p>
      </template>
    </div>

    <fieldset class="field">
      <legend class="label">Semilla</legend>
      <label class="check">
        <input v-model="randomSeedEnabled" type="checkbox" :disabled="editor.isRunning" />
        Aleatoria en cada edición
      </label>
      <input
        v-if="editor.parameters.seed !== null"
        class="number"
        type="number"
        min="0"
        :max="MAX_SEED"
        step="1"
        :value="editor.parameters.seed"
        :disabled="editor.isRunning"
        aria-label="Valor de la semilla"
        @change="setSeed"
      />
      <p class="hint muted">Con la misma semilla e instrucción se repite el resultado.</p>
    </fieldset>

    <details class="advanced">
      <summary>Ajustes avanzados</summary>
      <p v-if="fixedSummary" class="hint muted">
        El motor fija: {{ fixedSummary }}. Se aplican al ejecutar la edición.
      </p>
      <div v-for="spec in adjustableSpecs" :key="spec.key" class="field">
        <label :for="`param-${spec.key}`" class="label row">
          {{ spec.label }}
          <input
            class="number small tabular"
            type="number"
            :min="spec.min"
            :max="spec.max"
            :step="spec.step"
            :value="editor.parameters[spec.key]"
            :disabled="editor.isRunning"
            :aria-label="`${spec.label}, valor exacto`"
            @change="setNumber(spec, $event)"
          />
        </label>
        <input
          :id="`param-${spec.key}`"
          type="range"
          :min="spec.min"
          :max="spec.max"
          :step="spec.step"
          :value="editor.parameters[spec.key]"
          :disabled="editor.isRunning"
          @input="setNumber(spec, $event)"
        />
        <p class="hint muted">{{ spec.help }}</p>
      </div>
    </details>

    <p v-if="editor.ignoredParameters.length" class="notice" role="status">
      Este motor no usa: {{ editor.ignoredParameters.join(', ') }}. Se conservan por si cambias de
      motor.
    </p>

    <div class="actions">
      <UiButton type="submit" variant="primary" :disabled="editor.blockReason !== null">
        Editar imagen
      </UiButton>
      <p v-if="editor.blockReason && !editor.isRunning" class="hint muted">
        {{ editor.blockReason }}
      </p>
    </div>
  </form>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
  min-height: 0;
  overflow-y: auto;
  padding: var(--space-5) var(--space-4);
  border-left: 1px solid var(--color-line);
  background: var(--color-panel);
}

.field {
  display: grid;
  gap: var(--space-2);
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.label {
  padding: 0;
  font-size: var(--text-sm);
  font-weight: 600;
}

.label.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.hint {
  display: flex;
  justify-content: space-between;
  gap: var(--space-2);
  font-size: var(--text-xs);
}

.notice {
  padding: var(--space-2) var(--space-3);
  border-left: 2px solid var(--color-warning);
  background: var(--color-raised);
  font-size: var(--text-sm);
}

textarea,
.number,
.select {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-md);
}

textarea {
  resize: vertical;
  min-height: 6rem;
}

.number.small {
  width: 5rem;
  padding: var(--space-1) var(--space-2);
  font-size: var(--text-sm);
  font-weight: 400;
  text-align: right;
}

input[type='range'] {
  width: 100%;
  accent-color: var(--color-accent);
}

.check {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.check input {
  accent-color: var(--color-accent);
}

.advanced {
  display: grid;
  gap: var(--space-4);
}

.advanced summary {
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}

.advanced[open] summary {
  margin-bottom: var(--space-3);
}

.advanced .field + .field {
  margin-top: var(--space-4);
}

.actions {
  display: grid;
  gap: var(--space-2);
  margin-top: auto;
}

.actions :deep(.ui-button) {
  justify-content: center;
  height: 2.5rem;
}

:disabled {
  cursor: default;
  opacity: 0.6;
}
</style>
