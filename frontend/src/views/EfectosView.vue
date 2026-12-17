<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import ImagePickerButton from '@/modules/editor/ImagePickerButton.vue'
import { CUSTOM_PALETTE, useEffectsStore } from '@/stores/effects'
import { FOCUS_RATIO, MAX_BATCH, MAX_FOCI, type EffectPalette } from '@/types/api'

const store = useEffectsStore()
const showOriginal = ref(false)
const preview = useTemplateRef<HTMLElement>('preview')
const shown = useTemplateRef<HTMLImageElement>('shown')

// Markers sit over the photo itself, not over the whole preview panel: the photo is
// letterboxed, so its on-screen box is measured and the 0..1 points are mapped onto it.
interface Marker {
  left: string
  top: string
  selected?: boolean
}
const spotMarkers = ref<Marker[]>([])
/** Dim rings on detected faces no spotlight sits on, so it is clear where a click snaps to. */
const faceMarkers = ref<Marker[]>([])
let resizeObserver: ResizeObserver | null = null

function updateMarker() {
  const img = shown.value
  const panel = preview.value
  const photo = img?.getBoundingClientRect()
  const box = panel?.getBoundingClientRect()
  if (!store.focusEnabled || !photo || !box || photo.width === 0 || photo.height === 0) {
    spotMarkers.value = []
    faceMarkers.value = []
    return
  }
  const at = (x: number, y: number): Marker => ({
    left: `${photo.left - box.left + x * photo.width}px`,
    top: `${photo.top - box.top + y * photo.height}px`,
  })
  spotMarkers.value = store.foci.map((spot, index) => ({
    ...at(spot.x, spot.y),
    selected: index === store.selectedFocus,
  }))
  const occupied = (face: { x: number; y: number }) =>
    store.foci.some((spot) => Math.abs(spot.x - face.x) < 1e-6 && Math.abs(spot.y - face.y) < 1e-6)
  faceMarkers.value = store.faces
    .filter((face) => !occupied(face))
    .map((face) => at(face.x, face.y))
}

function placeFocus(event: MouseEvent) {
  if (!store.focusEnabled) return
  const photo = (event.currentTarget as HTMLElement).getBoundingClientRect()
  if (photo.width === 0 || photo.height === 0) return
  store.moveFocus(
    (event.clientX - photo.left) / photo.width,
    (event.clientY - photo.top) / photo.height,
  )
}

onMounted(() => {
  void store.load()
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(updateMarker)
    if (preview.value) resizeObserver.observe(preview.value)
  }
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  store.release()
})

const viewOptions = [
  { value: 'result', label: 'Resultado' },
  { value: 'original', label: 'Original' },
]
const view = computed({
  get: () => (showOriginal.value ? 'original' : 'result'),
  set: (value: string) => (showOriginal.value = value === 'original'),
})

const shownUrl = computed(() => (showOriginal.value ? store.image?.url : store.previewUrl) ?? null)

watch(
  () =>
    [
      store.focusEnabled,
      JSON.stringify(store.foci),
      store.selectedFocus,
      store.faces,
      shownUrl.value,
    ] as const,
  () => void nextTick(updateMarker),
)

const sizeLabel = computed(() =>
  store.image ? `${store.image.width} × ${store.image.height} px` : '',
)

const focusHint = computed(() => {
  switch (store.suggestion?.source) {
    case 'face':
      return 'Colocado en la cara principal. Haz clic en la foto para moverlo.'
    case 'saliency':
      return 'No se detectó ninguna cara: está en el centro de la acción. Haz clic en la foto para moverlo.'
    case 'center':
      return 'No se detectó nada: está en una posición por defecto. Haz clic en la foto para moverlo.'
    default:
      return 'Haz clic en la foto para colocarlo.'
  }
})

const paletteName = ref('')

async function savePalette() {
  if (await store.saveCurrent(paletteName.value)) paletteName.value = ''
}

function savedGradient(colors: { shadows: string; midtones: string; highlights: string }): string {
  return `linear-gradient(to right, ${colors.shadows}, ${colors.midtones} 60%, ${colors.highlights})`
}

/**
 * The shape slider is logarithmic so the circle sits in the middle: left stretches the glow
 * upwards, right stretches it sideways (the store keeps the plain width/height ratio).
 */
