<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiPanel from '@/components/ui/UiPanel.vue'
import ImagePickerButton from '@/modules/editor/ImagePickerButton.vue'
import { modeLabel } from '@/modules/lora/labels'
import { api, assetUrl, toApiError } from '@/services/api'
import { useRemote } from '@/composables/useRemote'

const route = useRoute()
const datasetId = computed(() => String(route.params.id))

const dataset = useRemote(() => api.getDataset(datasetId.value))
const items = useRemote(async () => (await api.getDatasetItems(datasetId.value, 100, 0)).items)
watch(
  datasetId,
  () => {
    void dataset.load()
    void items.load()
  },
  { immediate: true },
)

const MAX_CAPTION_LENGTH = 1000
const isEdit = computed(() => {
  const state = dataset.state.value
  return state.status === 'success' && state.data.mode === 'edit'
})

/** Pending upload: the picked files (preview via object URL, revoked on replacement). */
const contextFile = ref<File | null>(null)
const targetFile = ref<File | null>(null)
const contextPreview = ref<string | null>(null)
const targetPreview = ref<string | null>(null)
const caption = ref('')
const adding = ref(false)
const addError = ref<string | null>(null)

function releasePreview(url: string | null) {
  if (url) URL.revokeObjectURL(url)
}

function pickContext(file: File) {
  releasePreview(contextPreview.value)
  contextFile.value = file
  contextPreview.value = URL.createObjectURL(file)
}

function pickTarget(file: File) {
  releasePreview(targetPreview.value)
  targetFile.value = file
  targetPreview.value = URL.createObjectURL(file)
}

async function submitItem() {
  if (adding.value || !targetFile.value || !caption.value.trim()) return
  adding.value = true
  addError.value = null
  const form = new FormData()
  form.append('image', targetFile.value, targetFile.value.name)
  form.append('caption', caption.value.trim())
  if (isEdit.value && contextFile.value) {
    form.append('context', contextFile.value, contextFile.value.name)
  }
  try {
    await api.addDatasetItem(datasetId.value, form)
    caption.value = ''
    targetFile.value = null
    contextFile.value = null
    releasePreview(targetPreview.value)
    releasePreview(contextPreview.value)
    targetPreview.value = null
    contextPreview.value = null
    await Promise.all([dataset.load(), items.load()])
  } catch (error) {
    addError.value = toApiError(error).message
  } finally {
    adding.value = false
  }
}

/** Item deletion: two steps per item, like the history grid. */
const deletingItemId = ref<string | null>(null)
const confirmingItemId = ref<string | null>(null)
const deleteError = ref<string | null>(null)

async function removeItem(itemId: string) {
  confirmingItemId.value = null
  if (deletingItemId.value !== null) return
  deletingItemId.value = itemId
  deleteError.value = null
  try {
    await api.deleteDatasetItem(datasetId.value, itemId)
    await Promise.all([dataset.load(), items.load()])
  } catch (error) {
    deleteError.value = toApiError(error).message
  } finally {
    deletingItemId.value = null
  }
}

/** Export to the mflux layout: shows how many images were written. */
const exporting = ref(false)
const exportMessage = ref<string | null>(null)

async function exportNow() {
  if (exporting.value) return
  exporting.value = true
  exportMessage.value = null
  try {
    const result = await api.exportDataset(datasetId.value)
    exportMessage.value = `Exportadas ${result.items} imágenes al layout de mflux.`
  } catch (error) {
    exportMessage.value = toApiError(error).message
  } finally {
    exporting.value = false
  }
}

/** Dataset deletion (two steps); goes back to the list on success. */
const confirmingDelete = ref(false)
const deletingDataset = ref(false)

async function removeDataset() {
  confirmingDelete.value = false
  if (deletingDataset.value) return
  deletingDataset.value = true
  try {
    await api.deleteDataset(datasetId.value)
    window.history.back()
  } catch (error) {
    deleteError.value = toApiError(error).message
  } finally {
    deletingDataset.value = false
  }
}
</script>

