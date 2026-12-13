// Input image validation. The backend will validate again (never trust the client); this gives
// immediate, specific feedback before anything is sent.
//
// The upload limits mirror the backend defaults. The editor sends a `max_input_side` and the
// backend downscales a working copy for the engine, so a large photo is accepted and processed at
// a manageable size (ADR 0014).

export const ACCEPTED_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/avif'] as const
export const ACCEPTED_EXTENSIONS = '.png,.jpg,.jpeg,.webp,.avif'
export const MAX_FILE_BYTES = 50 * 1024 ** 2
export const MAX_SIDE_PX = 8192
export const MIN_SIDE_PX = 64

export interface LoadedImage {
  file: File
  /** Object URL for previews. Revoke it with `releaseImage` when replaced. */
  url: string
  width: number
  height: number
}

export type ImageValidationError =
  | { kind: 'type'; message: string }
  | { kind: 'size'; message: string }
  | { kind: 'dimensions'; message: string }
  | { kind: 'decode'; message: string }

export type ImageLoadResult =
  { ok: true; image: LoadedImage } | { ok: false; error: ImageValidationError }

/** Reads the real pixel size. Rejects if the bytes are not a decodable image. */
export type DimensionReader = (file: File) => Promise<{ width: number; height: number }>

export const readDimensions: DimensionReader = async (file) => {
  const bitmap = await createImageBitmap(file)
  const size = { width: bitmap.width, height: bitmap.height }
  bitmap.close()
  return size
}

function formatMegabytes(bytes: number): string {
  return `${Math.round(bytes / 1024 ** 2)} MB`
}

/** Cheap checks that need no decoding: format and file size. */
export function checkFile(file: File): ImageValidationError | null {
  if (!(ACCEPTED_TYPES as readonly string[]).includes(file.type)) {
    return { kind: 'type', message: 'Formato no admitido. Usa una imagen PNG, JPEG, WebP o AVIF.' }
  }
  if (file.size > MAX_FILE_BYTES) {
    return {
      kind: 'size',
      message: `La imagen ocupa ${formatMegabytes(file.size)}; el máximo es ${formatMegabytes(MAX_FILE_BYTES)}.`,
    }
  }
  return null
}

export function checkDimensions(width: number, height: number): ImageValidationError | null {
  if (Math.max(width, height) > MAX_SIDE_PX) {
    return {
      kind: 'dimensions',
      message: `La imagen mide ${width} × ${height} px; el lado mayor no puede pasar de ${MAX_SIDE_PX} px.`,
    }
  }
  if (Math.min(width, height) < MIN_SIDE_PX) {
    return {
      kind: 'dimensions',
      message: `La imagen mide ${width} × ${height} px; el lado menor debe tener al menos ${MIN_SIDE_PX} px.`,
    }
  }
  return null
}

export async function loadImage(
  file: File,
  read: DimensionReader = readDimensions,
): Promise<ImageLoadResult> {
  const fileError = checkFile(file)
  if (fileError) return { ok: false, error: fileError }

  let size: { width: number; height: number }
  try {
    size = await read(file)
  } catch {
    return {
      ok: false,
      error: { kind: 'decode', message: 'No se pudo leer la imagen. Puede estar dañada.' },
    }
  }

  const dimensionError = checkDimensions(size.width, size.height)
  if (dimensionError) return { ok: false, error: dimensionError }

  return { ok: true, image: { file, url: URL.createObjectURL(file), ...size } }
}

export function releaseImage(image: { url: string } | null): void {
  if (image) URL.revokeObjectURL(image.url)
}
