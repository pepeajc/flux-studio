<script setup lang="ts">
import EditorSidebar from '@/modules/editor/EditorSidebar.vue'
import ImageStage from '@/modules/editor/ImageStage.vue'
import JobStatusBar from '@/modules/editor/JobStatusBar.vue'
</script>

<!-- Plan §8: image in the center, controls on the side, job status at the bottom. -->
<template>
  <div class="editor">
    <ImageStage class="stage" />
    <JobStatusBar class="status" />
    <EditorSidebar class="sidebar" />
  </div>
</template>

<style scoped>
.editor {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 20rem;
  grid-template-rows: minmax(0, 1fr) auto;
  grid-template-areas:
    'stage sidebar'
    'status sidebar';
  height: 100%;
}

.stage {
  grid-area: stage;
}

.status {
  grid-area: status;
}

.sidebar {
  grid-area: sidebar;
}
</style>
