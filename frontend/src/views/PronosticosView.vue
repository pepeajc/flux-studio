<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { pronosticoLogoUrl } from '@/services/api'
import { usePronosticosStore } from '@/stores/pronosticos'
import type { PronosticoTeamsResponse } from '@/types/api'

const store = usePronosticosStore()

onMounted(() => {
  void store.load()
  store.resumeBatch()
})
onBeforeUnmount(() => store.release())

const aspectOptions = computed(() =>
  store.aspects.map((item) => ({ value: item.id, label: item.label })),
)

const splitOptions = computed(() =>
  store.splits.map((item) => ({ value: item.id, label: item.label })),
)

const sizeLabel = computed(() =>
  store.selectedAspect ? `${store.selectedAspect.width} × ${store.selectedAspect.height} px` : '',
)

const teamName = (slug: string | null) =>
  store.availableTeams.find((team) => team.slug === slug)?.name ?? slug ?? ''

const previewAlt = computed(() =>
  store.left && store.right
    ? `Pronóstico ${teamName(store.left)} contra ${teamName(store.right)}`
    : 'Pronóstico',
)

const downloadName = computed(() =>
  store.left && store.right
    ? `${store.left}-vs-${store.right}-${store.aspect.replace(':', 'x')}.png`
    : 'pronostico.png',
)

const previewHint = computed(() =>
  store.left !== null && store.left === store.right
    ? 'Elige dos equipos distintos.'
    : 'Elige dos equipos para ver el pronóstico.',
)

const fewerThanTwo = (data: PronosticoTeamsResponse) =>
  data.teams.filter((team) => team.has_logo).length < 2

const modeOptions = [
  { value: 'single' as const, label: 'Una pareja' },
  { value: 'batch' as const, label: 'Lote' },
]

const batchPercent = computed(() =>
  store.batch && store.batch.total > 0
    ? Math.round((store.batch.done / store.batch.total) * 100)
    : 0,
)

const batchStatusText = computed(() => {
  const batch = store.batch
  if (!batch) return ''
  switch (batch.status) {
    case 'running':
      return `Generando… ${batch.done} de ${batch.total}`
    case 'completed':
      return `Listo: ${batch.total} imágenes`
    case 'cancelled':
      return `Cancelado a las ${batch.done} de ${batch.total}`
    default:
      return 'El lote falló'
  }
})

async function downloadBatch() {
  const zip = await store.downloadBatch()
  if (zip === null) return
  const url = URL.createObjectURL(zip)
  const link = document.createElement('a')
  link.href = url
  link.download = `pronosticos-${store.aspect.replace(':', 'x')}.zip`
  link.click()
  URL.revokeObjectURL(url)
}

function download() {
  if (store.previewUrl === null) return
  const link = document.createElement('a')
  link.href = store.previewUrl
  link.download = downloadName.value
  link.click()
}
</script>

