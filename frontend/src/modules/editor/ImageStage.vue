<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { useEditorStore } from '@/stores/editor'
import BeforeAfter from './BeforeAfter.vue'
import ImagePickerButton from './ImagePickerButton.vue'
import { MAX_FILE_BYTES, MAX_SIDE_PX } from './imageInput'

type ViewMode = 'original' | 'effect' | 'result' | 'compare'
type Zoom = 'fit' | 'actual'

const editor = useEditorStore()

const zoom = ref<Zoom>('fit')
const dragging = ref(false)

const resultUrl = computed(() =>
  editor.job.status === 'completed' ? editor.job.result.imageUrl : null,
)

// Coming back to the Editor with a finished edit opens straight on the comparison.
const mode = ref<ViewMode>(resultUrl.value ? 'compare' : 'original')

// Jump to the comparison when a result arrives; fall back to the original when it goes away.
watch(resultUrl, (url) => {
  mode.value = url ? 'compare' : 'original'
})

// The effect's preview on the input photo, while the edit has no result yet.
const previewUrl = computed(() => editor.effectPreviewUrl)
watch(previewUrl, (url, old) => {
  if (resultUrl.value) return
  // Only the first preview jumps to the view: later ones refresh it without overriding the choice.
  if (url && !old && mode.value === 'original') mode.value = 'effect'
  else if (!url && mode.value === 'effect') mode.value = 'original'
})

const viewOptions = computed(() => [
  { value: 'original' as const, label: 'Original' },
  ...(previewUrl.value ? [{ value: 'effect' as const, label: 'Con efecto' }] : []),
  { value: 'result' as const, label: 'Resultado', disabled: !resultUrl.value },
  { value: 'compare' as const, label: 'Comparar', disabled: !resultUrl.value },
])

const zoomOptions = computed(() => [
  { value: 'fit' as const, label: 'Ajustar' },
  { value: 'actual' as const, label: '100 %', disabled: mode.value === 'compare' },
])

const shownUrl = computed(() => {
  if (mode.value === 'result' && resultUrl.value) return resultUrl.value
  if (mode.value === 'effect' && previewUrl.value) return previewUrl.value
  return editor.image?.url
})

function onDrop(event: DragEvent) {
  dragging.value = false
  const file = event.dataTransfer?.files[0]
  if (file && !editor.isRunning) void editor.setImage(file)
}
</script>

<template>
  <section
    class="stage"
    :class="{ dragging }"
    aria-label="Imagen"
    @dragover.prevent="dragging = !editor.isRunning"
    @dragleave.self="dragging = false"
    @drop.prevent="onDrop"
  >
    <template v-if="editor.image">
      <div class="toolbar">
        <UiSegmented v-model="mode" :options="viewOptions" label="Vista" name="view-mode" />
        <UiSegmented v-model="zoom" :options="zoomOptions" label="Zoom" name="zoom" />
        <span class="meta muted tabular"
          >{{ editor.image.width }} × {{ editor.image.height }} px</span
        >
        <span class="spacer" />
        <ImagePickerButton variant="ghost" :disabled="editor.isRunning" @select="editor.setImage">
          Cambiar imagen
        </ImagePickerButton>
        <UiButton variant="ghost" :disabled="editor.isRunning" @click="editor.clearImage">
          Quitar
        </UiButton>
      </div>

      <div class="viewport" :class="mode === 'compare' ? 'fit' : zoom">
        <BeforeAfter
          v-if="mode === 'compare' && resultUrl"
          :before="editor.image.url"
          :after="resultUrl"
          :width="editor.image.width"
          :height="editor.image.height"
        />
        <img
          v-else
          :src="shownUrl"
          :alt="
            mode === 'result'
              ? 'Imagen editada'
              : mode === 'effect'
                ? 'Vista previa del efecto'
                : 'Imagen original'
          "
          draggable="false"
        />
      </div>
    </template>

    <div v-else class="empty">
      <p class="title">Suelta aquí una imagen</p>
      <p class="muted">
        PNG, JPEG, WebP o AVIF de hasta {{ Math.round(MAX_FILE_BYTES / 1024 ** 2) }} MB y
        {{ MAX_SIDE_PX }} px por lado.
      </p>
      <ImagePickerButton variant="primary" @select="editor.setImage" />
    </div>

    <p v-if="editor.imageError" class="error" role="alert">{{ editor.imageError }}</p>
    <p v-if="editor.loadNotice" class="notice" role="status">{{ editor.loadNotice }}</p>
  </section>
</template>

<style scoped>
.stage {
  position: relative;
  display: grid;
  grid-template-rows: auto 1fr;
  min-height: 0;
  background: var(--color-canvas);
}

.stage.dragging {
  outline: 2px dashed var(--color-accent);
  outline-offset: -8px;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-4);
  border-bottom: 1px solid var(--color-line);
}

.meta {
  font-size: var(--text-sm);
}

.spacer {
  flex: 1;
}

.viewport {
  min-height: 0;
  overflow: auto;
  padding: var(--space-4);
  /* Lets the comparator size itself to the image with cqw/cqh units. */
  container-type: size;
}

.viewport.fit {
  display: grid;
  place-items: center;
}

.viewport.fit img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.viewport.actual img {
  display: block;
  max-width: none;
  margin: auto;
}

.empty {
  grid-row: 1 / -1;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: var(--space-3);
  padding: var(--space-6);
  margin: var(--space-5);
  border: 1px dashed var(--color-line);
  border-radius: var(--radius-panel);
  text-align: center;
}

.empty .title {
  font-size: var(--text-lg);
  font-weight: 600;
}

.error,
.notice {
  position: absolute;
  bottom: var(--space-4);
  left: 50%;
  translate: -50% 0;
  max-width: min(36rem, calc(100% - 2 * var(--space-4)));
  padding: var(--space-2) var(--space-3);
  border: 1px solid color-mix(in srgb, var(--color-danger) 50%, transparent);
  border-radius: var(--radius-control);
  background: var(--color-panel);
  color: var(--color-danger);
  font-size: var(--text-sm);
}

.notice {
  border-color: var(--color-line);
  border-left: 2px solid var(--color-warning);
  color: var(--color-text);
}
</style>
