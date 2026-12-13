<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted } from 'vue'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { pronosticoLogoUrl } from '@/services/api'
import { usePronosticosStore } from '@/stores/pronosticos'
import type { PronosticoTeamsResponse } from '@/types/api'

const store = usePronosticosStore()

onMounted(() => void store.load())
onBeforeUnmount(() => store.releasePreview())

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
          <div class="preview" :class="{ rendering: store.rendering }">
            <img v-if="store.previewUrl" :src="store.previewUrl" :alt="previewAlt" />
            <p v-else-if="!store.rendering" class="muted">{{ previewHint }}</p>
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

          <UiButton variant="ghost" @click="store.swap">Intercambiar lados</UiButton>

          <div class="field">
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

          <UiButton variant="primary" :disabled="!store.previewUrl" @click="download">
            Descargar PNG
          </UiButton>
          <p class="muted hint">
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
</style>
