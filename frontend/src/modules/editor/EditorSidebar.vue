<script setup lang="ts">
import { computed, onMounted } from 'vue'

import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { LORA_SCALE, MAX_PROMPT_LENGTH, useEditorStore } from '@/stores/editor'
import { SAVED_PREFIX, useEffectsStore } from '@/stores/effects'
import { useLorasStore } from '@/stores/loras'
import { formatDateTime } from '@/utils/format'
import { MODEL_PREFERENCES } from './engineResolution'
import { CAMERA_ANGLES, cameraAngleLabel, loraOptionLabel, preferenceLabel } from './labels'
import {
  clampParameter,
  engineLimitsHint,
  fixedParametersSummary,
  MAX_SEED,
  randomSeed,
  type EditorParameterSpec,
} from './parameters'
import { WORKING_SIDE_PRESETS } from './workingSize'

const editor = useEditorStore()
const loras = useLorasStore()
const effects = useEffectsStore()

const intensityLabel = computed(() => `${Math.round(editor.effectIntensity * 100)} %`)

function setEffectIntensity(event: Event) {
  const value = Number((event.target as HTMLInputElement).value)
  if (Number.isFinite(value)) editor.effectIntensity = Math.min(1, Math.max(0, value))
}

onMounted(() => void loras.load())

const preferenceOptions = computed(() =>
  MODEL_PREFERENCES.map((value) => ({
    value,
    label: preferenceLabel[value],
    disabled: editor.isRunning,
  })),
)

// Adapters are optional and advanced: the section only exists when there is one to pick.
const availableLoras = computed(() => (loras.loras.status === 'success' ? loras.loras.data : []))
const showLora = computed(() => !editor.usesAngles && availableLoras.value.length > 0)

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

function setWorkingSide(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  editor.workingSideMode = value === 'auto' ? 'auto' : Number(value)
}

const promptLength = computed(() => editor.prompt.length)
</script>