const shape = computed({
  get: () => Math.log2(store.focusRatio),
  set: (value: number) => {
    store.focusRatio = Math.min(FOCUS_RATIO.max, Math.max(FOCUS_RATIO.min, 2 ** value))
  },
})
const shapeLabel = computed(() => {
  const ratio = store.focusRatio
  if (Math.abs(shape.value) < 0.05) return 'redondo'
  return ratio > 1 ? 'alargado a los lados' : 'alargado hacia arriba'
})

const intensityLabel = computed(() => `${Math.round(store.intensity * 100)} %`)

function gradient(palette: EffectPalette): string {
  const stops = palette.stops.map((stop) => `${stop.color} ${Math.round(stop.position * 100)}%`)
  return `linear-gradient(to right, ${stops.join(', ')})`
}

const customGradient = computed(
  () =>
    `linear-gradient(to right, ${store.customColors.shadows}, ${store.customColors.midtones} 60%, ${store.customColors.highlights})`,
)

const downloadName = computed(() => {
  const base = (store.image?.file.name ?? 'imagen').replace(/\.[^.]+$/, '')
  return `${base}-efecto-${store.paletteId || 'color'}.png`
})

function download() {
  if (store.previewUrl === null) return
  const link = document.createElement('a')
  link.href = store.previewUrl
  link.download = downloadName.value
  link.click()
}

const batchInput = useTemplateRef<HTMLInputElement>('batchInput')

function pickBatch(event: Event) {
  const input = event.target as HTMLInputElement
  store.addBatchFiles(Array.from(input.files ?? []))
  input.value = '' // the same photos can be chosen again after removing them
}

const batchLabel = computed(() => {
  const count = store.batchFiles.length
  return count === 1 ? '1 foto' : `${count} fotos`
})