<template>
  <div class="page">
    <AsyncState
      :state="store.teams"
      :is-empty="fewerThanTwo"
      loading-text="Cargando equipos…"
      empty-title="No hay logos instalados"
      empty-text="Copia los logos normalizados a storage/pronostico_logos con scripts/sync_pronostico_logos.py."
      @retry="store.load"
    >
      <div class="layout">
        <section class="stage" aria-label="Vista previa del pronóstico">
          <div v-if="store.mode === 'batch'" class="preview batch-stage">
            <p class="batch-title">
              {{ store.batch ? batchStatusText : 'Elige los equipos del lote' }}
            </p>
            <progress
              v-if="store.batch"
              :value="store.batch.done"
              :max="store.batch.total"
              :aria-label="`Progreso: ${batchPercent} %`"
            />
            <p v-if="!store.batch" class="muted">
              Se genera una imagen por cada pareja de los equipos marcados.
            </p>
          </div>
          <div v-else class="preview" :class="{ rendering: store.rendering }">
            <img v-if="store.previewUrl" :src="store.previewUrl" :alt="previewAlt" />
            <p v-else-if="!store.rendering" class="muted">{{ previewHint }}</p>
          </div>
          <div v-if="store.mode === 'single'" class="stage-foot">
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
          <UiSegmented
            v-model="store.mode"
            :options="modeOptions"
            label="Una pareja o un lote"
            name="pronostico-mode"
          />

          <template v-if="store.mode === 'batch'">
            <div class="field">
              <span class="label">
                Equipos
                <span class="muted tabular">
                  {{ store.batchTeams.length }} → {{ store.batchPairs }} parejas
                </span>
              </span>
              <div class="focus-actions">
                <UiButton
                  variant="ghost"
                  :disabled="store.batchRunning"
                  @click="store.selectAllBatchTeams(true)"
                >
                  Todos
                </UiButton>
                <UiButton
                  variant="ghost"
                  :disabled="store.batchRunning"
                  @click="store.selectAllBatchTeams(false)"
                >
                  Ninguno
                </UiButton>
              </div>
              <ul class="team-list" aria-label="Equipos del lote">
                <li v-for="team in store.availableTeams" :key="team.slug">
                  <label class="check">
                    <input
                      type="checkbox"
                      :checked="store.batchTeams.includes(team.slug)"
                      :disabled="store.batchRunning"
                      @change="store.toggleBatchTeam(team.slug)"
                    />
                    <img :src="pronosticoLogoUrl(team.slug)" alt="" aria-hidden="true" />
                    {{ team.name }}
                  </label>
                </li>
              </ul>
            </div>
          </template>

          <div v-if="store.mode === 'single'" class="field">
            <label for="pronostico-left" class="label">Equipo izquierdo</label>
            <div class="picker">
              <img
                v-if="store.left"
                :src="pronosticoLogoUrl(store.left)"
                alt=""
                aria-hidden="true"
              />
              <select id="pronostico-left" v-model="store.left">
                <option
                  v-for="team in store.availableTeams"
                  :key="team.slug"
                  :value="team.slug"
                  :disabled="team.slug === store.right"
                >
                  {{ team.name }}
                </option>
              </select>
            </div>
          </div>

          <UiButton v-if="store.mode === 'single'" variant="ghost" @click="store.swap">
            Intercambiar lados
          </UiButton>

          <div v-if="store.mode === 'single'" class="field">
            <label for="pronostico-right" class="label">Equipo derecho</label>
            <div class="picker">
              <img
                v-if="store.right"
                :src="pronosticoLogoUrl(store.right)"
                alt=""
                aria-hidden="true"
              />
              <select id="pronostico-right" v-model="store.right">
                <option
                  v-for="team in store.availableTeams"
                  :key="team.slug"
                  :value="team.slug"
                  :disabled="team.slug === store.left"
                >
                  {{ team.name }}
                </option>
              </select>
            </div>
          </div>

          <div class="field">
            <span class="label">Formato</span>
            <UiSegmented
              v-model="store.aspect"
              :options="aspectOptions"
              label="Formato de la imagen"
              name="pronostico-aspect"
            />
            <p class="muted hint">{{ sizeLabel }}</p>
          </div>

          <div class="field">
            <span class="label">Corte</span>
            <UiSegmented
              v-model="store.split"
              :options="splitOptions"
              label="Corte entre los colores"
              name="pronostico-split"
            />
          </div>

          <div class="field">
            <label class="check">
              <input v-model="store.gradient" type="checkbox" />
              <span class="label">Fondo degradado</span>
            </label>
            <p class="muted hint">
              Cada lado pasa de un tono más claro arriba a uno más oscuro abajo.
            </p>
          </div>

          <div class="field">
            <label for="pronostico-text" class="label">Texto central (opcional)</label>
            <textarea
              id="pronostico-text"
              v-model="store.text"
              rows="2"
              maxlength="80"
              placeholder="VS&#10;17 dic"
            />
            <div class="focus-actions">
              <UiButton variant="ghost" @click="store.text = 'VS'">Usar «VS»</UiButton>
              <UiButton v-if="store.text !== ''" variant="ghost" @click="store.text = ''">
                Quitar texto
              </UiButton>
            </div>
            <template v-if="store.text.trim() !== ''">
              <label class="slider">
                <span class="muted"
                  >Tamaño <span class="tabular">{{ store.textSize }} %</span></span
                >
                <input v-model.number="store.textSize" type="range" min="30" max="300" step="5" />
              </label>
              <label class="slider">
                <span class="muted">
                  Horizontal <span class="tabular">{{ store.textX }} %</span>
                </span>
                <input v-model.number="store.textX" type="range" min="-50" max="50" step="1" />
              </label>
              <label class="slider">
                <span class="muted"
                  >Vertical <span class="tabular">{{ store.textY }} %</span></span
                >
                <input v-model.number="store.textY" type="range" min="-50" max="50" step="1" />
              </label>
              <label class="color">
                <span class="muted">Color del texto</span>
                <input v-model="store.textColor" type="color" aria-label="Color del texto" />
              </label>
              <div>
                <UiButton variant="ghost" @click="store.resetTextPosition">
                  Centrar y tamaño original
                </UiButton>
              </div>
            </template>
            <p class="muted hint">
              Una línea por renglón (hasta 3). Se dibuja sobre los logos: ajusta tamaño y posición
              si los tapa.
            </p>
          </div>

          <div v-if="store.mode === 'single'" class="field">
            <span class="label">Colores de fondo</span>
            <div class="colors">
              <label class="color">
                <span class="muted">Izquierda</span>
                <input v-model="store.leftColor" type="color" aria-label="Color izquierdo" />
              </label>
              <label class="color">
                <span class="muted">Derecha</span>
                <input v-model="store.rightColor" type="color" aria-label="Color derecho" />
              </label>
            </div>
            <div>
              <UiButton variant="ghost" @click="store.resetColors">Restablecer colores</UiButton>
            </div>
            <p class="muted hint">
              Si no los cambias, se ajustan solos cuando los dos equipos se parecen.
            </p>
          </div>

          <template v-if="store.mode === 'batch'">
            <div class="field">
              <label class="check">
                <input v-model="store.bothOrders" type="checkbox" :disabled="store.batchRunning" />
                <span class="label">Incluir ambas órdenes (local/visitante)</span>
              </label>
              <p class="muted hint">Además de A-B se genera B-A: el doble de imágenes.</p>
            </div>
            <UiButton
              v-if="!store.batchRunning"
              variant="primary"
              :disabled="store.batchTeams.length < 2"
              @click="store.startBatch"
            >
              Generar lote
            </UiButton>
            <UiButton v-else @click="store.cancelBatch">Cancelar</UiButton>
            <UiButton
              v-if="store.batch?.status === 'completed'"
              variant="primary"
              :disabled="store.batchDownloading"
              @click="downloadBatch"
            >
              {{ store.batchDownloading ? 'Preparando la descarga…' : 'Descargar ZIP' }}
            </UiButton>
            <p v-if="store.batchError" class="error" role="alert">{{ store.batchError }}</p>
            <p v-else class="muted hint">
              Una imagen por pareja{{ store.bothOrders ? ' y orden' : ' (A-B, sin repetir B-A)' }},
              con los colores de cada equipo.
            </p>
          </template>
          <template v-else>
            <UiButton variant="primary" :disabled="!store.previewUrl" @click="download">
              Descargar PNG
            </UiButton>
          </template>
          <p v-if="store.mode === 'single'" class="muted hint">
            Los logos son marcas registradas y viven fuera del repositorio. La imagen se genera al
            momento y no se guarda: la descarga va directa.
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
  /* The implicit row used to grow with the image's intrinsic height (1800 px), which cut the
     portrait 3:5 preview. Track the container instead and let `max-height` scale the image. */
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
  font-size: var(--text-sm);
  font-weight: 600;
}

.picker {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.picker img {
  width: 2.5rem;
  height: 2.5rem;
  object-fit: contain;
  flex: none;
}

select {
  flex: 1;
  min-width: 0;
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-sm);
}

.colors {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-2);
}

.color {
  display: grid;
  gap: var(--space-1);
  font-size: var(--text-xs);
}

textarea {
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-sm);
  resize: vertical;
}

.slider {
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

.hint {
  font-size: var(--text-xs);
}

.error {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-left: auto;
  color: var(--color-danger);
  font-size: var(--text-sm);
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

.batch-stage {
  align-content: center;
  justify-items: center;
  gap: var(--space-3);
}

.batch-title {
  font-size: var(--text-lg);
  font-weight: 600;
}

.batch-stage progress {
  width: min(28rem, 80%);
}

.team-list {
  display: grid;
  gap: var(--space-1);
  max-height: 18rem;
  padding: 0;
  margin: 0;
  overflow: auto;
  list-style: none;
}

.team-list .check {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.team-list img {
  width: 1.25rem;
  height: 1.25rem;
  object-fit: contain;
}

.focus-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
