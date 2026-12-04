<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <header class="topbar">
    <span class="brand">Flux Studio</span>
    <nav>
      <RouterLink to="/diagnostics">Diagnóstico</RouterLink>
    </nav>
  </header>

  <main class="content">
    <RouterView />
  </main>
</template>

<style scoped>
.topbar {
  display: flex;
  align-items: center;
  gap: var(--space-6);
  padding: var(--space-3) var(--space-6);
  border-bottom: 1px solid var(--color-border);
}

.brand {
  font-weight: 600;
}

nav a {
  color: var(--color-muted);
  text-decoration: none;
}

nav a.router-link-active {
  color: var(--color-text);
}

.content {
  padding: var(--space-6);
}
</style>
