<script setup lang="ts">
import UiPanel from '@/components/ui/UiPanel.vue'
</script>

<template>
  <div class="page">
    <UiPanel title="Aún no hay ediciones">
      <p class="muted">
        Cada imagen que edites aparecerá aquí con la instrucción que usaste, el motor que la hizo y
        el resultado, para compararla o descargarla de nuevo.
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
