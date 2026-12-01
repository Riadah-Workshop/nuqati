// Pure helpers for the Messages and Recognition tabs. No imports on purpose: web/tests/ui_logic.test.ts runs this file with
// plain Node (no browser, no bundler), so the rules that decide what a manager can send or publish are tested in CI.

export type Lang = 'en' | 'ar';

export const CATEGORIES = ['announcement', 'advertising', 'meeting', 'recognition', 'other'] as const;
export type Category = (typeof CATEGORIES)[number];

export const TITLE_MAX = 160;
export const BODY_MAX = 4000;

const CATEGORY_TEXT: Record<Category, { en: string; ar: string }> = {
  announcement: { en: 'Announcement', ar: 'إعلان' },
  advertising: { en: 'Advertising', ar: 'دعاية' },
  meeting: { en: 'Meeting', ar: 'اجتماع' },
  recognition: { en: 'Recognition', ar: 'تكريم' },
  other: { en: 'Other', ar: 'أخرى' },
};

export function categoryText(category: string, lang: Lang): string {
  const found = CATEGORY_TEXT[category as Category];
  return found ? found[lang] : category;
}

// ---- messages ------------------------------------------------------------------------------------------------------------

export type AudienceKind = 'all' | 'sites' | 'drivers';
export type AudienceInfo = { reachable: number; sites: { name: string; drivers: number }[]; drivers: { id: number; name: string; site: string }[] };

/** How many drivers a choice will reach, as the server will count it (site names match ignoring case and blanks). */
export function recipientCount(kind: AudienceKind, info: AudienceInfo, sites: string[], driverIds: number[]): number {
  if (kind === 'all') return info.reachable;
  if (kind === 'sites') {
    const wanted = new Set(sites.map((s) => s.trim().toLowerCase()));
    return info.sites.filter((s) => wanted.has(s.name.trim().toLowerCase())).reduce((sum, s) => sum + s.drivers, 0);
  }
  const known = new Set(info.drivers.map((d) => d.id));
  return new Set(driverIds.filter((id) => known.has(id))).size;
}

export type MessageDraft = {
  title: string; body: string; category: string; kind: AudienceKind; sites: string[]; driverIds: number[];
  meetingAt: string; expiresAt: string; // values of <input type="datetime-local">, '' when empty
};

/** The first problem with a draft, in the manager's language, or '' when it can be sent. */
export function messageProblem(draft: MessageDraft, count: number, lang: Lang, now: Date = new Date()): string {
  const ar = lang === 'ar';
  if (!draft.title.trim()) return ar ? 'اكتب عنوان الرسالة' : 'Write a title';
  if (draft.title.trim().length > TITLE_MAX) return ar ? `العنوان أطول من ${TITLE_MAX} حرفاً` : `The title is longer than ${TITLE_MAX} characters`;
  if (!draft.body.trim()) return ar ? 'اكتب نص الرسالة' : 'Write the message';
  if (draft.body.trim().length > BODY_MAX) return ar ? `الرسالة أطول من ${BODY_MAX} حرفاً` : `The message is longer than ${BODY_MAX} characters`;
  if (!(CATEGORIES as readonly string[]).includes(draft.category)) return ar ? 'اختر نوع الرسالة' : 'Choose a category';
  if (draft.kind === 'sites' && draft.sites.length === 0) return ar ? 'اختر موقعاً واحداً على الأقل' : 'Choose at least one site';
  if (draft.kind === 'drivers' && draft.driverIds.length === 0) return ar ? 'اختر سائقاً واحداً على الأقل' : 'Choose at least one driver';
  if (count < 1) return ar ? 'لا يوجد سائق يمكنه استلام هذه الرسالة' : 'No driver can receive this message';
  if (draft.meetingAt && Number.isNaN(new Date(draft.meetingAt).getTime())) return ar ? 'وقت الاجتماع غير صالح' : 'The meeting time is not valid';
  if (draft.expiresAt) {
    const expires = new Date(draft.expiresAt);
    if (Number.isNaN(expires.getTime())) return ar ? 'وقت الانتهاء غير صالح' : 'The expiry time is not valid';
    if (expires.getTime() <= now.getTime()) return ar ? 'يجب أن يكون وقت الانتهاء في المستقبل' : 'The expiry must be in the future';
  }
  return '';
}

