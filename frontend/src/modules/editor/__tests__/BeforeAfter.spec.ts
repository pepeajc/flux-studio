import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import BeforeAfter from '../BeforeAfter.vue'

describe('BeforeAfter', () => {
  it('starts split in half and labels both sides', () => {
    const wrapper = mount(BeforeAfter, {
      props: { before: 'blob:a', after: 'blob:b', width: 1200, height: 800 },
    })

    expect(wrapper.get('.compare').attributes('style')).toContain('--split: 50%')
    expect(wrapper.text()).toContain('Original')
    expect(wrapper.text()).toContain('Resultado')
  })

  it('takes the image aspect ratio so labels sit on the image', () => {
    const wrapper = mount(BeforeAfter, {
      props: { before: 'blob:a', after: 'blob:b', width: 1200, height: 800 },
    })

    expect(wrapper.get('.compare').attributes('style')).toContain('--ratio: 1.5')
  })

  it('moves the split with the accessible slider', async () => {
    const wrapper = mount(BeforeAfter, {
      props: { before: 'blob:a', after: 'blob:b', width: 1200, height: 800 },
    })

    await wrapper.get('input[type="range"]').setValue('20')

    expect(wrapper.get('.compare').attributes('style')).toContain('--split: 20%')
  })
})
