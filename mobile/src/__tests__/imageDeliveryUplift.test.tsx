import React from 'react';
import { render } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CachedMediaImage } from '../components/CachedMediaImage';
import {
  pickVariant,
  stableMediaCacheKey,
  type PhotoVariants,
} from '../lib/responsiveImage';
import { normalizeImage, NORMALIZE_TARGET_BYTES } from '../scan/normalizeImage';
import { manipulateAsync } from 'expo-image-manipulator';
import { enqueueScan, clearOfflineQueue, retryQueuedScan } from '../services/offlineQueue';
import { api } from '../services/api';

const variants: PhotoVariants = {
  '320': { url: '/media/s/1/aaaa/item-w320.webp', width: 320, height: 320, bytes: 12000 },
  '720': { url: '/media/s/1/aaaa/item-w720.webp', width: 720, height: 720, bytes: 42000 },
  '1080': { url: '/media/s/1/aaaa/item-w1080.webp', width: 1080, height: 1080, bytes: 95000 },
};

describe('mobile responsive image delivery', () => {
  it('derives identical cacheKey across re-signed URLs', () => {
    const k1 = stableMediaCacheKey('https://stackerstash.com/media/s/100/abc123/workspaces/w/p-w320.webp');
    const k2 = stableMediaCacheKey('https://stackerstash.com/media/s/200/def456/workspaces/w/p-w320.webp');
    expect(k1).toBe('https://stackerstash.com/media/workspaces/w/p-w320.webp');
    expect(k1).toBe(k2);
  });

  it('picks smallest variant covering displayWidth * dpr and caps at 720 in data saver', () => {
    expect(pickVariant(variants, 120, 2, false)?.width).toBe(320);
    expect(pickVariant(variants, 320, 2, false)?.width).toBe(720);
    expect(pickVariant(variants, 500, 3, false)?.width).toBe(1080);
    expect(pickVariant(variants, 500, 3, true)?.width).toBe(720);
  });

  it('renders CachedMediaImage with picked variant, blurPlaceholder and stable cacheKey', async () => {
    const qc = new QueryClient();
    const { getByTestId } = await render(
      <QueryClientProvider client={qc}>
        <CachedMediaImage
          uri="https://stackerstash.com/media/s/1/aaaa/orig.webp"
          variants={variants}
          displayWidth={120}
          blurPlaceholder="data:image/webp;base64,AAAA"
          dataSaver={false}
          testID="variant-img"
        />
      </QueryClientProvider>
    );
    const img = getByTestId('variant-img');
    expect(img.props.source.uri).toContain('item-w320.webp');
    expect(img.props.source.cacheKey).toContain('/media/item-w320.webp');
    expect(img.props.placeholder).toEqual({ uri: 'data:image/webp;base64,AAAA' });
  });

  it('re-encodes oversized normalized images to stay within 2MB target', async () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system/legacy');
    const prev = FileSystem.getInfoAsync;
    FileSystem.getInfoAsync = jest
      .fn()
      .mockResolvedValueOnce({ exists: true, size: NORMALIZE_TARGET_BYTES + 500_000 })
      .mockResolvedValueOnce({ exists: true, size: 1_200_000 });

    const outUri = await normalizeImage('file:///tmp/big.jpg');
    expect(outUri).toBeTruthy();
    expect(manipulateAsync).toHaveBeenCalledTimes(2);
    FileSystem.getInfoAsync = prev;
  });

  it('preserves per-photo idempotencyKey in offlineQueue across retry', async () => {
    await clearOfflineQueue();
    const createdSpy = jest.spyOn(api, 'createItem').mockResolvedValue({ id: 'item-99' } as any);
    const uploadSpy = jest
      .spyOn(api, 'uploadPhoto')
      .mockRejectedValueOnce(new Error('network drop'))
      .mockResolvedValueOnce({ id: 'p-1' } as any);
    const appraiseSpy = jest.spyOn(api, 'appraiseItem').mockResolvedValue({} as any);

    const queued = await enqueueScan({
      userId: 'u1',
      workspaceId: 'w1',
      item: { title: 'Test Coin' },
      photos: [{ uri: 'file:///tmp/p.jpg', label: 'OBVERSE', isPrimary: true }],
      shapeHint: 'coin',
    });
    expect(queued.photos[0].idempotencyKey).toBeTruthy();

    // First attempt fails (offline/network error), second via retryQueuedScan succeeds with same key
    await retryQueuedScan(queued.id, { userId: 'u1', workspaceId: 'w1' });
    await retryQueuedScan(queued.id, { userId: 'u1', workspaceId: 'w1' });

    expect(uploadSpy).toHaveBeenCalledTimes(2);
    const firstKey = uploadSpy.mock.calls[0][6]?.idempotencyKey;
    const secondKey = uploadSpy.mock.calls[1][6]?.idempotencyKey;
    expect(firstKey).toBe(queued.photos[0].idempotencyKey);
    expect(secondKey).toBe(firstKey);

    createdSpy.mockRestore();
    uploadSpy.mockRestore();
    appraiseSpy.mockRestore();
  });
});
