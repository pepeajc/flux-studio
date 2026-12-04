const GIB = 1024 ** 3
const MIB = 1024 ** 2

const oneDecimal = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 1 })
const noDecimals = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 })

/**
 * Bytes as GB/MB using binary units, the way macOS reports RAM (24 × 1024³ bytes → "24 GB").
 * Values under 10 keep one decimal so small differences in free memory stay visible.
 */
export function formatBytes(bytes: number): string {
  if (bytes >= GIB) {
    const value = bytes / GIB
    return `${(value < 10 ? oneDecimal : noDecimals).format(value)} GB`
  }
  const value = bytes / MIB
  return `${(value < 10 ? oneDecimal : noDecimals).format(value)} MB`
}

export function formatPercent(value: number): string {
  return `${noDecimals.format(value)} %`
}
