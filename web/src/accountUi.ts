// My account (December 2026): the dashboard password rule and the words of the account pages. No imports on purpose, so it is
// tested with plain Node (tests/account.test.ts). The server has the same rule (backend/app/dashboard_password.py) and checks again.

export type Lang = 'en' | 'ar';

export const MIN_LENGTH = 12;
export const MAX_LENGTH = 128;

// Lower-case letters of a password once digits and symbols are removed; the same list as dashboard_password.COMMON_WORDS.
const COMMON_WORDS = new Set([
  'password', 'passw', 'passwd', 'qwerty', 'qwertyuiop', 'asdfgh', 'asdfghjkl', 'zxcvbnm', 'abc', 'abcd', 'abcdef', 'abcdefgh',
  'admin', 'administrator', 'welcome', 'letmein', 'iloveyou', 'nuqati', 'riadah', 'alriadah', 'solutions', 'saudi', 'riyadh',
  'khobar', 'company', 'manager', 'fleet', 'user', 'test', 'changeme',
]);

export type PasswordProblem = '' | 'length' | 'weak' | 'mismatch';

export function passwordProblem(password: string, email = '', confirm?: string): PasswordProblem {
  if (password.length < MIN_LENGTH || password.length > MAX_LENGTH) return 'length';
  const lowered = password.toLowerCase();
  if (new Set(lowered).size <= 2) return 'weak';
  const letters = lowered.replace(/[^a-z]/g, '');
  if (COMMON_WORDS.has(letters) || /^\p{Nd}+$/u.test(lowered) || (!letters && new Set(lowered).size < 6)) return 'weak';
  const name = (email.split('@')[0] || '').toLowerCase();
  if (name.length >= 4 && lowered.includes(name)) return 'weak';
  if (confirm !== undefined && confirm !== password) return 'mismatch';
  return '';
}

const PROBLEM_WORDS: Record<Exclude<PasswordProblem, ''>, [string, string]> = {
  length: ['Use 12 to 128 characters.', 'استخدم من 12 إلى 128 حرفاً.'],
  weak: ['This password is too easy to guess. Avoid your email name, repeated characters and a common word with numbers; a short sentence works well.',
    'كلمة المرور هذه سهلة التخمين. تجنّب اسم بريدك والأحرف المكررة والكلمات الشائعة مع أرقام؛ الجملة القصيرة خيار جيد.'],
  mismatch: ['The two new passwords are not the same.', 'كلمتا المرور الجديدتان غير متطابقتين.'],
};

export function problemText(problem: PasswordProblem, lang: Lang): string {
  return problem ? PROBLEM_WORDS[problem][lang === 'ar' ? 1 : 0] : '';
}

// The server's own English sentences, said in the page's language. Anything else is shown as the server wrote it.
const SERVER_WORDS: Record<string, string> = {
  'Current password is incorrect': 'كلمة المرور الحالية غير صحيحة',
  'Choose a different password': 'اختر كلمة مرور مختلفة عن الحالية',
  'The password needs 12 to 128 characters': 'تحتاج كلمة المرور إلى 12 حتى 128 حرفاً',
  'This password is too easy to guess: avoid your email name, repeated characters and a common word with numbers':
    'كلمة المرور سهلة التخمين: تجنّب اسم بريدك والأحرف المكررة والكلمات الشائعة مع أرقام',
  'Invalid or expired reset link': 'رابط إعادة التعيين غير صالح أو منتهي الصلاحية',
  'Email already in use': 'البريد الإلكتروني مستخدم في حساب آخر',
  'Email is unchanged': 'هذا هو بريدك الحالي',
  'Enter your name': 'اكتب اسمك',
  'Too many attempts. Please try again later.': 'محاولات كثيرة. حاول لاحقاً.',
};

export function serverText(message: string, lang: Lang): string {
  const clean = message.replace(/^Error:\s*/, '');
  return lang === 'ar' ? SERVER_WORDS[clean] || clean : clean;
}

export function cleanName(value: string): string {
  return value.split(/\s+/).filter(Boolean).join(' ');
}

export function nameProblem(value: string): boolean {
  const name = cleanName(value);
  return name.length < 2 || name.length > 160;
}
