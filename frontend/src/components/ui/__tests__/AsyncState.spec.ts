import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import AsyncState from '../AsyncState.vue'
import type { RemoteState } from '@/composables/useRemote'
import { ApiError } from '@/services/api'

function mountWith(state: RemoteState<string[]>) {
  return mount(AsyncState<string[]>, {
    props: {
      state,
      isEmpty: (list: string[]) => list.length === 0,
      loadingText: 'Cargando cosas…',
      emptyTitle: 'Nada por aquí',
    },
    slots: { default: ({ data }: { data: string[] }) => data.join(',') },
  })
}

describe('AsyncState', () => {
  it('shows the loading text while idle or loading', () => {
    expect(mountWith({ status: 'idle' }).text()).toContain('Cargando cosas…')
    expect(mountWith({ status: 'loading' }).text()).toContain('Cargando cosas…')
  })

  it('shows the error, a backend hint for network errors, and emits retry', async () => {
    const wrapper = mountWith({
      status: 'error',
      error: new ApiError('network', 'No se pudo conectar con la API'),
    })

    expect(wrapper.text()).toContain('No se pudo conectar con la API')
    expect(wrapper.text()).toContain('make dev')

    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })

  it('does not suggest starting the backend for HTTP errors', () => {
    const wrapper = mountWith({
      status: 'error',
      error: new ApiError('http', 'La API respondió 500', 500),
    })

    expect(wrapper.text()).not.toContain('make dev')
  })

  it('shows the empty state when the data is empty', () => {
    expect(mountWith({ status: 'success', data: [] }).text()).toContain('Nada por aquí')
  })

  it('renders the default slot with the data on success', () => {
    expect(mountWith({ status: 'success', data: ['a', 'b'] }).text()).toBe('a,b')
  })
})
