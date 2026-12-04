import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import DiagnosticsView from '../DiagnosticsView.vue'
import { api, ApiError } from '@/services/api'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('DiagnosticsView', () => {
  it('shows the loading state while the health check is pending', () => {
    vi.spyOn(api, 'getHealth').mockReturnValue(new Promise(() => {}))

    const wrapper = mount(DiagnosticsView)

    expect(wrapper.text()).toContain('Comprobando conexión')
    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
  })

  it('shows backend info when connected', async () => {
    vi.spyOn(api, 'getHealth').mockResolvedValue({
      status: 'ok',
      app_name: 'Flux Studio',
      version: '0.1.0',
      api_version: 'v1',
      environment: 'development',
    })

    const wrapper = mount(DiagnosticsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Conectado')
    expect(wrapper.text()).toContain('Flux Studio 0.1.0')
  })

  it('shows the error message and retries on click', async () => {
    const getHealth = vi
      .spyOn(api, 'getHealth')
      .mockRejectedValue(new ApiError('network', 'No se pudo conectar con la API'))

    const wrapper = mount(DiagnosticsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Sin conexión')
    expect(wrapper.text()).toContain('No se pudo conectar con la API')

    await wrapper.get('button').trigger('click')
    expect(getHealth).toHaveBeenCalledTimes(2)
  })
})
