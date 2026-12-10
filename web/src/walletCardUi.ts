// Setting up the Apple Wallet card from the dashboard: the words and the small rules. The server's side is
// backend/app/features/wallet_card_setup.py. No imports: web/tests run this with plain Node.
type Lang = 'en' | 'ar';

export type WalletStatus = {
  ready: boolean; source: 'environment' | 'dashboard' | null; step: 'request' | 'certificate' | 'ready';
  has_request: boolean; problem: string;
  certificate: { pass_type_id?: string; team_id?: string; expires_on?: string } | null;
};

export const APPLE_CERTIFICATES_URL = 'https://developer.apple.com/account/resources/certificates/add';

export function readStatus(value: unknown): WalletStatus {
  const v = (value && typeof value === 'object' ? value : {}) as Record<string, any>;
  const step = v.step === 'ready' || v.step === 'certificate' ? v.step : 'request';
  return { ready: v.ready === true, source: v.source === 'environment' || v.source === 'dashboard' ? v.source : null, step,
    has_request: v.has_request === true, problem: typeof v.problem === 'string' ? v.problem : '',
    certificate: v.certificate && typeof v.certificate === 'object' ? v.certificate : null };
}

/** The one line under the title: where the setup stands. */
export function statusLine(status: WalletStatus, lang: Lang): string {
  const en = lang === 'en';
  if (status.ready && status.source === 'environment') return en ? 'On. Set up in the server settings.' : 'مفعّلة. مضبوطة من إعدادات الخادم.';
  if (status.ready) {
    const c = status.certificate || {};
    return en ? `On. ${c.pass_type_id || ''} · certificate valid until ${c.expires_on || '?'}` : `مفعّلة. ${c.pass_type_id || ''} · الشهادة صالحة حتى ${c.expires_on || '?'}`;
  }
  if (status.step === 'certificate') return en ? 'Waiting for Apple\'s certificate (step 3).' : 'بانتظار شهادة Apple (الخطوة 3).';
  return en ? 'Off. Drivers do not see the card yet.' : 'متوقفة. لا يرى السائقون البطاقة بعد.';
}

/** Days until the certificate ends (it lasts a year); null when unknown. */
export function daysLeft(expiresOn: string | undefined, today: Date): number | null {
  if (!expiresOn || !/^\d{4}-\d{2}-\d{2}$/.test(expiresOn)) return null;
  const end = Date.parse(expiresOn + 'T00:00:00Z'), now = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  return Math.round((end - now) / 86400000);
}

export function expiryWarning(status: WalletStatus, today: Date, lang: Lang): string {
  if (!status.ready || status.source !== 'dashboard') return '';
  const left = daysLeft(status.certificate?.expires_on, today);
  if (left === null || left > 30) return '';
  if (left < 0) return lang === 'en' ? 'The certificate has ended. Create a new request and certificate; cards cannot be made until then.' : 'انتهت الشهادة. أنشئ طلباً وشهادة جديدين؛ لا يمكن إصدار البطاقات قبل ذلك.';
  return lang === 'en' ? `The certificate ends in ${left} days. Create a new request and certificate before then.` : `تنتهي الشهادة خلال ${left} يوماً. أنشئ طلباً وشهادة جديدين قبل ذلك.`;
}

export const STEPS: Record<Lang, [string, string, string]> = {
  en: ['Press "Create signing request". A small file is saved to this device.',
       'At Apple: Certificates, "+", choose "Pass Type ID Certificate", pick your Pass Type ID, upload that file, then download the certificate (.cer).',
       'Come back here and upload the .cer file. The card switches on by itself.'],
  ar: ['اضغط «إنشاء طلب التوقيع». يُحفظ ملف صغير على هذا الجهاز.',
       'في Apple: Certificates ثم «+» واختر «Pass Type ID Certificate»، اختر معرّف البطاقة، ارفع ذلك الملف، ثم نزّل الشهادة (‎.cer).',
       'ارجع إلى هنا وارفع ملف ‎.cer. تتفعّل البطاقة تلقائياً.'],
};

/** A chosen file as base64, without the "data:...;base64," head a browser puts in front. */
export const fromDataUrl = (dataUrl: string): string => (dataUrl.includes(',') ? dataUrl.slice(dataUrl.indexOf(',') + 1) : dataUrl);

export const certificateBody = (certificate: string, intermediate = '') =>
  (intermediate ? { certificate_base64: certificate, intermediate_base64: intermediate } : { certificate_base64: certificate });

/** The server could not fetch Apple's intermediate certificate itself (HTTP 424): ask for that file too. */
export const needsIntermediate = (message: string): boolean => /intermediate certificate/i.test(message) && /could not fetch/i.test(message);