<template>
  <form class="sidebar" aria-label="Edición" @submit.prevent="editor.run">
    <div class="field">
      <span id="engine-label" class="label">Motor</span>
      <div v-if="editor.selectedLora" class="notice lock" role="status">
        <p v-if="editor.resolution.model">
          {{ editor.resolution.model.name }}: lo fija el LoRA «{{
            editor.selectedLora.dataset_name
          }}», que solo funciona con su modelo base.
        </p>
        <p v-else>
          {{ editor.resolution.reason }} Lo fija el LoRA «{{ editor.selectedLora.dataset_name }}»,
          que solo funciona con su modelo base.
        </p>
        <UiButton :disabled="editor.isRunning" @click="editor.loraId = null">
          Quitar LoRA
        </UiButton>
      </div>
      <template v-else>
        <UiSegmented
          v-model="editor.preference"
          :options="preferenceOptions"
          label="Motor"
          name="engine"
        />
        <p class="hint muted">{{ editor.resolution.reason }}</p>
      </template>
      <p v-if="editor.resolution.simulated" class="notice">
        En desarrollo se usará el motor simulado: el resultado no es una edición real.
      </p>
      <p v-if="editor.preference === 'cloud' && !editor.selectedLora" class="notice">
        La edición se ejecuta en Cloudflare Workers AI: la imagen sale de este equipo. La cuota
        gratuita es de 10.000 neuronas al día (~57 ediciones a 1024²); la referencia se reduce a
        menos de 512 px y la salida mantiene el tamaño de trabajo.
      </p>
      <p v-if="limitsHint" class="hint muted">{{ limitsHint }}</p>
    </div>

    <div class="field">
      <label for="working-side" class="label">Tamaño de trabajo</label>
      <select
        id="working-side"
        class="select"
        :value="editor.workingSideMode"
        :disabled="editor.isRunning"
        @change="setWorkingSide"
      >
        <option value="auto">
          Automático{{
            editor.workingSideSuggestion ? ` (${editor.workingSideSuggestion} px)` : ''
          }}
        </option>
        <option v-for="side in WORKING_SIDE_PRESETS" :key="side" :value="side">
          {{ side }} px
        </option>
      </select>
      <p v-if="editor.image" class="hint muted tabular">
        <span>Original {{ editor.image.width }} × {{ editor.image.height }} px</span>
        <span v-if="editor.workingSide">Se procesa a {{ editor.workingSide }} px</span>
      </p>
      <p class="hint muted">
        La edición usa una copia reducida para tardar menos; el original se conserva sin cambios.
      </p>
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
        Tarda unos 8–17 minutos por edición, según el tamaño y la memoria libre: usa más de la que
        tiene el equipo (swap). Cierra otras aplicaciones antes.
      </p>
    </div>

    <template v-else>
      <div class="field">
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
    </template>

    <fieldset class="field">
      <legend class="label">Efecto de color</legend>
      <label class="check">
        <input
          type="checkbox"
          :checked="editor.effectEnabled"
          :disabled="editor.isRunning"
          @change="editor.setEffectEnabled(($event.target as HTMLInputElement).checked)"
        />
        Aplicar al resultado
      </label>
      <template v-if="editor.effectEnabled">
        <select
          class="select"
          :value="editor.effectPalette"
          :disabled="editor.isRunning"
          aria-label="Paleta del efecto"
          @change="editor.selectEffectPalette(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="palette in effects.palettes" :key="palette.id" :value="palette.id">
            {{ palette.name }}
          </option>
          <optgroup v-if="effects.savedPalettes.length > 0" label="Mis paletas">
            <option
              v-for="saved in effects.savedPalettes"
              :key="saved.id"
              :value="`${SAVED_PREFIX}${saved.id}`"
            >
              {{ saved.name }}
            </option>
          </optgroup>
        </select>
        <p v-if="editor.effectPreviewError" class="muted hint" role="alert">
          {{ editor.effectPreviewError }}
        </p>
        <p v-else class="muted hint">
          {{
            editor.effectPreviewBusy
              ? 'Preparando la vista previa…'
              : 'Lo ves sobre tu foto en «Con efecto».'
          }}
        </p>
        <label for="effect-intensity" class="label row">
          Intensidad
          <span class="tabular">{{ intensityLabel }}</span>
        </label>
        <input
          id="effect-intensity"
          type="range"
          min="0"
          max="1"
          step="0.05"
          :value="editor.effectIntensity"
          :disabled="editor.isRunning"
          @input="setEffectIntensity"
        />
        <label class="check">
          <input v-model="editor.effectFocus" type="checkbox" :disabled="editor.isRunning" />
          Foco de luz en la cara principal
        </label>
        <label class="check">
          <input v-model="editor.effectProtect" type="checkbox" :disabled="editor.isRunning" />
          Proteger al jugador principal
        </label>
      </template>
      <p class="hint muted">
        Se aplica al resultado con cualquier motor. Para ajustar la foto con más detalle, usa
        Efectos.
      </p>
    </fieldset>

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
      <div v-if="showLora" class="field">
        <label for="lora" class="label">Adaptador LoRA (opcional)</label>
        <p class="hint muted">
          Ajusta el estilo o el contenido del motor con lo que aprendió en un entrenamiento. No es
          un motor: solo funciona con su modelo base.
        </p>
        <select id="lora" v-model="editor.loraId" class="select" :disabled="editor.isRunning">
          <option :value="null">Ninguno</option>
          <option v-for="lora in availableLoras" :key="lora.id" :value="lora.id">
            {{ loraOptionLabel(lora) }}
          </option>
        </select>
        <template v-if="editor.selectedLora">
          <p class="hint muted">
            Rango {{ editor.selectedLora.rank }} · entrenado el
            {{ formatDateTime(editor.selectedLora.created_at) }}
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

.notice.lock {
  display: grid;
  justify-items: start;
  gap: var(--space-2);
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
