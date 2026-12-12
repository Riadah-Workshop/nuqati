// Setting up the Google Wallet card (Android) from the dashboard: the words and the small rules. The server's side is
// backend/app/features/google_wallet.py. No imports: web/tests run this with plain Node.
type Lang = 'en' | 'ar';

export type GoogleWalletStatus = { ready: boolean; problem: string; logo: boolean; setup: { issuer_id?: string; client_email?: string } | null };

export const GOOGLE_WALLET_CONSOLE_URL = 'https://pay.google.com/business/console';
export const MAX_KEY_FILE_CHARS = 20000;

export function readGoogleStatus(value: unknown): GoogleWalletStatus {
  const v = (value && typeof value === 'object' ? value : {}) as Record<string, any>;
  return { ready: v.ready === true, problem: typeof v.problem === 'string' ? v.problem : '', logo: v.logo !== false,
    setup: v.setup && typeof v.setup === 'object' ? { issuer_id: String(v.setup.issuer_id || ''), client_email: String(v.setup.client_email || '') } : null };
}

export function googleStatusLine(status: GoogleWalletStatus, lang: Lang): string {
  const en = lang === 'en';
  if (status.ready) return en ? `On. Issuer ${status.setup?.issuer_id || ''}` : `مفعّلة. المُصدر ${status.setup?.issuer_id || ''}`;
  if (status.setup) return en ? 'Needs attention.' : 'تحتاج إلى مراجعة.';
  return en ? 'Off. Drivers on Android do not see the card yet.' : 'متوقفة. لا يرى سائقو أندرويد البطاقة بعد.';
}

/** What is wrong with what was typed and chosen, before anything is sent ('' when it can be sent). */
export function googleFormProblem(issuerId: string, keyFile: string, lang: Lang): string {
  const en = lang === 'en';
  if (!/^\d{6,24}$/.test(issuerId.replace(/\s+/g, ''))) return en ? 'Type the Issuer ID: the long number shown in the Google Pay & Wallet console.' : 'اكتب رقم المُصدر: الرقم الطويل الظاهر في لوحة Google Pay & Wallet.';
  if (!keyFile.trim()) return en ? 'Choose the service account\'s key file (.json).' : 'اختر ملف مفتاح حساب الخدمة (‎.json).';
  if (keyFile.length > MAX_KEY_FILE_CHARS) return en ? 'This file is too large to be a key file.' : 'هذا الملف أكبر من أن يكون ملف مفتاح.';
  let data: any = null;
  try { data = JSON.parse(keyFile); } catch { data = null; }
  if (!data || typeof data !== 'object' || data.type !== 'service_account') return en ? 'This is not a service account key file. In Google Cloud: the service account, Keys, Add key, JSON.' : 'هذا ليس ملف مفتاح حساب خدمة. في Google Cloud: حساب الخدمة، المفاتيح، إضافة مفتاح، JSON.';
  return '';
}

export function googleSetupBody(issuerId: string, keyFile: string) { return { issuer_id: issuerId.replace(/\s+/g, ''), key_file: keyFile }; }

export const GOOGLE_STEPS: Record<Lang, string[]> = {
  en: [
    'In the Google Pay & Wallet console, create the business and fill in the Business Profile.',
    'Open "Google Wallet API" there, note the Issuer ID, and add the Gmail addresses of a few test drivers as test accounts.',
    'In Google Cloud, create a service account, give it access as a user in the Wallet console, and download its key as a JSON file.',
    'Type the Issuer ID and choose the key file here. Test drivers then see "My card in Google Wallet" in the app\'s Settings.',
    'When the card looks right, request publishing access in the console so that every driver can save it.',
  ],
  ar: [
    'في لوحة Google Pay & Wallet أنشئ النشاط التجاري واملأ الملف التجاري.',
    'افتح «Google Wallet API» هناك، ودوّن رقم المُصدر، وأضف عناوين Gmail لبعض السائقين كحسابات اختبار.',
    'في Google Cloud أنشئ حساب خدمة، وامنحه صلاحية مستخدم في لوحة المحفظة، ونزّل مفتاحه كملف JSON.',
    'اكتب رقم المُصدر واختر ملف المفتاح هنا. يرى سائقو الاختبار «بطاقتي في محفظة Google» في إعدادات التطبيق.',
    'عندما تبدو البطاقة صحيحة، اطلب صلاحية النشر من اللوحة ليتمكن كل سائق من حفظها.',
  ],
};
