<script setup lang="ts">
import { RouterLink } from 'vue-router'

import UiPanel from '@/components/ui/UiPanel.vue'
</script>

<template>
  <div class="page">
    <UiPanel title="Todavía no se puede editar">
      <p class="muted">
        Para editar una imagen hace falta un motor instalado y ahora mismo no hay ninguno. Puedes
        ver qué modelos están previstos y su estado en
        <RouterLink to="/models">Modelos</RouterLink>.
      </p>
    </UiPanel>
  </div>
</template>

<style scoped>
.page {
  max-width: var(--content-max);
}

p {
  max-width: 65ch;
}
</style>