<template>
  <div class="page">
    <RouterLink to="/lora/datasets" class="back">← Datasets</RouterLink>

    <AsyncState
      :state="dataset.state.value"
      loading-text="Cargando el dataset…"
      @retry="dataset.load"
    >
      <template #default="{ data }">
        <div class="head">
          <div>
            <h2 class="title">{{ data.name }}</h2>
            <p class="meta muted">
              <UiBadge>{{ modeLabel[data.mode] }}</UiBadge>
              <span class="tabular">{{ data.item_count }} imágenes</span>
              <span v-if="data.notes" aria-hidden="true">·</span>
              <span v-if="data.notes">{{ data.notes }}</span>
            </p>
          </div>
          <div class="head-actions">
            <UiButton :disabled="exporting || data.item_count === 0" @click="exportNow">
              {{ exporting ? 'Exportando…' : 'Exportar a mflux' }}
            </UiButton>
            <UiButton variant="ghost" class="danger" @click="confirmingDelete = true">
              Borrar dataset
            </UiButton>
          </div>
        </div>

        <p v-if="confirmingDelete" class="confirm" role="alert">
          ¿Borrar el dataset con todas sus imágenes?
          <UiButton class="danger" :disabled="deletingDataset" @click="removeDataset">
            {{ deletingDataset ? 'Borrando…' : 'Sí, borrar todo' }}
          </UiButton>
          <UiButton variant="ghost" @click="confirmingDelete = false">No</UiButton>
        </p>
        <p v-if="exportMessage" class="notice" role="status">{{ exportMessage }}</p>

        <AsyncState
          :state="items.state.value"
          :is-empty="(list) => list.length === 0"
          loading-text="Cargando las imágenes…"
          @retry="items.load"
        >
          <template #empty>
            <div class="empty">
              <p class="title">Sin imágenes todavía</p>
              <p class="muted">
                {{
                  isEdit
                    ? 'Añade pares contexto → resultado con la instrucción que los conecta.'
                    : 'Añade imágenes con la descripción que las describe.'
                }}
              </p>
            </div>
          </template>

          <template #default="{ data }">
            <div class="grid">
              <figure v-for="item in data" :key="item.id" class="item">
                <div class="thumbs">
                  <img
                    v-if="item.context_thumbnail"
                    class="context"
                    :src="assetUrl(item.context_thumbnail.id)"
                    alt="Contexto"
                    loading="lazy"
                    draggable="false"
                  />
                  <img
                    class="target"
                    :src="assetUrl(item.target_thumbnail.id)"
                    alt="Objetivo"
                    loading="lazy"
                    draggable="false"
                  />
                </div>
                <figcaption class="caption">{{ item.caption }}</figcaption>
                <div class="overlay" :class="{ confirming: confirmingItemId === item.id }">
                  <template v-if="confirmingItemId === item.id">
                    <span class="confirm-text">¿Borrar?</span>
                    <UiButton
                      variant="ghost"
                      class="danger"
                      :disabled="deletingItemId === item.id"
                      @click="removeItem(item.id)"
                    >
                      {{ deletingItemId === item.id ? 'Borrando…' : 'Sí, borrar' }}
                    </UiButton>
                    <UiButton variant="ghost" @click="confirmingItemId = null">No</UiButton>
                  </template>
                  <UiButton v-else variant="ghost" @click="confirmingItemId = item.id">
                    Borrar
                  </UiButton>
                </div>
              </figure>
            </div>
            <p v-if="deleteError" class="error" role="alert">{{ deleteError }}</p>
          </template>
        </AsyncState>

        <UiPanel title="Añadir imagen">
          <form class="add" aria-label="Añadir imagen" @submit.prevent="submitItem">
            <div class="pickers">
              <div v-if="isEdit" class="field">
                <span class="label">Contexto</span>
                <ImagePickerButton :disabled="adding" @select="pickContext">
                  {{ contextFile ? contextFile.name : 'Elegir contexto' }}
                </ImagePickerButton>
                <img
                  v-if="contextPreview"
                  class="preview"
                  :src="contextPreview"
                  alt="Vista previa del contexto"
                />
              </div>
              <div class="field">
                <span class="label">{{ isEdit ? 'Resultado esperado' : 'Imagen' }}</span>
                <ImagePickerButton :disabled="adding" @select="pickTarget">
                  {{ targetFile ? targetFile.name : 'Elegir imagen' }}
                </ImagePickerButton>
                <img
                  v-if="targetPreview"
                  class="preview"
                  :src="targetPreview"
                  alt="Vista previa de la imagen"
                />
              </div>
            </div>
            <div class="field">
              <label for="item-caption" class="label">
                {{ isEdit ? 'Instrucción' : 'Descripción' }}
              </label>
              <textarea
                id="item-caption"
                v-model="caption"
                rows="2"
                required
                :maxlength="MAX_CAPTION_LENGTH"
                :placeholder="isEdit ? 'Cambia el fondo por un atardecer' : 'retrato de estudio'"
              />
            </div>
            <p v-if="addError" class="error" role="alert">{{ addError }}</p>
            <div class="actions">
              <UiButton
                type="submit"
                variant="primary"
                :disabled="adding || !targetFile || !caption.trim()"
              >
                {{ adding ? 'Subiendo…' : 'Añadir al dataset' }}
              </UiButton>
            </div>
          </form>
        </UiPanel>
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
  justify-self: start;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  text-decoration: none;
}

