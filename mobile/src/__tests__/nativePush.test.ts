import * as Notifications from 'expo-notifications';
import { registerNativePushToken } from '../services/notifications';
import { api } from '../services/api';

jest.mock('expo-notifications', () => ({
  getPermissionsAsync: jest.fn(),
  requestPermissionsAsync: jest.fn(),
  getExpoPushTokenAsync: jest.fn(),
}));

describe('Native Expo push notifications', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('does not throw when the user denies notification permission', async () => {
    (Notifications.getPermissionsAsync as jest.Mock).mockResolvedValue({ status: 'undetermined' });
    (Notifications.requestPermissionsAsync as jest.Mock).mockResolvedValue({ status: 'denied' });
    const regSpy = jest.spyOn(api, 'registerDevicePushToken').mockResolvedValue({
      id: '1',
      detail: 'ok',
    });

    const token = await registerNativePushToken();
    expect(token).toBeNull();
    expect(regSpy).not.toHaveBeenCalled();
  });

  it('registers the Expo push token when permission is granted', async () => {
    (Notifications.getPermissionsAsync as jest.Mock).mockResolvedValue({ status: 'granted' });
    (Notifications.getExpoPushTokenAsync as jest.Mock).mockResolvedValue({
      data: 'ExponentPushToken[test-xyz]',
    });
    const regSpy = jest.spyOn(api, 'registerDevicePushToken').mockResolvedValue({
      id: '1',
      detail: 'ok',
    });

    const token = await registerNativePushToken();
    expect(token).toBe('ExponentPushToken[test-xyz]');
    expect(regSpy).toHaveBeenCalledWith({
      token: 'ExponentPushToken[test-xyz]',
      platform: expect.any(String),
    });
  });
});
