<script setup lang="ts">
import { computed } from 'vue'

import { CAMERA_ANGLES, cameraAngleLabel } from '@/modules/editor/labels'
import type { CameraAngle, EffectPalette, SavedPalette } from '@/types/api'
import { OWN_COLORS, SAVED_PREFIX, type TreatmentDraft } from './treatment'

/** Angle and colour-effect controls of a preset or of a «Retocar» (B-40). */
const props = defineProps<{
  idPrefix: string
  palettes: readonly EffectPalette[]
  saved: readonly SavedPalette[]
  disabled?: boolean
}>()

const draft = defineModel<TreatmentDraft>({ required: true })

function patch(change: Partial<TreatmentDraft>) {
  draft.value = { ...draft.value, ...change }
}

function onPalette(value: string) {
  const palette = props.palettes.find((p) => p.id === value)
  const saved = value.startsWith(SAVED_PREFIX)
    ? props.saved.find((p) => `${SAVED_PREFIX}${p.id}` === value)
    : undefined
  patch({
    palette: value,
    colors: saved?.colors ?? (value === OWN_COLORS ? draft.value.colors : null),
    intensity: palette?.intensity ?? saved?.intensity ?? draft.value.intensity,
  })
}

const percent = (value: number) => `${Math.round(value * 100)} %`
const ownLabel = computed(() => {
  const c = draft.value.colors
  return c ? `Colores propios (${c.shadows}, ${c.midtones}, ${c.highlights})` : 'Colores propios'
})
const id = (name: string) => `${props.idPrefix}-${name}`
</script>

<template>
  <div class="fields">
    <div class="field">
      <label :for="id('angle')" class="label">Ángulo de cámara</label>
      <select
        :id="id('angle')"
        class="select"
        :value="draft.angle ?? ''"
        :disabled="disabled"
        @change="
          patch({
            angle: (($event.target as HTMLSelectElement).value || null) as CameraAngle | null,
          })
        "
      >
        <option value="">Sin cambio de ángulo</option>
        <option v-for="angle in CAMERA_ANGLES" :key="angle" :value="angle">
          {{ cameraAngleLabel[angle] }}
        </option>
      </select>
      <p v-if="draft.angle" class="hint warning">
        El motor de ángulos tarda unos 8–17 min por imagen en este Mac y ocupa la cola mientras
        tanto.
      </p>
    </div>

    <fieldset class="field">
      <legend class="label">Efecto de color</legend>
      <label class="check">
        <input
          type="checkbox"
          :checked="draft.effectOn"
          :disabled="disabled"
          @change="patch({ effectOn: ($event.target as HTMLInputElement).checked })"
        />
        Aplicar efecto de color
      </label>
      <template v-if="draft.effectOn">
        <select
          class="select"
          :value="draft.palette"
          :disabled="disabled"
          aria-label="Paleta del efecto"
          @change="onPalette(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="palette in palettes" :key="palette.id" :value="palette.id">
            {{ palette.name }}
          </option>
          <optgroup v-if="saved.length > 0" label="Mis paletas">
            <option v-for="item in saved" :key="item.id" :value="`${SAVED_PREFIX}${item.id}`">
              {{ item.name }}
            </option>
          </optgroup>
          <option v-if="draft.palette === OWN_COLORS" :value="OWN_COLORS">{{ ownLabel }}</option>
        </select>

        <label :for="id('intensity')" class="label row">
          Intensidad <span class="tabular">{{ percent(draft.intensity) }}</span>
        </label>
        <input
          :id="id('intensity')"
          type="range"
          min="0"
          max="1"
          step="0.05"
          :value="draft.intensity"
          :disabled="disabled"
          @input="patch({ intensity: Number(($event.target as HTMLInputElement).value) })"
        />

        <label class="check">
          <input
            type="checkbox"
            :checked="draft.focusOn"
            :disabled="disabled"
            @change="patch({ focusOn: ($event.target as HTMLInputElement).checked })"
          />
          Foco de luz en la cara principal de cada imagen
        </label>
        <template v-if="draft.focusOn">
          <label :for="id('focus-size')" class="label row">
            Tamaño del foco <span class="tabular">{{ percent(draft.focusSize) }}</span>
          </label>
          <input
            :id="id('focus-size')"
            type="range"
            min="0.05"
            max="1"
            step="0.05"
            :value="draft.focusSize"
            :disabled="disabled"
            @input="patch({ focusSize: Number(($event.target as HTMLInputElement).value) })"
          />
          <label :for="id('focus-strength')" class="label row">
            Fuerza del foco <span class="tabular">{{ percent(draft.focusStrength) }}</span>
          </label>
          <input
            :id="id('focus-strength')"
            type="range"
            min="0"
            max="1"
            step="0.05"
            :value="draft.focusStrength"
            :disabled="disabled"
            @input="patch({ focusStrength: Number(($event.target as HTMLInputElement).value) })"
          />
          <label :for="id('focus-color')" class="label row">
            Color del foco
            <input
              :id="id('focus-color')"
              type="color"
              :value="draft.focusColor"
              :disabled="disabled"
              @input="patch({ focusColor: ($event.target as HTMLInputElement).value })"
            />
          </label>
        </template>

        <label :for="id('protect')" class="label row">
          Proteger al jugador <span class="tabular">{{ percent(draft.protectSubject) }}</span>
        </label>
        <input
          :id="id('protect')"
          type="range"
          min="0"
          max="1"
          step="0.05"
          :value="draft.protectSubject"
          :disabled="disabled"
          @input="patch({ protectSubject: Number(($event.target as HTMLInputElement).value) })"
        />
      </template>
    </fieldset>
  </div>
</template>

<style scoped>
.fields {
  display: grid;
  gap: var(--space-4);
}

.field {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  border: 0;
}

.label {
  font-size: var(--text-sm);
  font-weight: 600;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.check {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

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

.hint {
  font-size: var(--text-xs);
}

.warning {
  color: var(--color-warning);
}
</style>
