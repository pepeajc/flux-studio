<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import AsyncState from '@/components/ui/AsyncState.vue'
import UiButton from '@/components/ui/UiButton.vue'
import HistoryItem from '@/modules/history/HistoryItem.vue'
import { useHistoryStore } from '@/stores/history'

const history = useHistoryStore()

// Always fresh: edits finish in the background while other screens are open.
onMounted(() => void history.refresh())

/** Two-step confirmation for "delete all"; the store refuses if a job is running (409). */
const confirmingClear = ref(false)

function confirmClear() {
  confirmingClear.value = false
  void history.clearAll()
}
</script>

<template>
  <div class="page">
    <AsyncState
      :state="history.page"
      :is-empty="(items) => items.length === 0"
      loading-text="Cargando el historial…"
      @retry="history.refresh"
    >
      <template #empty>
        <div class="empty">
          <p class="title">Aún no hay ediciones</p>
          <p class="muted">
            Cada imagen que edites aparecerá aquí con la instrucción que usaste, el motor que la
            hizo y el resultado. Empieza en el <RouterLink to="/editor">Editor</RouterLink>.
          </p>
        </div>
      </template>

      <template #default="{ data }">
        <div class="head">
          <p class="count muted tabular">
            {{ history.total }} {{ history.total === 1 ? 'edición' : 'ediciones' }}
          </p>
          <div v-if="data.length > 0" class="clear">
            <template v-if="confirmingClear">
              <span class="confirm-text">¿Borrar todas las ediciones?</span>
              <UiButton :disabled="history.clearing" @click="confirmClear">
                {{ history.clearing ? 'Borrando…' : 'Sí, borrar todo' }}
              </UiButton>
              <UiButton variant="ghost" @click="confirmingClear = false">No</UiButton>
            </template>
            <UiButton v-else variant="ghost" @click="confirmingClear = true">Borrar todas</UiButton>
          </div>
        </div>
        <p v-if="history.deleteError" class="error" role="alert">{{ history.deleteError }}</p>
        <div class="sheet">
          <HistoryItem
            v-for="item in data"
            :key="item.id"
            :item="item"
            :deleting="history.deletingId === item.id"
            @remove="history.remove(item.id)"
          />
        </div>
        <div v-if="history.hasMore || history.loadMoreError" class="more">
          <UiButton :disabled="history.loadingMore" @click="history.loadMore">
            {{ history.loadingMore ? 'Cargando…' : 'Cargar más' }}
          </UiButton>
          <p v-if="history.loadMoreError" class="error" role="alert">
            {{ history.loadMoreError }}
          </p>
        </div>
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
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-2);
}

.count {
  font-size: var(--text-sm);
}

.clear {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.confirm-text {
  font-size: var(--text-sm);
}

.sheet {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
  gap: var(--space-5) var(--space-4);
}

.more {
  display: grid;
  justify-items: center;
  gap: var(--space-2);
  margin-top: var(--space-6);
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
