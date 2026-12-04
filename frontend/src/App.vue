<script setup lang="ts">
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { RouterView, useRoute } from 'vue-router'

import AppRail from '@/components/layout/AppRail.vue'
import EngineStatus from '@/components/layout/EngineStatus.vue'
import { useModelsStore } from '@/stores/models'
import { useSystemStore } from '@/stores/system'

const route = useRoute()
const system = useSystemStore()
const models = useModelsStore()

const title = computed(() => (route.meta.title as string | undefined) ?? 'Flux Studio')

onMounted(() => {
  system.startHealthPolling()
  void models.load()
})

// When the API comes back after being down, retry what failed while it was unreachable.
watch(
  () => system.health.status,
  (status, previous) => {
    if (status === 'success' && previous !== 'success') void models.reloadIfFailed()
  },
)
onUnmounted(() => system.stopHealthPolling())
</script>

<template>
  <div class="shell">
    <AppRail />
    <header class="topbar">
      <h1>{{ title }}</h1>
      <EngineStatus />
    </header>
    <main class="content" :class="{ 'full-bleed': route.meta.fullBleed }">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: var(--rail-width) 1fr;
  grid-template-rows: var(--topbar-height) 1fr;
  grid-template-areas:
    'rail topbar'
    'rail content';
  /* Tool layout: rail and top bar stay put, only the content area scrolls. */
  height: 100vh;
  height: 100dvh;
}

.shell > :first-child {
  grid-area: rail;
}

.topbar {
  grid-area: topbar;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: 0 var(--space-5);
  border-bottom: 1px solid var(--color-line);
}

.content {
  grid-area: content;
  min-width: 0;
  overflow-y: auto;
  padding: var(--space-6) var(--space-5);
}

.content.full-bleed {
  overflow: hidden;
  padding: 0;
}
</style>
