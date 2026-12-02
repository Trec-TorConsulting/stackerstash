import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  enqueueScan,
  getOfflineQueue,
  processOfflineQueue,
  clearOfflineQueue,
  removeQueuedScan,
} from '../services/offlineQueue';
import { api, ApiError } from '../services/api';

jest.mock('../services/api', () => {
  const actual = jest.requireActual('../services/api');
  return {
    ...actual,
    api: {
      createItem: jest.fn(),
      uploadPhoto: jest.fn(),
      appraiseItem: jest.fn(),
    },
  };
});

const entry = (overrides: Record<string, unknown> = {}) => ({
  userId: 'u1',
  workspaceId: 'w1',
  item: { name: 'Offline Coin', title: 'Offline Coin', category: 'COIN' },
  photos: [
    { uri: 'file:///a.jpg', label: 'OBVERSE' as const, isPrimary: true },
    { uri: 'file:///b.jpg', label: 'REVERSE' as const, isPrimary: false },
  ],
  shapeHint: 'coin',
  ...overrides,
});

describe('offline scan queue', () => {
  beforeEach(async () => {
    await AsyncStorage.clear();
    await clearOfflineQueue();
    jest.clearAllMocks();
    (api.appraiseItem as jest.Mock).mockResolvedValue({});
  });

  it('persists queued scans in storage', async () => {
    await enqueueScan(entry());
    const q = await getOfflineQueue();
    expect(q).toHaveLength(1);
    expect(q[0].photos).toHaveLength(2);
    expect(q[0].attempts).toBe(0);
  });

  it('replays queued scans in order and clears them on success', async () => {
    await enqueueScan(entry());
    (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_1' });
    (api.uploadPhoto as jest.Mock).mockResolvedValue({});
    const res = await processOfflineQueue({ userId: 'u1', workspaceId: 'w1' });
    expect(res).toMatchObject({ synced: 1, failed: 0, remaining: 0 });
    expect(api.createItem).toHaveBeenCalledTimes(1);
    expect(api.uploadPhoto).toHaveBeenCalledTimes(2);
    expect(api.appraiseItem).toHaveBeenCalledWith('item_1');
    expect(await getOfflineQueue()).toHaveLength(0);
  });

  it('only replays entries for the current user and workspace', async () => {
    await enqueueScan(entry({ userId: 'someone-else' }));
    await enqueueScan(entry({ workspaceId: 'other-ws' }));
    const res = await processOfflineQueue({ userId: 'u1', workspaceId: 'w1' });
    expect(res.synced).toBe(0);
    expect(api.createItem).not.toHaveBeenCalled();
    expect(await getOfflineQueue()).toHaveLength(2);
  });

  it('stops and keeps the entry when the network is still down', async () => {
    await enqueueScan(entry());
    (api.createItem as jest.Mock).mockRejectedValue(new TypeError('Network request failed'));
    const res = await processOfflineQueue({ userId: 'u1', workspaceId: 'w1' });
    expect(res.stoppedOffline).toBe(true);
    expect(await getOfflineQueue()).toHaveLength(1);
  });

  it('resumes from a checkpoint without re-creating the item', async () => {
    await enqueueScan(entry());
    (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_9' });
    (api.uploadPhoto as jest.Mock)
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(new TypeError('Network request failed'));
    await processOfflineQueue({ userId: 'u1', workspaceId: 'w1' });
    const [saved] = await getOfflineQueue();
    expect(saved.createdItemId).toBe('item_9');
    expect(saved.photos[0].uploaded).toBe(true);
    expect(saved.photos[1].uploaded).toBe(false);

    (api.uploadPhoto as jest.Mock).mockReset().mockResolvedValue({});
    const res = await processOfflineQueue({ userId: 'u1', workspaceId: 'w1' });
    expect(res.synced).toBe(1);
    expect(api.createItem).toHaveBeenCalledTimes(1);
    expect(api.uploadPhoto).toHaveBeenCalledTimes(1);
  });

  it('records server (ApiError) failures against the attempt counter', async () => {
    await enqueueScan(entry());
    (api.createItem as jest.Mock).mockRejectedValue(new ApiError('bad payload', 422));
    const res = await processOfflineQueue({ userId: 'u1', workspaceId: 'w1' });
    expect(res.failed).toBe(1);
    const [q] = await getOfflineQueue();
    expect(q.attempts).toBe(1);
    expect(q.lastError).toBe('bad payload');
  });

  it('removes a single queued scan', async () => {
    const queued = await enqueueScan(entry());
    await removeQueuedScan(queued.id);
    expect(await getOfflineQueue()).toHaveLength(0);
  });
});
