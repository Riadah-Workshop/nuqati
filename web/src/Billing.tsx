import BillingAdmin from './BillingAdmin';
import CompanyPanel from './BillingCompany';
import type { Lang } from './billingUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;

/** The Subscription page. A super administrator manages every company and the settings; a manager sees and manages their own company. */
export default function Billing({ request, lang, role, onChanged }: { request: Request; lang: Lang; role: string; onChanged?: () => void }) {
  if (role === 'super_admin') return <BillingAdmin request={request} lang={lang} onChanged={onChanged} />;
  return <CompanyPanel request={request} lang={lang} role={role} companyId={null} onChanged={onChanged} />;
}