.back:hover {
  color: var(--color-text);
}

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-4);
}

.title {
  font-size: var(--text-xl);
  font-weight: 600;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  margin-top: var(--space-1);
  font-size: var(--text-sm);
}

.head-actions {
  display: flex;
  flex-shrink: 0;
  gap: var(--space-2);
}

.danger {
  color: var(--color-danger);
}

.confirm {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-panel);
  background: var(--color-raised);
  font-size: var(--text-sm);
}

.notice {
  padding: var(--space-2) var(--space-3);
  border-left: 2px solid var(--color-success);
  background: var(--color-raised);
  font-size: var(--text-sm);
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
  gap: var(--space-5) var(--space-4);
}

.item {
  position: relative;
  display: grid;
  gap: var(--space-1);
}

.thumbs {
  display: grid;
  grid-template-columns: 1fr 2fr;
  gap: var(--space-1);
  aspect-ratio: 4 / 3;
}

.thumbs img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: var(--radius-control);
  background: var(--color-panel);
}

.context {
  opacity: 0.7;
}

.caption {
  display: -webkit-box;
  overflow: hidden;
  font-size: var(--text-xs);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}

.overlay {
  position: absolute;
  top: var(--space-1);
  right: var(--space-1);
  display: flex;
  align-items: center;
  gap: var(--space-1);
  opacity: 0;
  transition: opacity var(--duration-fast) ease;
}

.item:hover .overlay,
.item:focus-within .overlay,
.overlay.confirming {
  opacity: 1;
}

.confirm-text {
  padding: 0 var(--space-1);
  font-size: var(--text-xs);
  color: var(--color-text);
}

.add {
  display: grid;
  gap: var(--space-4);
}

.pickers {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-4);
}

.field {
  display: grid;
  gap: var(--space-2);
  min-width: 0;
}

.label {
  font-size: var(--text-sm);
  font-weight: 600;
}

.preview {
  max-width: 10rem;
  max-height: 7rem;
  border-radius: var(--radius-control);
  outline: 1px solid var(--color-line);
}

textarea {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
  background: var(--color-canvas);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-md);
  resize: vertical;
}

.actions {
  display: flex;
  gap: var(--space-2);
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
  font-weight: 600;
}
</style>
