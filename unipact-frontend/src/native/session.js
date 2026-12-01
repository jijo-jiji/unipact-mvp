// Sign-in tokens for the phone app. The website keeps its session in HttpOnly cookies; phone apps don't keep
// those reliably, so the app stores the tokens the API hands it (X-UniPact-Access / X-UniPact-Refresh headers)
// in the device's app storage and sends them as "Authorization: Bearer ...".
import { Preferences } from '@capacitor/preferences';

const KEY = 'unipact.session';
let tokens = null;
let loaded = null;

export const loadSession = () => {
  loaded = loaded || Preferences.get({ key: KEY })
    .then(({ value }) => { tokens = value ? JSON.parse(value) : null; })
    .catch(() => { tokens = null; });
  return loaded;
};

export const getTokens = () => tokens;

export const saveTokens = async (access, refresh) => {
  tokens = { access, refresh: refresh || tokens?.refresh };
  await Preferences.set({ key: KEY, value: JSON.stringify(tokens) });
};

export const clearTokens = async () => {
  tokens = null;
  await Preferences.remove({ key: KEY });
};