/** Body of POST /api/v1/announcements. A <datetime-local> value is local time without a zone; the server needs one, so it is sent as UTC. */
export function messagePayload(draft: MessageDraft, companyId: number | null) {
  const iso = (value: string) => (value ? new Date(value).toISOString() : null);
  return {
    title: draft.title.trim(), body: draft.body.trim(), category: draft.category,
    audience: { kind: draft.kind, sites: draft.kind === 'sites' ? draft.sites : [], driver_ids: draft.kind === 'drivers' ? draft.driverIds : [] },
    meeting_at: iso(draft.meetingAt), expires_at: iso(draft.expiresAt),
    ...(companyId ? { company_id: companyId } : {}),
  };
}

export function audienceSummary(kind: string, audience: { sites?: string[]; driver_ids?: number[] } | null | undefined, lang: Lang): string {
  const ar = lang === 'ar';
  if (kind === 'sites') return (ar ? 'المواقع: ' : 'Sites: ') + ((audience && audience.sites) || []).join(', ');
  if (kind === 'drivers') {
    const n = ((audience && audience.driver_ids) || []).length;
    return n === 1 ? (ar ? 'سائق واحد' : 'One driver') : ar ? `${n} سائقين` : `${n} drivers`;
  }
  return ar ? 'جميع السائقين' : 'All drivers';
}

// ---- recognition ---------------------------------------------------------------------------------------------------------

/** 'YYYY-MM' of the last `count` months, newest first, starting with the month before `now` (a running month cannot be published). */
export function recentMonths(now: Date, count: number): string[] {
  const out: string[] = [];
  let year = now.getUTCFullYear();
  let month = now.getUTCMonth(); // 0-based: this is already "the month before the current one" in 1-based terms
  for (let i = 0; i < count; i += 1) {
    if (month === 0) { year -= 1; month = 12; }
    out.push(`${year}-${String(month).padStart(2, '0')}`);
    month -= 1;
  }
  return out;
}

const MONTHS: Record<Lang, string[]> = {
  en: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
  ar: ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'],
};

export function monthTitle(month: string, lang: Lang): string {
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  if (!match) return month;
  const index = Number(match[2]) - 1;
  return index >= 0 && index < 12 ? `${MONTHS[lang][index]} ${match[1]}` : month;
}

const REASON_TEXT: Record<string, { en: string; ar: string }> = {
  excluded: { en: 'Removed by a manager', ar: 'استبعده المدير' },
  inactive: { en: 'Driver not active', ar: 'السائق غير نشط' },
  no_score: { en: 'No score (not enough driving data)', ar: 'لا توجد نتيجة (بيانات قيادة غير كافية)' },
  distance: { en: 'Below the minimum distance', ar: 'أقل من الحد الأدنى للمسافة' },
  active_days: { en: 'Below the minimum active days', ar: 'أقل من الحد الأدنى لأيام النشاط' },
};

export function reasonText(reason: string | null | undefined, lang: Lang): string {
  if (!reason) return '';
  const found = REASON_TEXT[reason];
  return found ? found[lang] : reason;
}

export function medalOf(rank: number | null | undefined): 'gold' | 'silver' | 'bronze' | null {
  return rank === 1 ? 'gold' : rank === 2 ? 'silver' : rank === 3 ? 'bronze' : null;
}

export function medalEmoji(rank: number | null | undefined): string {
  const medal = medalOf(rank);
  return medal === 'gold' ? '🥇' : medal === 'silver' ? '🥈' : medal === 'bronze' ? '🥉' : '';
}

/** A score for display: whole numbers stay whole, Flexible RAG scores keep up to 3 decimals. */
export function scoreText(score: number | null | undefined): string {
  if (score === null || score === undefined || Number.isNaN(score)) return '—';
  return Number.isInteger(score) ? String(score) : String(Math.round(score * 1000) / 1000);
}

export function directionNote(direction: string, lang: Lang): string {
  const lower = direction === 'lower_is_better';
  if (lang === 'ar') return lower ? 'الأقل أفضل (نموذج RAG المرن)' : 'الأعلى أفضل (من 100)';
  return lower ? 'Lower is better (Flexible RAG)' : 'Higher is better (out of 100)';
}

/** Ranks in the order shown: eligible drivers by rank (ties side by side), then those who do not qualify. */
export function sortEntries<T extends { rank: number | null; eligible: boolean; name: string }>(entries: T[]): T[] {
  return [...entries].sort((a, b) => {
    if (a.eligible !== b.eligible) return a.eligible ? -1 : 1;
    if (a.eligible && b.eligible && a.rank !== b.rank) return (a.rank ?? 0) - (b.rank ?? 0);
    return a.name.localeCompare(b.name);
  });
}

