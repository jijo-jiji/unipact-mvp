import { Capacitor } from '@capacitor/core';

// True inside the Play Store / App Store app (Capacitor), false on the website
export const isNativeApp = Capacitor.isNativePlatform();
export const nativePlatform = Capacitor.getPlatform(); // 'android' | 'ios' | 'web'