async function downloadBatch() {
  const zip = await store.renderBatch()
  if (zip === null) return
  const url = URL.createObjectURL(zip)
  const link = document.createElement('a')
  link.href = url
  link.download = `efectos-${store.paletteId || 'color'}.zip`
  link.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="page">
    <AsyncState :state="store.palettesState" loading-text="Cargando paletas…" @retry="store.load">
      <div class="layout">
        <section class="stage" aria-label="Vista previa del efecto">
          <div ref="preview" class="preview" :class="{ rendering: store.rendering }">
            <img
              v-if="shownUrl"
              ref="shown"
              :src="shownUrl"
              :alt="showOriginal ? 'Foto original' : 'Foto con el efecto'"
              :class="{ placing: store.focusEnabled }"
              @load="updateMarker"
              @click="placeFocus"
            />
            <span
              v-for="(other, index) in shownUrl ? faceMarkers : []"
              :key="`face-${index}`"
              class="focus-marker other"
              :style="other"
              aria-hidden="true"
            />
            <span
              v-for="(spot, index) in shownUrl ? spotMarkers : []"
              :key="`spot-${index}`"
              class="focus-marker"
              :class="{ selected: spot.selected && spotMarkers.length > 1 }"
              :style="{ left: spot.left, top: spot.top }"
              aria-hidden="true"
            >
              <template v-if="spotMarkers.length > 1">{{ index + 1 }}</template>
            </span>
            <p v-if="!shownUrl && !store.rendering" class="muted">
              Elige una foto para ver el efecto con la paleta seleccionada.
            </p>
          </div>
          <div class="stage-foot">
            <p class="muted tabular">{{ sizeLabel }}</p>
            <span v-if="store.rendering" class="spinner" aria-hidden="true" />
            <span v-else class="spacer" />
            <p v-if="store.renderError" class="error" role="alert">
              {{ store.renderError }}
              <UiButton variant="ghost" @click="store.render">Reintentar</UiButton>
            </p>
          </div>
        </section>

        <aside class="controls">
          <div class="field">
            <ImagePickerButton variant="primary" @select="store.setFile">
              {{ store.image ? 'Cambiar foto' : 'Elegir foto' }}
            </ImagePickerButton>
            <p v-if="store.loadError" class="error" role="alert">{{ store.loadError }}</p>
            <p v-else class="muted hint">PNG, JPEG, WebP o AVIF, hasta 50 MB.</p>
          </div>

          <div class="field">
            <span class="label">Paleta</span>
            <div class="palettes" role="radiogroup" aria-label="Paleta de color">
              <button
                v-for="palette in store.palettes"
                :key="palette.id"
                type="button"
                role="radio"
                class="palette"
                :class="{ selected: store.paletteId === palette.id }"
                :aria-checked="store.paletteId === palette.id"
                @click="store.select(palette.id)"
              >
                <span class="swatch" :style="{ background: gradient(palette) }" />
                <span class="palette-name">{{ palette.name }}</span>
              </button>
              <button
                type="button"
                role="radio"
                class="palette"
                :class="{ selected: store.isCustom }"
                :aria-checked="store.isCustom"
                @click="store.select(CUSTOM_PALETTE)"
              >
                <span class="swatch" :style="{ background: customGradient }" />
                <span class="palette-name">Personalizada</span>
              </button>
            </div>
          </div>

          <div v-if="store.savedPalettes.length > 0" class="field">
            <span class="label">Mis paletas</span>
            <ul class="saved" aria-label="Paletas guardadas">
              <li v-for="saved in store.savedPalettes" :key="saved.id" class="saved-item">
                <button
                  type="button"
                  class="palette"
                  :class="{ selected: store.activeSavedId === saved.id }"
                  :aria-pressed="store.activeSavedId === saved.id"
                  @click="store.select(`saved:${saved.id}`)"
                >
                  <span class="swatch" :style="{ background: savedGradient(saved.colors) }" />
                  <span class="palette-name">{{ saved.name }}</span>
                </button>
                <button
                  type="button"
                  class="saved-delete"
                  :aria-label="`Borrar la paleta ${saved.name}`"
                  @click="store.deleteSaved(saved.id)"
                >
                  ×
                </button>
              </li>
            </ul>
          </div>

          <div v-if="store.isCustom" class="field">
            <span class="label">Tus tres colores</span>
            <div class="colors">
              <label class="color">
                <span class="muted">Sombras</span>
                <input
                  v-model="store.customColors.shadows"
                  type="color"
                  aria-label="Color de las sombras"
                />
              </label>
              <label class="color">
                <span class="muted">Medios</span>
                <input
                  v-model="store.customColors.midtones"
                  type="color"
                  aria-label="Color de los medios"
                />
              </label>
              <label class="color">
                <span class="muted">Luces</span>
                <input
                  v-model="store.customColors.highlights"
                  type="color"
                  aria-label="Color de las luces"
                />
              </label>
            </div>
            <form class="save-form" @submit.prevent="savePalette">
              <input
                v-model="paletteName"
                class="save-name"
                type="text"
                maxlength="40"
                placeholder="Nombre de la paleta"
                aria-label="Nombre de la paleta"
              />
              <UiButton type="submit" :disabled="paletteName.trim() === ''">Guardar</UiButton>
            </form>
            <p v-if="store.saveError" class="error" role="alert">{{ store.saveError }}</p>
            <p v-else class="muted hint">
              Guarda estos colores y su intensidad para usarlos también en el editor.
            </p>
          </div>

          <div class="field">
            <label for="efecto-intensity" class="label">
              Intensidad <span class="muted tabular">{{ intensityLabel }}</span>
            </label>
            <input
              id="efecto-intensity"
              v-model.number="store.intensity"
              type="range"
              min="0"
              max="1"
              step="0.01"
            />
            <p class="muted hint">0 % deja la foto como está; 100 % solo ve el degradado.</p>
          </div>

          <div class="field">
            <label for="efecto-protect" class="label">
              Proteger al jugador
              <span class="muted tabular">{{ Math.round(store.protectSubject * 100) }} %</span>
            </label>
            <input
              id="efecto-protect"
              v-model.number="store.protectSubject"
              type="range"
              min="0"
              max="1"
              step="0.05"
            />
            <p class="muted hint">
              El jugador principal conserva sus colores y el efecto solo cambia el resto. Si no se
              detecta a nadie, se aplica a toda la foto. El foco de luz sí lo ilumina.
            </p>
          </div>

          <div class="field">
            <label class="check">
              <input v-model="store.focusEnabled" type="checkbox" />
              <span class="label">Foco de luz</span>
            </label>
            <template v-if="store.focusEnabled">
              <div class="spots" role="group" aria-label="Focos">
                <button
                  v-for="(_, index) in store.foci"
                  :key="index"
                  type="button"
                  class="spot"
                  :class="{ selected: store.selectedFocus === index }"
                  :aria-pressed="store.selectedFocus === index"
                  @click="store.selectFocus(index)"
                >
                  Foco {{ index + 1 }}
                </button>
                <UiButton
                  variant="ghost"
                  :disabled="store.foci.length >= MAX_FOCI"
                  @click="store.addFocus"
                >
                  + Añadir
                </UiButton>
                <UiButton
                  v-if="store.foci.length > 1"
                  variant="ghost"
                  @click="store.removeFocus(store.selectedFocus)"
                >
                  Quitar este
                </UiButton>
              </div>
              <p class="muted hint">{{ focusHint }}</p>
              <label for="efecto-focus-size" class="label">
                Tamaño <span class="muted tabular">{{ Math.round(store.focusSize * 100) }} %</span>
              </label>
              <input
                id="efecto-focus-size"
                v-model.number="store.focusSize"
                type="range"
                min="0.05"
                max="0.6"
                step="0.01"
              />
              <label for="efecto-focus-strength" class="label">
                Fuerza
                <span class="muted tabular">{{ Math.round(store.focusStrength * 100) }} %</span>
              </label>
              <input
                id="efecto-focus-strength"
                v-model.number="store.focusStrength"
                type="range"
                min="0"
                max="1"
                step="0.01"
              />
              <label for="efecto-focus-shape" class="label">
                Forma <span class="muted">{{ shapeLabel }}</span>
              </label>
              <input
                id="efecto-focus-shape"
                v-model.number="shape"
                type="range"
                min="-2"
                max="2"
                step="0.1"
              />
              <div class="color-row">
                <label class="color">
                  <span class="muted">Color del foco</span>
                  <input v-model="store.focusColor" type="color" aria-label="Color del foco" />
                </label>
                <UiButton
                  variant="ghost"
                  :disabled="store.focusColor.toLowerCase() === '#ffffff'"
                  @click="store.focusColor = '#ffffff'"
                >
                  Blanco
                </UiButton>
              </div>
              <div class="focus-actions">
                <UiButton v-if="store.faces.length > 1" variant="ghost" @click="store.nextFace">
                  Otra cara ({{ (store.activeFace ?? -1) + 1 || '–' }}/{{ store.faces.length }})
                </UiButton>
                <UiButton
                  variant="ghost"
                  :disabled="store.suggestion === null"
                  @click="store.resetFocus"
                >
                  Volver a la cara principal
                </UiButton>
              </div>
            </template>
          </div>

          <div v-if="store.image" class="field">
            <span class="label">Ver</span>
            <UiSegmented
              v-model="view"
              :options="viewOptions"
              label="Resultado u original"
              name="efecto-view"
            />
          </div>

          <UiButton variant="primary" :disabled="!store.previewUrl" @click="download">
            Descargar PNG
          </UiButton>
          <div class="field batch">
            <span class="label">Varias fotos a la vez</span>
            <input
              ref="batchInput"
              type="file"
              multiple
              hidden
              accept="image/png,image/jpeg,image/webp,image/avif"
              @change="pickBatch"
            />
            <div class="focus-actions">
              <UiButton :disabled="store.batchBusy" @click="batchInput?.click()">
                Elegir fotos
              </UiButton>
              <UiButton
                v-if="store.batchFiles.length > 0"
                variant="ghost"
                :disabled="store.batchBusy"
                @click="store.clearBatch"
              >
                Vaciar
              </UiButton>
            </div>
            <ul v-if="store.batchFiles.length > 0" class="batch-list" aria-label="Fotos del lote">
              <li v-for="(file, index) in store.batchFiles" :key="`${file.name}-${index}`">
                <span class="batch-name">{{ file.name }}</span>
                <button
                  type="button"
                  class="saved-delete"
                  :aria-label="`Quitar ${file.name} del lote`"
                  :disabled="store.batchBusy"
                  @click="store.removeBatchFile(index)"
                >
                  ×
                </button>
              </li>
            </ul>
            <UiButton
              v-if="store.batchFiles.length > 0"
              variant="primary"
              :disabled="store.batchBusy"
              @click="downloadBatch"
            >
              {{ store.batchBusy ? 'Preparando el ZIP…' : `Descargar ZIP (${batchLabel})` }}
            </UiButton>
            <p v-if="store.batchError" class="error" role="alert">{{ store.batchError }}</p>
            <p v-else class="muted hint">
              Hasta {{ MAX_BATCH }} fotos con la paleta, intensidad y foco actuales; el foco va a la
              cara principal de cada una.
            </p>
          </div>

          <p class="muted hint">
            El efecto se calcula al momento con la brillantez de la foto y no se guarda: la descarga
            va directa y conserva el tamaño original.
          </p>
        </aside>
      </div>
    </AsyncState>
  </div>
</template>

<style scoped>
.page {
  height: 100%;
  padding: var(--space-4) var(--space-5);
}

.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 19rem;
  gap: var(--space-5);
  height: 100%;
  min-height: 0;
}