/** Why the publish button is disabled, or '' when it can be used. */
export function publishBlocker(info: { published: boolean; can_publish: boolean; publishable_from: string; eligibleCount: number }, lang: Lang): string {
  const ar = lang === 'ar';
  if (info.published) return ar ? 'تم نشر هذا الشهر' : 'This month is already published';
  if (!info.can_publish) {
    const from = info.publishable_from ? info.publishable_from.slice(0, 10) : '';
    return ar ? `يمكن النشر ابتداءً من ${from}` : `Can be published from ${from}`;
  }
  if (info.eligibleCount < 1) return ar ? 'لا يوجد سائق مؤهل هذا الشهر' : 'No driver is eligible this month';
  return '';
}

// ---------------------------------------------------------------- certificate (src/Certificate.tsx)
export type CertificateAward = {
  name: string; kind: string; rank: number | null; score: number; certificate_no: string | null; revoked_at?: string | null;
};
export type CertificateTone = 'gold' | 'silver' | 'bronze' | 'improved';
export type Bilingual = { en: string; ar: string };

/** Certificates exist for ranks 1 to 3 and for "most improved"; a revoked award has none and a record without a number has none. */
export function canIssueCertificate(award: Pick<CertificateAward, 'kind' | 'rank' | 'certificate_no' | 'revoked_at'>): boolean {
  if (award.revoked_at || !award.certificate_no) return false;
  return award.kind === 'most_improved' || (award.kind === 'rank' && medalOf(award.rank) !== null);
}

export function certificateTone(award: Pick<CertificateAward, 'kind' | 'rank'>): CertificateTone {
  if (award.kind === 'most_improved') return 'improved';
  return medalOf(award.rank) ?? 'improved';
}

/** The driver's name is the one long, unpredictable line on the page: the type size steps down so it stays on one or two lines. */
export function nameFontPx(name: string): number {
  const length = Array.from(name.trim()).length;
  return length <= 20 ? 60 : length <= 30 ? 50 : length <= 42 ? 42 : length <= 56 ? 34 : 28;
}

const HEADING: Record<CertificateTone, Bilingual> = {
  gold: { en: 'Best Driver', ar: 'أفضل سائق' },
  silver: { en: 'Second Place Driver', ar: 'سائق المركز الثاني' },
  bronze: { en: 'Third Place Driver', ar: 'سائق المركز الثالث' },
  improved: { en: 'Most Improved Driver', ar: 'السائق الأكثر تحسناً' },
};

/** Everything the printed certificate says, in both languages at once (the sheet shows Arabic and English together). */
export function certificateText(award: CertificateAward, month: string, direction: string, issuedAt?: string | null) {
  const tone = certificateTone(award);
  const monthName: Bilingual = { en: monthTitle(month, 'en'), ar: monthTitle(month, 'ar') };
  const improved = tone === 'improved';
  const lower = direction === 'lower_is_better';
  const score = scoreText(award.score);
  return {
    tone,
    heading: HEADING[tone],
    month: monthName,
    reason: {
      en: improved ? `in recognition of the greatest improvement in safe driving in ${monthName.en}` : `in recognition of safe and responsible driving in ${monthName.en}`,
      ar: improved ? `تقديراً لأكبر تحسّن في القيادة الآمنة خلال شهر ${monthName.ar}` : `تقديراً للقيادة الآمنة والمسؤولة خلال شهر ${monthName.ar}`,
    },
    score: {
      en: lower ? `Score: ${score} (lower is better)` : `Score: ${score} out of 100`,
      ar: lower ? `الدرجة: ${score} (الأقل أفضل)` : `الدرجة: ${score} من 100`,
    },
    nameSize: nameFontPx(award.name),
    number: award.certificate_no || '',
    // the day the month was published (Saudi time); empty when the server did not send it
    issued: issuedAt ? { en: `Issued on ${issueDateText(issuedAt, 'en')}`, ar: `تاريخ الإصدار ${issueDateText(issuedAt, 'ar')}` } : null,
    scan: { en: 'Scan to check this certificate', ar: 'امسح الرمز للتحقق من الشهادة' },
  };
}

// ---------------------------------------------------------------- issue date, QR code and the public check page

/** The day of an ISO timestamp in Saudi time, written out ("1 December 2026" / "1 ديسمبر 2026", Gregorian, Western digits). */
export function issueDateText(iso: string | null | undefined, lang: Lang): string {
  if (!iso) return '';
  const time = new Date(iso);
  if (Number.isNaN(time.getTime())) return '';
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(time);
  const pick = (type: string) => parts.find((part) => part.type === type)?.value ?? '';
  const month = Number(pick('month'));
  return `${Number(pick('day'))} ${MONTHS[lang][month - 1]} ${pick('year')}`;
}

