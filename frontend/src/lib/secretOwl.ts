/** Whether the owl's secret mode is on, kept in this browser only. */
const STORAGE_KEY = 'janus.secretOwl';

export const isSecretOwlOn = (): boolean => {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'on';
  } catch {
    return false;
  }
};

export const rememberSecretOwl = (isOn: boolean): void => {
  try {
    if (isOn) localStorage.setItem(STORAGE_KEY, 'on');
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Without storage the mode lasts until the owl is drawn anew.
  }
};
