// Where the driver app is downloaded. Shown on the dashboard's sign-in page (AppDownload.tsx) and on the support pages.
//
// APP_STORE_URL: Nuqati Driver on the App Store (released 23 December 2026, Apple ID 6841473821). No country in the address, so the
// App Store opens the visitor's own country.
// PLAY_STORE_URL: empty until Google gives the app production access and it is public on Google Play (the closed test must finish
// first). While it is empty the page says "Coming soon" instead of a link that opens "not found". To switch it on, put the address
// here: https://play.google.com/store/apps/details?id=<the application id in Play Console>.
export const APP_STORE_URL = 'https://apps.apple.com/app/nuqati-driver/id6841473821';
export const PLAY_STORE_URL: string = '';

export type StoreLink = { store: 'apple' | 'google'; label: string; href: string | null; note: string };

/** The two lines of the "Driver app" block, in the dashboard's language. A store with no address yet has href null and a note. */
export function storeLinks(lang: string, appStore: string = APP_STORE_URL, playStore: string = PLAY_STORE_URL): StoreLink[] {
  const en = lang === 'en';
  const usable = (url: string) => /^https:\/\/(apps\.apple\.com|play\.google\.com)\//.test(url) ? url : null;
  const apple = usable(appStore), google = usable(playStore);
  return [
    { store: 'apple', label: en ? 'iPhone: App Store' : 'آيفون: App Store', href: apple, note: apple ? '' : (en ? 'Coming soon' : 'قريباً') },
    { store: 'google', label: en ? 'Android: Google Play' : 'أندرويد: Google Play', href: google, note: google ? '' : (en ? 'Coming soon' : 'قريباً') },
  ];
}

/** The App Store page as a QR code address (the camera of an iPhone opens it directly). The sign-in page no longer shows the code. */
export function qrTarget(appStore: string = APP_STORE_URL): string | null {
  return /^https:\/\/apps\.apple\.com\//.test(appStore) ? appStore : null;
}