/** The letters and digits of a certificate number: no 0 O 1 I L U, so a number read aloud or typed from paper cannot be mistaken.
 *  The same alphabet as backend/app/recognition_logic.py (a contract test keeps them equal). */
export const CERTIFICATE_ALPHABET = '23456789ABCDEFGHJKMNPQRSTVWXYZ';

/** NQ-XXXX-XXXX-XXXX from whatever was typed or scanned (any case, spaces, the NQ- prefix optional), or null. Same rule as the server. */
export function normaliseCertificateNumber(text: unknown): string | null {
  if (typeof text !== 'string') return null;
  const cleaned = text.normalize('NFKC').trim().toUpperCase().replace(/\s+/g, '');
  const body = (cleaned.startsWith('NQ-') ? cleaned.slice(3) : cleaned).replace(/-/g, '');
  if (body.length !== 12 || Array.from(body).some((ch) => !CERTIFICATE_ALPHABET.includes(ch))) return null;
  return `NQ-${body.slice(0, 4)}-${body.slice(4, 8)}-${body.slice(8)}`;
}

/** The address the QR code on a certificate opens: the dashboard's own address and the public check page (App.tsx reads `?certificate=`). */
export function verifyUrl(origin: string, number: string): string {
  return `${origin.replace(/\/+$/, '')}/?certificate=${number}`;
}

/** The certificate number asked for in a page address (`?certificate=NQ-...`), normalised; null when absent or not a number. */
export function certificateNumberFromSearch(search: string): string | null {
  const found = /[?&]certificate=([^&#]*)/.exec(search);
  if (!found) return null;
  let value = found[1];
  try { value = decodeURIComponent(value.replace(/\+/g, ' ')); } catch { return null; }
  return normaliseCertificateNumber(value);
}

/** What the server says about a number (GET /api/v1/public/certificates/{number}); never the driver's name. */
export type CertificateCheck = { status: 'valid' | 'revoked'; kind: 'rank' | 'most_improved'; rank: number | null; month: string };

/** The award a checked certificate stands for, in both languages ("Best Driver", "Second Place Driver", ...). */
export function checkedAward(check: Pick<CertificateCheck, 'kind' | 'rank'>): Bilingual {
  return HEADING[certificateTone(check)];
}

export function checkedStatus(status: string): Bilingual & { tone: 'valid' | 'revoked' } {
  return status === 'valid'
    ? { tone: 'valid', en: 'Valid certificate', ar: 'شهادة صحيحة' }
    : { tone: 'revoked', en: 'This certificate has been revoked', ar: 'تم إلغاء هذه الشهادة' };
}

/** What the public check page says when there is no result to show (both languages at once, the page is for anyone who scans a certificate). */
export function checkFailure(kind: 'invalid' | 'missing' | 'busy' | 'error'): Bilingual {
  switch (kind) {
    case 'invalid': return { en: 'This is not a certificate number. A number looks like NQ-XXXX-XXXX-XXXX.', ar: 'هذا ليس رقم شهادة. يبدو الرقم هكذا: NQ-XXXX-XXXX-XXXX' };
    case 'missing': return { en: 'No certificate with this number was found. Check the number on the paper; if it is right, the certificate is not genuine.', ar: 'لم يتم العثور على شهادة بهذا الرقم. تأكد من الرقم المطبوع؛ وإن كان صحيحاً فالشهادة غير أصلية.' };
    case 'busy': return { en: 'Too many checks from this connection. Please try again in a few minutes.', ar: 'عدد كبير من محاولات التحقق من هذا الاتصال. حاول مجدداً بعد دقائق.' };
    default: return { en: 'The check could not be completed. Please try again.', ar: 'تعذّر إكمال التحقق. حاول مرة أخرى.' };
  }
}

/** The one sentence under every result: what the page proves and what it does not say. */
export const CHECK_NOTE: Bilingual = {
  en: 'This page confirms that the number exists and what it was awarded for. It does not show who received it: compare the award and the month with the certificate in your hands.',
  ar: 'تؤكد هذه الصفحة أن الرقم موجود وما مُنحت عنه الشهادة، ولا تعرض اسم صاحبها: قارن الجائزة والشهر مع الشهادة التي بين يديك.',
};
