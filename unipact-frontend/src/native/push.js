// Push notifications in the phone app. Only on when the app was built with VITE_PUSH_ENABLED=true, i.e. after
// the Firebase project is set up (android/app/google-services.json, and the Apple push key in Firebase):
// on Android, registering without Firebase configured crashes the app.
import { PushNotifications } from '@capacitor/push-notifications';
import api from '../api/client';
import { isNativeApp, nativePlatform } from './platform';

export const pushEnabled = isNativeApp && import.meta.env.VITE_PUSH_ENABLED === 'true';
let currentToken = null;
let listening = false;

// Ask once after sign-in; the OS remembers the answer
export const registerForPush = async (onOpen) => {
  if (!pushEnabled) return;
  if (!listening) {
    listening = true;
    await PushNotifications.addListener('registration', async ({ value }) => {
      currentToken = value;
      try { await api.post('/users/devices/', { token: value, platform: nativePlatform }); } catch { /* retried next launch */ }
    });
    await PushNotifications.addListener('pushNotificationActionPerformed', ({ notification }) => {
      const path = notification?.data?.path;
      if (path && path.startsWith('/')) onOpen(path);
    });
  }
  let permission = await PushNotifications.checkPermissions();
  if (permission.receive === 'prompt') permission = await PushNotifications.requestPermissions();
  if (permission.receive === 'granted') await PushNotifications.register();
};

// Before signing out: this phone should stop getting the account's notifications
export const unregisterPush = async () => {
  if (!pushEnabled || !currentToken) return;
  try { await api.delete('/users/devices/', { data: { token: currentToken } }); } catch { /* best effort */ }
};
