// Helping someone who cannot sign in, and a password an administrator chose (December 2026). Nuqati has no sign-up: administrators
// make the accounts, so they also send reset links and lift a sign-in block. Small rules, no imports on purpose, so they are tested
// with plain Node (tests/accountHelp.test.ts). Server: backend/app/features/auth_accounts.py, backend/app/auth.py.

type Lang = 'en' | 'ar';
type Account = { role: string; must_change_password?: boolean; impersonated_by?: unknown };
type Row = { id: number; role: string; is_active: boolean; is_root?: boolean; email?: string };

/** The dashboard shows only "choose your own password" until the person has: the server refuses everything else meanwhile.
 *  Not while a Super Admin is signed in as that person (the password is theirs to choose, not his). */
export function mustChooseOwnPassword(me: Account | null | undefined): boolean {
  return Boolean(me && me.must_change_password && !me.impersonated_by && me.role !== 'driver');
}

/** "Send password reset link": an active dashboard account (a driver has no e-mail; a pending one gets its invitation again). */
export function canSendResetLink(viewer: { id: number; role: string }, row: Row): boolean {
  if (row.id === viewer.id || row.is_root || !row.is_active || row.role === 'driver') return false;
  if (row.email && row.email.endsWith('@login.nuqati.invalid')) return false;
  if (viewer.role === 'super_admin') return true;
  return viewer.role === 'company_admin' && (row.role === 'fleet_manager' || row.role === 'representative');
}

/** "Unlock sign-in": the same accounts, and a company admin may also unlock the drivers of the company. */
export function canUnlock(viewer: { id: number; role: string }, row: Row): boolean {
  if (row.id === viewer.id || row.is_root) return false;
  if (viewer.role === 'super_admin') return true;
  return viewer.role === 'company_admin' && ['fleet_manager', 'representative', 'driver'].includes(row.role);
}

export function resetSentText(email: string, lang: Lang): string {
  return lang === 'en' ? `Password reset link sent to ${email}. It works once, for 30 minutes.`
    : `تم إرسال رابط إعادة تعيين كلمة المرور إلى ${email}. يعمل مرة واحدة خلال 30 دقيقة.`;
}

export function unlockedText(cleared: number, lang: Lang): string {
  if (cleared > 0) return lang === 'en' ? 'Sign-in unlocked. They can try again now.' : 'تم فك حظر الدخول. يمكنه المحاولة الآن.';
  return lang === 'en' ? 'Nothing was blocking this sign-in.' : 'لم يكن هناك حظر على الدخول.';
}