.stage {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto;
  gap: var(--space-2);
  min-height: 0;
}

.preview {
  display: grid;
  grid-template-rows: minmax(0, 1fr);
  grid-template-columns: minmax(0, 1fr);
  place-items: center;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  padding: var(--space-3);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
}

.preview img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
  transition: opacity var(--duration-fast) ease;
}

.preview {
  position: relative;
}

.preview img.placing {
  cursor: crosshair;
}

.focus-marker {
  position: absolute;
  width: 1.5rem;
  height: 1.5rem;
  margin: -0.75rem 0 0 -0.75rem;
  border: 2px solid #fff;
  border-radius: 50%;
  box-shadow: 0 0 0 1px rgb(0 0 0 / 55%);
  pointer-events: none;
}

.focus-marker {
  display: grid;
  place-items: center;
  color: #fff;
  font-size: var(--text-xs);
  text-shadow: 0 0 2px rgb(0 0 0 / 80%);
}

.focus-marker.selected {
  border-width: 3px;
}

.spots {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  align-items: center;
}

.spot {
  height: 2rem;
  padding: 0 var(--space-3);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.spot.selected {
  border-color: var(--color-accent);
}

.focus-marker.other {
  width: 1rem;
  height: 1rem;
  margin: -0.5rem 0 0 -0.5rem;
  border-width: 1px;
  opacity: 0.7;
}

.focus-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.check {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  cursor: pointer;
}

.preview.rendering img {
  opacity: 0.65;
}

.stage-foot {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 2rem;
  font-size: var(--text-sm);
}

.spacer {
  flex: 1;
}

.spinner {
  width: 0.875rem;
  height: 0.875rem;
  border: 2px solid var(--color-line);
  border-top-color: var(--color-text-muted);
  border-radius: 50%;
  animation: spin 800ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.controls {
  display: grid;
  align-content: start;
  gap: var(--space-4);
  padding: var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
  overflow-y: auto;
}

.field {
  display: grid;
  gap: var(--space-2);
}

.label {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-sm);
  font-weight: 600;
}

.palettes {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-2);
}

