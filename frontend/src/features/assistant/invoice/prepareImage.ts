/**
 * Turn the chosen photo into what /agent/invoices/read accepts: JPEG or PNG,
 * base64, at most 8 MB. Phone photos are re-encoded as JPEG with the long side
 * capped, which shrinks a 12 MP photo to a few hundred KB and converts formats
 * the agent doesn't take (such as HEIC, where the browser can decode it).
 */
export const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const MAX_SIDE_PX = 2000;
const JPEG_QUALITY = 0.88;
const DIRECT_TYPES = ['image/jpeg', 'image/png'] as const;
type MediaType = (typeof DIRECT_TYPES)[number];

export interface PreparedImage {
  base64: string;
  mediaType: MediaType;
}

export function toBase64(bytes: Uint8Array): string {
  let binary = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk)
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  return btoa(binary);
}

async function reencode(file: File): Promise<Blob | null> {
  if (typeof createImageBitmap !== 'function') return null;
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(
    1,
    MAX_SIDE_PX / Math.max(bitmap.width, bitmap.height),
  );
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const context = canvas.getContext('2d');
  if (!context) return null;
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close?.();
  return new Promise((resolve) =>
    canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY),
  );
}

export async function prepareImage(file: File): Promise<PreparedImage> {
  if (!file.type.startsWith('image/'))
    throw new Error('Choose a photo of the invoice (JPEG or PNG).');
  const smaller = await reencode(file).catch(() => null);
  if (smaller && smaller.size <= MAX_IMAGE_BYTES)
    return {
      base64: toBase64(new Uint8Array(await smaller.arrayBuffer())),
      mediaType: 'image/jpeg',
    };
  if (!DIRECT_TYPES.includes(file.type as MediaType))
    throw new Error(
      'This photo format can’t be read here. Take the photo as JPEG or PNG.',
    );
  if (file.size > MAX_IMAGE_BYTES)
    throw new Error('The photo is larger than 8 MB. Take a smaller photo.');
  return {
    base64: toBase64(new Uint8Array(await file.arrayBuffer())),
    mediaType: file.type as MediaType,
  };
}
