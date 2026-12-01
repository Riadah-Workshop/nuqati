// Pure helpers for the account type: a company (a business with sites / departments) or an individual (a person with their own
// vehicles and drivers). Used by the "add account" form, the accounts list, the account editor and the driver form in src/App.tsx
// and src/CompanyEditPage.tsx. No imports on purpose: web/tests/account_type.test.ts runs this file with plain Node, so the words a
// super administrator reads and the one rule that differs (an individual's driver needs no site) are tested in CI.

export type Lang = 'en' | 'ar';
export type AccountType = 'company' | 'individual';

export const ACCOUNT_TYPES: readonly AccountType[] = ['company', 'individual'];

// What the server sends. A server that predates the column sends nothing: that account is a company.
export function accountTypeOf(account: { account_type?: string | null } | null | undefined): AccountType {
  return account?.account_type === 'individual' ? 'individual' : 'company';
}

export function isIndividual(account: { account_type?: string | null } | null | undefined): boolean {
  return accountTypeOf(account) === 'individual';
}

const TYPE_LABEL: Record<AccountType, Record<Lang, string>> = {
  company: { en: 'Company', ar: 'شركة' },
  individual: { en: 'Individual', ar: 'فرد' },
};

export function accountTypeLabel(type: AccountType, lang: Lang): string {
  return TYPE_LABEL[type][lang];
}

// One sentence under the choice, so nobody has to guess what the difference is.
const TYPE_HINT: Record<AccountType, Record<Lang, string>> = {
  company: {
    en: 'A business: its drivers belong to a site or department, and several managers can work in it.',
    ar: 'نشاط تجاري: يتبع سائقوه موقعاً أو قسماً، ويعمل فيه أكثر من مدير.',
  },
  individual: {
    en: 'A person with their own vehicles and drivers: no site or department to fill in.',
    ar: 'شخص لديه مركباته وسائقوه: لا حاجة لإدخال موقع أو قسم.',
  },
};

export function accountTypeHint(type: AccountType, lang: Lang): string {
  return TYPE_HINT[type][lang];
}

// "Company name" for a business, "Full name" for a person.
export function accountNameLabel(type: AccountType, lang: Lang): string {
  if (type === 'individual') return lang === 'ar' ? 'الاسم الكامل' : 'Full name';
  return lang === 'ar' ? 'اسم الشركة' : 'Company name';
}

export function addAccountLabel(type: AccountType, lang: Lang): string {
  if (type === 'individual') return lang === 'ar' ? 'إضافة فرد' : 'Add individual';
  return lang === 'ar' ? 'إضافة شركة' : 'Add company';
}

export function accountAddedMessage(type: AccountType, lang: Lang): string {
  if (type === 'individual') return lang === 'ar' ? 'تمت إضافة الفرد.' : 'Individual added.';
  return lang === 'ar' ? 'تمت إضافة الشركة.' : 'Company added.';
}

// The server asks for a site / department of every driver of a company (2 or more characters) and of no driver of an individual.
export function siteRequired(account: { account_type?: string | null } | null | undefined): boolean {
  return !isIndividual(account);
}

// What the driver form sends as the site: nothing for an individual, the typed text (trimmed) for a company.
export function siteToSend(account: { account_type?: string | null } | null | undefined, typed: string): string {
  return isIndividual(account) ? '' : typed.trim();
}

// True when the driver form may be submitted as far as the site goes.
export function siteIsValid(account: { account_type?: string | null } | null | undefined, typed: string): boolean {
  return !siteRequired(account) || typed.trim().length >= 2;
}

// The body of POST /api/v1/companies and, for an edit, of PATCH /api/v1/companies/{id}.
export function createBody(name: string, type: AccountType): { name: string; account_type: AccountType } {
  return { name: name.trim(), account_type: ACCOUNT_TYPES.includes(type) ? type : 'company' };
}

// Counting for the accounts list header ("3 companies · 2 individuals").
export function countByType(accounts: ReadonlyArray<{ account_type?: string | null }>): Record<AccountType, number> {
  const out: Record<AccountType, number> = { company: 0, individual: 0 };
  for (const account of accounts) out[accountTypeOf(account)] += 1;
  return out;
}

export function countsText(counts: Record<AccountType, number>, lang: Lang): string {
  if (lang === 'ar') return `${counts.company} شركة · ${counts.individual} فرد`;
  const company = counts.company === 1 ? 'company' : 'companies';
  const individual = counts.individual === 1 ? 'individual' : 'individuals';
  return `${counts.company} ${company} · ${counts.individual} ${individual}`;
}