.palette {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-xs);
  text-align: left;
  cursor: pointer;
}

.palette.selected {
  border-color: var(--color-text);
  box-shadow: 0 0 0 1px var(--color-text);
}

.swatch {
  display: block;
  height: 1.25rem;
  border-radius: 3px;
}

.color-row {
  display: flex;
  align-items: flex-end;
  gap: var(--space-3);
}

.color-row .color {
  flex: 1;
}

.colors {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--space-2);
}

.color {
  display: grid;
  gap: var(--space-1);
  font-size: var(--text-xs);
}

input[type='color'] {
  width: 100%;
  height: 2rem;
  padding: 0;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  cursor: pointer;
}

input[type='range'] {
  width: 100%;
}

.hint {
  font-size: var(--text-xs);
}

.error {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--color-danger);
  font-size: var(--text-sm);
}

.stage-foot .error {
  margin-left: auto;
}

@media (max-width: 960px) {
  .page {
    height: auto;
    overflow-y: auto;
  }

  .layout {
    grid-template-columns: 1fr;
    height: auto;
  }

  .preview img {
    max-height: 60vh;
  }
}

.saved {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.saved-item {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: var(--space-2);
  align-items: stretch;
}

.saved-delete {
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text-muted);
  padding: 0 var(--space-3);
  cursor: pointer;
}

.saved-delete:hover {
  color: var(--color-text);
}

.save-form {
  display: flex;
  gap: var(--space-2);
  margin-top: var(--space-2);
}

.save-name {
  flex: 1;
  min-width: 0;
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-sm);
}

.batch-list {
  display: grid;
  gap: var(--space-1);
  max-height: 10rem;
  padding: 0;
  margin: 0;
  overflow: auto;
  list-style: none;
  font-size: var(--text-sm);
}

.batch-list li {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.batch-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
