/** "2 h 05 min", "45 min", "under 1 min" (Arabic: "2 س 05 د"). */
export function visitDuration(seconds: number, lang: 'en' | 'ar'): string {
  const ar = lang === 'ar';
  const total = Math.max(0, Math.floor(seconds / 60));
  if (total < 1) return ar ? 'أقل من دقيقة' : 'under 1 min';
  const days = Math.floor(total / 1440), hours = Math.floor((total % 1440) / 60), minutes = total % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  if (days) return ar ? `${days} ي ${hours} س` : `${days} d ${hours} h`;
  if (hours) return ar ? `${hours} س ${pad(minutes)} د` : `${hours} h ${pad(minutes)} min`;
  return ar ? `${minutes} د` : `${minutes} min`;
}
