/**
 * Produces the mock "edited" image: the original with a seed-dependent color shift and a
 * visible "Resultado simulado" mark, so a simulated file can never pass for a real edit.
 * Browser-only (canvas); tests inject a fake renderer instead.
 */
export async function renderMockResult(image: File, seed: number): Promise<Blob> {
  const bitmap = await createImageBitmap(image)
  const canvas = document.createElement('canvas')
  canvas.width = bitmap.width
  canvas.height = bitmap.height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas 2D no disponible')

  ctx.filter = `hue-rotate(${seed % 360}deg) saturate(1.3) contrast(1.05)`
  ctx.drawImage(bitmap, 0, 0)
  bitmap.close()

  ctx.filter = 'none'
  const fontSize = Math.max(14, Math.round(canvas.width / 40))
  const padding = Math.round(fontSize * 0.6)
  ctx.font = `600 ${fontSize}px system-ui, sans-serif`
  const label = 'Resultado simulado'
  const textWidth = ctx.measureText(label).width
  ctx.fillStyle = 'rgba(0, 0, 0, 0.55)'
  ctx.fillRect(
    0,
    canvas.height - fontSize - padding * 2,
    textWidth + padding * 2,
    fontSize + padding * 2,
  )
  ctx.fillStyle = '#ffffff'
  ctx.textBaseline = 'top'
  ctx.fillText(label, padding, canvas.height - fontSize - padding)

  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('toBlob falló'))), 'image/png')
  })
}
