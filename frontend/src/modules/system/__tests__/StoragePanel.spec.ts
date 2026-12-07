import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import { storageUsageFixture } from '@/__tests__/fixtures'
import { api, ApiError } from '@/services/api'
import StoragePanel from '../StoragePanel.vue'

beforeEach(() => {
  vi.restoreAllMocks()
})

function findButton(wrapper: ReturnType<typeof mount>, text: string) {
  const button = wrapper.findAll('button').find((b) => b.text().includes(text))
  if (!button) throw new Error(`Button "${text}" not found`)
  return button
}

const MIB = 1024 ** 2

describe('StoragePanel', () => {
  it('shows the disk usage and disables cleanup without orphans', async () => {
    vi.spyOn(api, 'getStorageUsage').mockResolvedValue(storageUsageFixture())

    const wrapper = mount(StoragePanel)
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('512 MB')
    expect(text).toContain('0 (0 MB)')
    const button = wrapper.find('button')
    expect(button.attributes('disabled')).toBeDefined()
  })

  it('enables and runs the two-step cleanup, then refreshes the usage', async () => {
    const getUsage = vi
      .spyOn(api, 'getStorageUsage')
      .mockResolvedValueOnce(
        storageUsageFixture({ orphan_files: 2, orphan_bytes: 5 * MIB, total_bytes: 10 * MIB }),
      )
      .mockResolvedValue(storageUsageFixture({ total_bytes: 10 * MIB }))
    vi.spyOn(api, 'cleanupStorage').mockResolvedValue({
      deleted_files: 2,
      deleted_assets: 0,
      freed_bytes: 5 * MIB,
    })

    const wrapper = mount(StoragePanel)
    await flushPromises()
    expect(getUsage).toHaveBeenCalledTimes(1)

    // First click asks; the second one cleans.
    const button = findButton(wrapper, 'Limpiar archivos sin uso')
    await button.trigger('click')
    expect(wrapper.text()).toContain('¿Borrar 2 archivo(s)?')
    expect(api.cleanupStorage).not.toHaveBeenCalled()

    await findButton(wrapper, 'Sí, limpiar').trigger('click')
    await flushPromises()

    expect(api.cleanupStorage).toHaveBeenCalledTimes(1)
    expect(getUsage).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('Liberados 5 MB')
    expect(wrapper.text()).toContain('Limpiar archivos sin uso')
  })

  it('keeps the data and shows the API message when cleanup is refused', async () => {
    vi.spyOn(api, 'getStorageUsage').mockResolvedValue(
      storageUsageFixture({ orphan_files: 1, orphan_bytes: MIB }),
    )
    vi.spyOn(api, 'cleanupStorage').mockRejectedValue(
      new ApiError(
        'http',
        'Hay ediciones en marcha; cancéralas o espera antes de limpiar.',
        409,
        'conflict',
      ),
    )

    const wrapper = mount(StoragePanel)
    await flushPromises()
    await findButton(wrapper, 'Limpiar archivos sin uso').trigger('click')
    await findButton(wrapper, 'Sí, limpiar').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Hay ediciones en marcha')
    expect(wrapper.text()).toContain('1 (1 MB)')
  })

  it('shows an error state with retry when the usage cannot be read', async () => {
    vi.spyOn(api, 'getStorageUsage').mockRejectedValue(
      new ApiError('network', 'No se pudo conectar con la API'),
    )

    const wrapper = mount(StoragePanel)
    await flushPromises()

    expect(wrapper.text()).toContain('No se pudo cargar')
    expect(wrapper.text()).toContain('No se pudo conectar con la API')
    const retry = wrapper.findAll('button').find((b) => b.text() === 'Reintentar')
    expect(retry).toBeDefined()
    expect(wrapper.text()).toContain('Limpiar archivos sin uso')
  })
})
