import { Platform } from 'react-native';
import * as Notifications from 'expo-notifications';
import { api } from './api';

let activePushToken: string | null = null;

export async function registerNativePushToken(): Promise<string | null> {
  try {
    const existing = await Notifications.getPermissionsAsync();
    let finalStatus = existing.status;
    if (finalStatus !== 'granted') {
      const requested = await Notifications.requestPermissionsAsync();
      finalStatus = requested.status;
    }
    if (finalStatus !== 'granted') {
      return null;
    }
    const tokenResp = await Notifications.getExpoPushTokenAsync();
    const token = tokenResp?.data;
    if (!token) return null;
    await api.registerDevicePushToken({
      token,
      platform: Platform.OS === 'android' ? 'android' : 'ios',
    });
    activePushToken = token;
    return token;
  } catch {
    return null;
  }
}

export async function unregisterNativePushToken(): Promise<void> {
  if (!activePushToken) return;
  const tok = activePushToken;
  activePushToken = null;
  try {
    await api.unregisterDevicePushToken(tok);
  } catch {
    /* ignore network failures during logout */
  }
}
