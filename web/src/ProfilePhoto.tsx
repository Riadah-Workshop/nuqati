import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { Camera, CarFront, Trash2, UserRound } from 'lucide-react';
import './photo-field.css';
import { sendPhoto } from './photoApi';
import {
  ACCEPT, MAX_PHOTO_BYTES, SHRINK_ATTEMPTS, TARGET_PHOTO_BYTES, fileProblem, photoPath, photoPlan, photoWords, serverReason, sizeProblem,
  type Lang, type PhotoKind,
} from './photoUi';

// The photo of ONE driver or ONE vehicle, on the page that edits it (and on the page that adds it). The picture is made smaller here before
// it is sent; the server checks it again. It is fetched with the person's token in a header (never in the address) and shown from the
// browser's own memory, and it is not kept anywhere else. The rules and every text are in photoUi.ts.
//
//  - Editing (ownerId is a number): choosing a picture saves it at once; "Remove" asks first. Nothing here waits for the page's Save.
//  - Adding (ownerId is null): the picture is only prepared and handed up through `onPending`, and the page sends it after the record exists.
//  - canEdit = false shows the picture (if there is one) and no buttons.
type Props = {
  kind: PhotoKind; ownerId: number | null; api: string; token: string; lang: Lang; canEdit: boolean;
  /** the name or the plate, for the picture's description */ subject?: string;
  /** adding only: called with the prepared picture, or null when it is taken away */ onPending?: (photo: Blob | null) => void;
};

class PhotoFailure extends Error {}

/** Opens the file, takes the part that is kept, and makes it small enough. Re-drawing also drops the picture's hidden data (a phone puts the place it was taken in). */
async function prepare(file: File, kind: PhotoKind, lang: Lang, words: ReturnType<typeof photoWords>): Promise<Blob> {
  let bitmap: ImageBitmap;
  try { bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' }); } catch {
    try { bitmap = await createImageBitmap(file); } catch { throw new PhotoFailure(words.couldNotOpen); }
  }
  try {
    const small = sizeProblem(bitmap.width, bitmap.height, lang);
    if (small) throw new PhotoFailure(small);
    let smallest: Blob | null = null;
    for (let attempt = 0; attempt < SHRINK_ATTEMPTS; attempt += 1) {
      const plan = photoPlan(kind, bitmap.width, bitmap.height, attempt);
      const canvas = document.createElement('canvas');
      canvas.width = plan.width; canvas.height = plan.height;
      const context = canvas.getContext('2d');
      if (!context) throw new PhotoFailure(words.couldNotOpen);
      context.fillStyle = '#ffffff'; // a PNG with a transparent background becomes white, not black
      context.fillRect(0, 0, plan.width, plan.height);
      context.drawImage(bitmap, plan.sx, plan.sy, plan.sw, plan.sh, 0, 0, plan.width, plan.height);
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', plan.quality));
      if (!blob) throw new PhotoFailure(words.couldNotOpen);
      if (!smallest || blob.size < smallest.size) smallest = blob;
      if (blob.size <= TARGET_PHOTO_BYTES) return blob;
    }
    if (smallest && smallest.size <= MAX_PHOTO_BYTES) return smallest;
    throw new PhotoFailure(words.tooLarge);
  } finally { bitmap.close(); }
}

