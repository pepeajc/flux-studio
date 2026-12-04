// Browser APIs jsdom does not implement. Tests can override them per case with vi.spyOn.
import { vi } from 'vitest'

let objectUrlCount = 0
URL.createObjectURL = vi.fn<typeof URL.createObjectURL>(() => `blob:test/${++objectUrlCount}`)
URL.revokeObjectURL = vi.fn<typeof URL.revokeObjectURL>()

/** Default fake: every image decodes as 800 × 600. Override to test other sizes or failures. */
const fakeBitmap = { width: 800, height: 600, close: () => {} } as ImageBitmap
globalThis.createImageBitmap = vi.fn<() => Promise<ImageBitmap>>(
  async () => fakeBitmap,
) as unknown as typeof createImageBitmap
