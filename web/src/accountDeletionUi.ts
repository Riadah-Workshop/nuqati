// Deleting an account and a copy of one's own data (December 2026): words and small rules, no imports on purpose, so they are
// tested with plain Node (tests/accountDeletion.test.ts). Server: backend/app/features/account_lifecycle.py.

export type Lang = 'en' | 'ar';
export type Status = 'pending' | 'completed' | 'declined' | 'cancelled';
export type Source = 'app' | 'web' | 'public';

export const PUBLIC_PATH = '/delete-account';

const STATUS: Record<Status, [string, string]> = {
  pending: ['Waiting', 'بانتظار الإجراء'],
  completed: ['Deleted', 'تم الحذف'],
  declined: ['Declined', 'مرفوض'],
  cancelled: ['Taken back', 'سحبه صاحبه'],
};
const SOURCE: Record<Source, [string, string]> = {
  app: ['From the app', 'من التطبيق'],
  web: ['From My account', 'من صفحة حسابي'],
  public: ['Public page (confirm who it is)', 'الصفحة العامة (تحقّق من الهوية)'],
};

export function statusLabel(status: string, lang: Lang): string {
  const words = STATUS[status as Status];
  return words ? words[lang === 'ar' ? 1 : 0] : status;
}

export function sourceLabel(source: string, lang: Lang): string {
  const words = SOURCE[source as Source];
  return words ? words[lang === 'ar' ? 1 : 0] : source;
}

/** What happens, in the words both My account and the public page show. */
export function whatHappens(lang: Lang): string[] {
  return lang === 'ar'
    ? ['تُتم شركتك الطلب عادة خلال 30 يوماً، وتصلك رسالة عند ذلك.',
      'يُزال اسمك وبريدك ورقم هاتفك ورقم الإقامة / الهوية وصورتك، وتنتهي كل جلساتك. لا يمكن استعادة الحساب.',
      'تبقى سجلات الرحلات والنقاط والمركبات لدى الشركة دون اسمك، لأسباب السلامة والتأمين والأنظمة.',
      'يمكنك سحب الطلب قبل إتمامه.']
    : ['Your company completes the request, normally within 30 days, and you are told when it is done.',
      'Your name, email, phone, Iqama / ID number and photo are removed and every session ends. The account cannot be restored.',
      'Trip, score and vehicle records stay with the company without your name, for safety, insurance and legal reasons.',
      'You can take the request back until it is completed.'];
}

/** A public request needs an email address or a phone number (8 to 15 digits); the server checks the same. */
export function contactOk(value: string): boolean {
  const text = value.trim();
  if (/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(text)) return true;
  const digits = text.replace(/\D/g, '');
  return digits.length >= 8 && digits.length <= 15 && /^[+\d\s().-]+$/.test(text);
}

/** The file name the server gives the copy of one's data, for browsers that ignore the header. */
export function exportFileName(now: Date): string {
  const y = now.getUTCFullYear();
  const m = String(now.getUTCMonth() + 1).padStart(2, '0');
  const d = String(now.getUTCDate()).padStart(2, '0');
  return `nuqati-my-data-${y}${m}${d}.json`;
}
