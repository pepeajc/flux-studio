<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiBadge from '@/components/ui/UiBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { batchStatusLabel, formatEstimate, statusTone } from '@/modules/batches/treatment'
import { useBatchesStore } from '@/stores/batches'
import { usePresetsStore } from '@/stores/presets'
import { MAX_BATCH_IMAGES } from '@/types/api'
import { formatDateTime } from '@/utils/format'

const batches = useBatchesStore()
const presets = usePresetsStore()
const router = useRouter()

onMounted(() => {
  batches.close()
  void batches.loadList()
  void presets.load()
})
onUnmounted(() => batches.stopPolling())

/** Manual batch: ContentCreator sends its own; this one uses the file names as references. */
const formOpen = ref(false)
const presetId = ref('')
const label = ref('')
const files = ref<File[]>([])
const tooMany = computed(() => files.value.length > MAX_BATCH_IMAGES)

function toggleForm() {
  formOpen.value = !formOpen.value
  presetId.value = presets.presets[0]?.id ?? ''
  label.value = ''
  files.value = []
}

function onFiles(event: Event) {
  files.value = Array.from((event.target as HTMLInputElement).files ?? [])
}

async function submit() {
  const batch = await batches.create({
    presetId: presetId.value,
    images: files.value,
    refs: files.value.map((file) => file.name || 'imagen'),
    label: label.value.trim() || undefined,
  })
  if (batch) await router.push(`/lotes/${batch.id}`)
}
</script>

<template>
  <div class="page">
    <div class="head">
      <p class="muted intro">
        Lotes de imágenes procesadas con un <RouterLink to="/presets">preset</RouterLink>. Los manda
        ContentCreator; también puedes crear uno aquí.
      </p>
      <div class="actions">
        <RouterLink to="/presets" class="link">Presets</RouterLink>
        <UiButton variant="primary" @click="toggleForm">
          {{ formOpen ? 'Cancelar' : 'Nuevo lote' }}
        </UiButton>
      </div>
    </div>

    <form v-if="formOpen" class="form" aria-label="Nuevo lote" @submit.prevent="submit">
      <p v-if="presets.presets.length === 0" class="muted">
        Antes necesitas un preset: créalo en <RouterLink to="/presets">Presets</RouterLink>.
      </p>
      <template v-else>
        <div class="field">
          <label for="batch-preset" class="label">Preset</label>
          <select id="batch-preset" v-model="presetId" class="select" required>
            <option v-for="preset in presets.presets" :key="preset.id" :value="preset.id">
              {{ preset.name }} ({{ formatEstimate(preset.estimated_seconds_per_image) }} por
              imagen)
            </option>
          </select>
        </div>
        <div class="field">
          <label for="batch-images" class="label">
            Imágenes <span class="muted">(hasta {{ MAX_BATCH_IMAGES }})</span>
          </label>
          <input
            id="batch-images"
            type="file"
            multiple
            accept="image/png,image/jpeg,image/webp,image/avif"
            @change="onFiles"
          />
          <p v-if="tooMany" class="error">
            Un lote admite como mucho {{ MAX_BATCH_IMAGES }} imágenes.
          </p>
        </div>
        <div class="field">
          <label for="batch-label" class="label">
            Nombre <span class="muted">(opcional)</span>
          </label>
          <input id="batch-label" v-model="label" type="text" maxlength="120" />
        </div>
        <p v-if="batches.createError" class="error" role="alert">{{ batches.createError }}</p>
        <div class="actions">
          <UiButton
            type="submit"
            variant="primary"
            :disabled="batches.creating || !presetId || files.length === 0 || tooMany"
          >
            {{ batches.creating ? 'Subiendo…' : 'Crear lote' }}
          </UiButton>
        </div>
      </template>
    </form>

    <AsyncState
      :state="batches.listState"
      :is-empty="(page) => page.items.length === 0"
      loading-text="Cargando los lotes…"
      @retry="batches.loadList"
    >
      <template #empty>
        <div class="empty">
          <p class="title">Aún no hay lotes</p>
          <p class="muted">
            Cuando ContentCreator mande las imágenes de un artículo, aparecerán aquí.
          </p>
        </div>
      </template>

      <template #default="{ data }">
        <ul class="list">
          <li v-for="batch in data.items" :key="batch.id">
            <RouterLink :to="`/lotes/${batch.id}`" class="row">
              <span class="name">{{ batch.label ?? batch.preset.name }}</span>
              <span class="muted">{{ batch.preset.name }}</span>
              <span class="tabular">{{ batch.done }}/{{ batch.total }}</span>
              <UiBadge :tone="statusTone[batch.status]" dot>
                {{ batchStatusLabel[batch.status] }}
              </UiBadge>
              <span class="muted tabular">{{ formatDateTime(batch.created_at) }}</span>
            </RouterLink>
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

.actions {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.link {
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

.select,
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

.list {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1.5fr) 4rem 11rem 9rem;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-panel);
  background: var(--color-panel);
  color: var(--color-text);
  font-size: var(--text-sm);
  text-decoration: none;
}

.row :deep(.ui-badge) {
  justify-self: start;
}

.row:hover {
  background: var(--color-raised);
}

.name {
  overflow: hidden;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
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
