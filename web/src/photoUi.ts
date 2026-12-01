// The rules of the driver photo and the vehicle photo on the dashboard, with no React and no imports, so plain Node can test them
// (web/tests/photo_ui.test.ts). The picture is made smaller in the browser before it is sent (a phone photo is several MB); the server checks
// everything again (backend/app/photos_logic.py), so the limits here equal the server's and are pinned by backend/test_photos_contract.py.

export type Lang = 'en' | 'ar';
export type PhotoKind = 'drivers' | 'vehicles';

export const MAX_PHOTO_BYTES = 600_000;          // the server's limit for one stored picture
export const TARGET_PHOTO_BYTES = 450_000;       // what the browser aims for: comfortably under the limit
export const MIN_SIDE_PIXELS = 32;               // the server refuses a smaller picture
export const MAX_SIDE_PIXELS = 4096;             // ... and a larger one (the browser always sends far less)
export const MAX_INPUT_BYTES = 30_000_000;       // the biggest file picked from a phone or a camera that is even tried
export const ACCEPT = 'image/jpeg,image/png';
export const SHRINK_ATTEMPTS = 6;

export type FileInfo = { name: string; type: string; size: number };

const QUALITY = [0.86, 0.78, 0.7, 0.62, 0.55, 0.5];
// the longest edge of the sent picture, attempt by attempt: a driver's is a square crop of the face, a vehicle's is the whole picture
const DRIVER_EDGE = [512, 512, 448, 384, 320, 256];
const VEHICLE_EDGE = [1280, 1280, 1152, 1024, 896, 768];

export type PhotoPlan = {
  /** the part of the picture that is kept (source pixels) */ sx: number; sy: number; sw: number; sh: number;
  /** the size of the sent picture */ width: number; height: number;
  /** JPEG quality, 0 to 1 */ quality: number;
};

/** How to shrink a picture of `srcWidth` x `srcHeight` on the given attempt (0 is the first try, each next one is smaller). Never enlarges. */
export function photoPlan(kind: PhotoKind, srcWidth: number, srcHeight: number, attempt: number): PhotoPlan {
  const step = Math.min(Math.max(Math.trunc(attempt), 0), SHRINK_ATTEMPTS - 1);
  const quality = QUALITY[step];
  if (kind === 'drivers') {
    const side = Math.min(srcWidth, srcHeight);               // the biggest centred square
    const edge = Math.max(1, Math.min(side, DRIVER_EDGE[step]));
    return { sx: Math.floor((srcWidth - side) / 2), sy: Math.floor((srcHeight - side) / 2), sw: side, sh: side, width: edge, height: edge, quality };
  }
  const scale = Math.min(1, VEHICLE_EDGE[step] / Math.max(srcWidth, srcHeight));
  return { sx: 0, sy: 0, sw: srcWidth, sh: srcHeight, width: Math.max(1, Math.round(srcWidth * scale)), height: Math.max(1, Math.round(srcHeight * scale)), quality };
}

