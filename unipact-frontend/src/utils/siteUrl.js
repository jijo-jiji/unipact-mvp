import { isNativeApp } from '../native/platform';

// The public address of a page, for QR codes and shared links. Inside the phone app the page's own origin
// (capacitor://… on iPhone) means nothing to other phones, so links point at the website instead.
export const siteUrl = (path = '') => {
  const origin = isNativeApp ? (import.meta.env.VITE_SITE_URL || 'https://app.unipact.my').replace(/\/$/, '') : window.location.origin;
  return `${origin}${path}`;
};
