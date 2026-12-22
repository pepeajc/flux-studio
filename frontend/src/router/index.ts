import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    /** Shown in the top bar and the document title. */
    title?: string
    /** Tool screens (the Editor) fill the content area edge to edge and manage their own scroll. */
    fullBleed?: boolean
  }
}

export const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/editor' },
  {
    path: '/editor',
    name: 'editor',
    meta: { title: 'Editor', fullBleed: true },
    component: () => import('@/views/EditorView.vue'),
  },
  {
    path: '/history',
    name: 'history',
    meta: { title: 'Historial' },
    component: () => import('@/views/HistoryView.vue'),
  },
  {
    path: '/history/:id',
    name: 'history-item',
    meta: { title: 'Historial' },
    component: () => import('@/views/HistoryDetailView.vue'),
  },
  {
    // NBA matchup images: two teams, a format and a direct download.
    path: '/pronosticos',
    name: 'pronosticos',
    meta: { title: 'Pronósticos', fullBleed: true },
    component: () => import('@/views/PronosticosView.vue'),
  },
  {
    // Gradient-map colour effect on an uploaded photo, with selectable palettes (B-29).
    path: '/efectos',
    name: 'efectos',
    meta: { title: 'Efectos', fullBleed: true },
    component: () => import('@/views/EfectosView.vue'),
  },
  {
    // Batches sent by ContentCreator and processed with a preset (B-40, ADR 0019).
    path: '/lotes',
    name: 'lotes',
    meta: { title: 'Lotes' },
    component: () => import('@/views/BatchesView.vue'),
  },
  {
    path: '/lotes/:id',
    name: 'lote',
    meta: { title: 'Lotes' },
    component: () => import('@/views/BatchDetailView.vue'),
  },
  {
    path: '/presets',
    name: 'presets',
    meta: { title: 'Presets' },
    component: () => import('@/views/PresetsView.vue'),
  },
  {
    // The LoRA Studio: datasets to train on and the training runs themselves.
    path: '/lora',
    redirect: '/lora/trainings',
  },
  {
    path: '/lora/datasets',
    name: 'lora-datasets',
    meta: { title: 'Datasets' },
    component: () => import('@/views/DatasetsView.vue'),
  },
  {
    path: '/lora/datasets/:id',
    name: 'lora-dataset',
    meta: { title: 'Datasets' },
    component: () => import('@/views/DatasetDetailView.vue'),
  },
  {
    path: '/lora/trainings',
    name: 'lora-trainings',
    meta: { title: 'Entrenamientos' },
    component: () => import('@/views/TrainingsView.vue'),
  },
  {
    path: '/models',
    name: 'models',
    meta: { title: 'Modelos' },
    component: () => import('@/views/ModelsView.vue'),
  },
  {
    path: '/settings',
    name: 'settings',
    meta: { title: 'Ajustes' },
    component: () => import('@/views/SettingsView.vue'),
  },
  // The phase 0 diagnostics screen now lives in Settings.
  { path: '/diagnostics', redirect: '/settings' },
  { path: '/:pathMatch(.*)*', redirect: '/editor' },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} · Flux Studio` : 'Flux Studio'
})

export default router
