import { photoPath, serverReason, type PhotoKind } from './photoUi';

// The one call that sends a photo to the server (PUT). ProfilePhoto sends with it when a driver or vehicle already exists, and the dashboard
// sends with it right after a new driver or vehicle was added with a photo chosen. The sign-in token goes in a header, never in the address.

export function readBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('read'));
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.readAsDataURL(blob);
  });
}

/** Sends `blob` (a JPEG made by ProfilePhoto) as the photo of the driver or vehicle. Throws an Error whose message is the server's reason, or `fallback`. */
export async function sendPhoto(api: string, token: string, kind: PhotoKind, ownerId: number, blob: Blob, fallback: string): Promise<void> {
  let reply: Response;
  try {
    reply = await fetch(`${api}${photoPath(kind, ownerId)}`, {
      method: 'PUT', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ mime_type: 'image/jpeg', data_base64: await readBase64(blob) }),
    });
  } catch { throw new Error(fallback); }
  if (!reply.ok) throw new Error(serverReason((await reply.json().catch(() => ({}))).detail, fallback));
}
