import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    /** Shown in the top bar and the document title. */
    title?: string
  }
}

export const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/editor' },
  {
    path: '/editor',
    name: 'editor',
    meta: { title: 'Editor' },
    component: () => import('@/views/EditorView.vue'),
  },
  {
    path: '/history',
    name: 'history',
    meta: { title: 'Historial' },
    component: () => import('@/views/HistoryView.vue'),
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