export function formatSize(bytes: number): string {
  if (bytes < 1000) return `${bytes} B`;
  if (bytes < 1_000_000) return `${Math.round(bytes / 1000)} KB`;
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

export function isPicture(type: string): boolean {
  return type === 'image/jpeg' || type === 'image/png';
}

/** '' when the file can be tried, otherwise why not (said before anything is read or sent). */
export function fileProblem(file: FileInfo, lang: Lang): string {
  const ar = lang === 'ar';
  if (!isPicture(file.type)) {
    return ar ? `«${file.name}»: النوع غير مقبول. اختر صورة JPEG أو PNG.` : `"${file.name}": this type is not accepted. Choose a JPEG or PNG picture.`;
  }
  if (file.size <= 0) return ar ? `«${file.name}»: الملف فارغ.` : `"${file.name}": the file is empty.`;
  if (file.size > MAX_INPUT_BYTES) {
    return ar ? `«${file.name}»: الملف كبير جداً (أكثر من ${formatSize(MAX_INPUT_BYTES)}). اختر صورة أصغر.` : `"${file.name}": the file is too large (over ${formatSize(MAX_INPUT_BYTES)}). Choose a smaller picture.`;
  }
  return '';
}

/** '' when a picture of this size in pixels can be used, otherwise why not. */
export function sizeProblem(width: number, height: number, lang: Lang): string {
  if (Math.min(width, height) < MIN_SIDE_PIXELS) {
    return lang === 'ar' ? `الصورة صغيرة جداً؛ يجب ألا يقل أي ضلع عن ${MIN_SIDE_PIXELS} بكسل.` : `The picture is too small; each side must be at least ${MIN_SIDE_PIXELS} pixels.`;
  }
  return '';
}

export type PhotoWords = {
  title: string; none: string; loading: string; add: string; change: string; remove: string; hint: string; saving: string; saved: string; removed: string;
  confirmRemove: string; couldNotOpen: string; couldNotLoad: string; couldNotSave: string; couldNotRemove: string; tooLarge: string;
  alt: (subject: string) => string; reading: string; kept: string;
};

/** Every text of the photo block, in English and Arabic. `creating` is the add page (the photo is kept until the record exists). */
export function photoWords(kind: PhotoKind, lang: Lang, creating: boolean): PhotoWords {
  const ar = lang === 'ar';
  const driver = kind === 'drivers';
  const title = driver ? (ar ? 'صورة السائق' : 'Driver photo') : (ar ? 'صورة المركبة' : 'Vehicle photo');
  const save = ar
    ? (creating ? (driver ? 'تُحفظ الصورة عند إضافة السائق.' : 'تُحفظ الصورة عند إضافة المركبة.') : 'تُحفظ الصورة فور اختيارها.')
    : (creating ? (driver ? 'The photo is saved when you add the driver.' : 'The photo is saved when you add the vehicle.') : 'The photo is saved as soon as you choose it.');
  return {
    title,
    none: ar ? 'لا توجد صورة بعد.' : 'No photo yet.',
    loading: ar ? 'جارٍ تحميل الصورة…' : 'Loading the photo…',
    add: ar ? 'إضافة صورة' : 'Add a photo',
    change: ar ? 'تغيير الصورة' : 'Change the photo',
    remove: ar ? 'حذف الصورة' : 'Remove the photo',
    hint: `${save} ${ar ? 'صورة JPEG أو PNG، وتُصغَّر تلقائياً قبل الإرسال.' : 'A JPEG or PNG picture; it is made smaller automatically.'}`,
    reading: ar ? 'جارٍ تجهيز الصورة…' : 'Preparing the photo…',
    saving: ar ? 'جارٍ حفظ الصورة…' : 'Saving the photo…',
    saved: ar ? 'تم حفظ الصورة.' : 'The photo is saved.',
    kept: ar ? (driver ? 'الصورة جاهزة وستُحفظ عند إضافة السائق.' : 'الصورة جاهزة وستُحفظ عند إضافة المركبة.')
      : (driver ? 'The photo is ready and will be saved when you add the driver.' : 'The photo is ready and will be saved when you add the vehicle.'),
    removed: ar ? 'تم حذف الصورة.' : 'The photo was removed.',
    confirmRemove: ar ? (driver ? 'حذف صورة هذا السائق؟' : 'حذف صورة هذه المركبة؟') : (driver ? "Remove this driver's photo?" : "Remove this vehicle's photo?"),
    couldNotOpen: ar ? 'تعذّر فتح الصورة. اختر صورة JPEG أو PNG أخرى.' : 'The picture could not be opened. Choose another JPEG or PNG picture.',
    couldNotLoad: ar ? 'تعذّر تحميل الصورة.' : 'The photo could not be loaded.',
    couldNotSave: ar ? 'تعذّر حفظ الصورة.' : 'The photo could not be saved.',
    couldNotRemove: ar ? 'تعذّر حذف الصورة.' : 'The photo could not be removed.',
    tooLarge: ar ? 'الصورة كبيرة جداً حتى بعد تصغيرها. اختر صورة أصغر.' : 'The picture is too large even after it was made smaller. Choose a smaller one.',
    alt: (subject: string) => (subject ? `${title}: ${subject}` : title),
  };
}

/** The server's reason when it has one (its `detail`, a text or a list of problems), otherwise `fallback`. */
export function serverReason(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (Array.isArray(detail)) {
    const first = detail.find((item) => item && typeof item.msg === 'string');
    if (first) return String(first.msg);
  }
  return fallback;
}

/** The address of a photo on the server. */
export function photoPath(kind: PhotoKind, ownerId: number, part: '' | '/info' = ''): string {
  return `/api/v1/${kind}/${ownerId}/photo${part}`;
}
