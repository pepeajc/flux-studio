import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { routes } from '../index'

async function resolve(path: string) {
  const router = createRouter({ history: createMemoryHistory(), routes })
  await router.push(path)
  return router.currentRoute.value
}

describe('router', () => {
  it('opens the editor by default', async () => {
    expect((await resolve('/')).name).toBe('editor')
  })

  it.each([
    ['/editor', 'Editor'],
    ['/history', 'Historial'],
    ['/models', 'Modelos'],
    ['/settings', 'Ajustes'],
  ])('%s has the title %s', async (path, title) => {
    expect((await resolve(path)).meta.title).toBe(title)
  })

  it('sends the old diagnostics URL to settings', async () => {
    expect((await resolve('/diagnostics')).name).toBe('settings')
  })

  it('sends unknown URLs to the editor', async () => {
    expect((await resolve('/nope')).name).toBe('editor')
  })
})
