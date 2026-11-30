// Phone app glue (renders nothing): push notification sign-up and taps, links that open the app, and
// Android's back button. Does nothing on the website.
import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { App as CapApp } from '@capacitor/app';
import { useAuth } from '../context/AuthContext';
import { isNativeApp } from './platform';
import { registerForPush } from './push';

const NativeBridge = () => {
  const navigate = useNavigate();
  const { user } = useAuth();

  useEffect(() => {
    if (!isNativeApp) return undefined;
    const handles = [
      // https://app.unipact.my/... links (email buttons) open the matching page in the app
      CapApp.addListener('appUrlOpen', ({ url }) => {
        try {
          const { pathname, search } = new URL(url);
          navigate(`${pathname}${search}`);
        } catch { /* not a link we handle */ }
      }),
      CapApp.addListener('backButton', ({ canGoBack }) => {
        if (canGoBack) window.history.back();
        else CapApp.exitApp();
      }),
    ];
    return () => handles.forEach((h) => h.then((x) => x.remove()));
  }, [navigate]);

  useEffect(() => {
    if (isNativeApp && user) registerForPush((path) => navigate(path));
  }, [user, navigate]);

  return null;
};

export default NativeBridge;