export default function ProfilePhoto({ kind, ownerId, api, token, lang, canEdit, subject = '', onPending }: Props) {
  const ar = lang === 'ar';
  const creating = ownerId === null;
  const words = photoWords(kind, lang, creating);
  const [url, setUrl] = useState('');
  const [loading, setLoading] = useState(!creating);
  const [busy, setBusy] = useState('');       // '' or what is going on
  const [note, setNote] = useState('');       // a good result
  const [problem, setProblem] = useState(''); // a bad one
  const input = useRef<HTMLInputElement>(null);
  const live = useRef(true);
  const shown = useRef('');                   // the address that is being shown, so that it is always given back to the browser

  function show(blob: Blob | null) {
    if (shown.current) URL.revokeObjectURL(shown.current);
    shown.current = blob ? URL.createObjectURL(blob) : '';
    setUrl(shown.current);
  }
  useEffect(() => { live.current = true; return () => { live.current = false; if (shown.current) URL.revokeObjectURL(shown.current); shown.current = ''; }; }, []);

  // Editing: is there a photo? (info first, so that "no photo" is an answer and not a failed request in the browser's console)
  useEffect(() => {
    if (ownerId === null) { setLoading(false); return undefined; }
    let cancelled = false;
    setLoading(true); setProblem(''); setNote('');
    (async () => {
      try {
        const headers = { Authorization: `Bearer ${token}` };
        const info = await fetch(`${api}${photoPath(kind, ownerId, '/info')}`, { headers });
        if (!info.ok) throw new Error('info');
        if (!(await info.json()).has_photo) { if (!cancelled) show(null); return; }
        const image = await fetch(`${api}${photoPath(kind, ownerId)}`, { headers });
        if (!image.ok) throw new Error('image');
        const blob = await image.blob();
        if (!cancelled && live.current) show(blob);
      } catch { if (!cancelled && live.current) { show(null); setProblem(words.couldNotLoad); } }
      finally { if (!cancelled && live.current) setLoading(false); }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kind, ownerId, api, token]);

  async function chosen(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files && event.target.files[0];
    event.target.value = ''; // the same file can be chosen again
    if (!file || busy) return;
    setProblem(''); setNote('');
    const refused = fileProblem({ name: file.name, type: file.type, size: file.size }, lang);
    if (refused) { setProblem(refused); return; }
    try {
      setBusy(words.reading);
      const blob = await prepare(file, kind, lang, words);
      if (!live.current) return;
      if (ownerId === null) {            // adding: keep it until the record exists
        show(blob); onPending?.(blob); setNote(words.kept);
        return;
      }
      setBusy(words.saving);
      await sendPhoto(api, token, kind, ownerId, blob, words.couldNotSave);
      if (live.current) { show(blob); setNote(words.saved); }
    } catch (error) {
      if (live.current) setProblem(error instanceof Error && error.message ? error.message : words.couldNotSave);
    } finally { if (live.current) setBusy(''); }
  }

  async function remove() {
    if (busy) return;
    setProblem(''); setNote('');
    if (ownerId === null) { show(null); onPending?.(null); return; }
    if (!window.confirm(words.confirmRemove)) return;
    try {
      setBusy(words.saving);
      const reply = await fetch(`${api}${photoPath(kind, ownerId)}`, { method: 'DELETE', headers: { Authorization: `Bearer ${token}` } });
      if (!reply.ok) throw new PhotoFailure(serverReason((await reply.json().catch(() => ({}))).detail, words.couldNotRemove));
      if (live.current) { show(null); setNote(words.removed); }
    } catch (error) {
      if (live.current) setProblem(error instanceof PhotoFailure ? error.message : words.couldNotRemove);
    } finally { if (live.current) setBusy(''); }
  }

  const Placeholder = kind === 'drivers' ? UserRound : CarFront;
  return <div className={`nq-photo nq-photo-${kind}`} dir={ar ? 'rtl' : 'ltr'}>
    <div className="nq-photo-frame">
      {url ? <img className="nq-photo-img" src={url} alt={words.alt(subject)} draggable={false}/> : <span className="nq-photo-empty" aria-hidden="true"><Placeholder size={kind === 'drivers' ? 40 : 46}/></span>}
    </div>
    <div className="nq-photo-side">
      <strong>{words.title}</strong>
      <span className="nq-photo-state">{loading ? words.loading : url ? '' : words.none}</span>
      {canEdit && <>
        <div className="nq-photo-actions">
          <button type="button" className="nq-photo-choose" onClick={() => input.current?.click()} disabled={Boolean(busy) || loading}><Camera size={15}/>{url ? words.change : words.add}</button>
          {url && <button type="button" className="nq-photo-remove" onClick={() => { void remove(); }} disabled={Boolean(busy) || loading}><Trash2 size={15}/>{words.remove}</button>}
          <input ref={input} type="file" accept={ACCEPT} onChange={(event) => { void chosen(event); }} hidden aria-label={words.add}/>
        </div>
        <small className="nq-photo-hint">{words.hint}</small>
      </>}
      {busy && <span className="nq-photo-busy" role="status">{busy}</span>}
      {!busy && note && <span className="nq-photo-note" role="status">{note}</span>}
      {problem && <span className="nq-photo-problem" role="alert">{problem}</span>}
    </div>
  </div>;
}
