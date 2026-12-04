<script setup lang="ts">
import AsyncState from '@/components/ui/AsyncState.vue'
import ModelEntry from '@/modules/models/ModelEntry.vue'
import { useModelsStore } from '@/stores/models'

const models = useModelsStore()
</script>

<template>
  <div class="page">
    <p class="intro muted">
      Cada edición la hace un motor. En modo Auto se usa Quality si puede cargarse en este equipo;
      si no, se ofrece Fast y se explica el motivo. Los datos sin verificar se comprobarán antes de
      instalar cada modelo.
    </p>

    <AsyncState
      :state="models.models"
      :is-empty="(list) => list.length === 0"
      loading-text="Cargando modelos…"
      empty-title="No hay modelos registrados"
      empty-text="El registro de modelos del backend está vacío."
      @retry="models.load"
    >
      <template #default="{ data }">
        <div class="list">
          <ModelEntry v-for="model in data" :key="model.id" :model="model" />
        </div>
      </template>
    </AsyncState>
  </div>
</template>

<style scoped>
.page {
  display: grid;
  gap: var(--space-5);
  max-width: var(--content-max);
}

.intro {
  max-width: 70ch;
}

.list {
  display: grid;
  gap: var(--space-4);
}
</style>
