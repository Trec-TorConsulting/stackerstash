import React from 'react';
import { fireEvent, render, waitFor } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import NetInfo from '@react-native-community/netinfo';
import {
  CachedMediaImage,
  isSignedMediaUrl,
  resetSignedUrlRecoveryThrottle,
} from '../components/CachedMediaImage';

async function renderWithQuery(ui: React.ReactElement, client?: QueryClient) {
  const qc =
    client ??
    new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
  const utils = await render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
  return {
    qc,
    ...utils,
  };
}

describe('CachedMediaImage', () => {
  beforeEach(() => {
    resetSignedUrlRecoveryThrottle();
    jest.clearAllMocks();
  });

  it('detects signed media URLs', () => {
    expect(isSignedMediaUrl('https://stackerstash.com/media/s/123/sig/photo.webp')).toBe(true);
    expect(isSignedMediaUrl('https://example.com/photo.jpg')).toBe(false);
    expect(isSignedMediaUrl(null)).toBe(false);
  });

  it('renders fallback placeholder when uri is missing', async () => {
    const { getByTestId } = await renderWithQuery(
      <CachedMediaImage uri={undefined} testID="thumb" />
    );
    expect(getByTestId('thumb-fallback')).toBeTruthy();
  });

  it('renders expo-image with memory-disk cache and progressive placeholder', async () => {
    const { getByTestId } = await renderWithQuery(
      <CachedMediaImage
        uri="https://stackerstash.com/media/s/123/sig/full.jpg"
        placeholderUri="https://stackerstash.com/media/s/123/sig/thumb.webp"
        recyclingKey="item-1"
        contentFit="contain"
        testID="hero"
      />
    );
    const img = getByTestId('hero');
    expect(img.props.source).toEqual({
      uri: 'https://stackerstash.com/media/s/123/sig/full.jpg',
      cacheKey: 'https://stackerstash.com/media/full.jpg',
    });
    expect(img.props.placeholder).toEqual({
      uri: 'https://stackerstash.com/media/s/123/sig/thumb.webp',
    });
    expect(img.props.cachePolicy).toBe('memory-disk');
    expect(img.props.recyclingKey).toBe('item-1');
    expect(img.props.contentFit).toBe('contain');
  });

  it('swaps to fallback placeholder on error and recovers when uri updates', async () => {
    const onError = jest.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { getByTestId, rerender } = await renderWithQuery(
      <CachedMediaImage
        uri="https://example.com/broken.jpg"
        testID="card-img"
        onError={onError}
      />,
      qc
    );

    await fireEvent(getByTestId('card-img'), 'error');
    expect(onError).toHaveBeenCalledTimes(1);
    expect(getByTestId('card-img-fallback')).toBeTruthy();

    await rerender(
      <QueryClientProvider client={qc}>
        <CachedMediaImage
          uri="https://example.com/fresh.jpg"
          testID="card-img"
          onError={onError}
        />
      </QueryClientProvider>
    );
    expect(getByTestId('card-img').props.source).toEqual({ uri: 'https://example.com/fresh.jpg' });
  });

  it('throttles signed-URL query invalidation when online and skips when offline', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidateSpy = jest.spyOn(qc, 'invalidateQueries').mockResolvedValue();

    (NetInfo.fetch as jest.Mock).mockResolvedValueOnce({ isConnected: true });
    const { getByTestId, rerender } = await renderWithQuery(
      <CachedMediaImage
        uri="https://stackerstash.com/media/s/999/expired/thumb.webp"
        invalidateQueryKeys={[['items']]}
        testID="signed-img"
      />,
      qc
    );

    await fireEvent(getByTestId('signed-img'), 'error');
    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ['items'] });
    });

    // Second error within cooldown should be throttled
    await rerender(
      <QueryClientProvider client={qc}>
        <CachedMediaImage
          uri="https://stackerstash.com/media/s/999/expired-2/thumb.webp"
          invalidateQueryKeys={[['items']]}
          testID="signed-img"
        />
      </QueryClientProvider>
    );
    await fireEvent(getByTestId('signed-img'), 'error');
    expect(invalidateSpy).toHaveBeenCalledTimes(1);

    // Offline should not invalidate even after throttle reset
    resetSignedUrlRecoveryThrottle();
    (NetInfo.fetch as jest.Mock).mockResolvedValueOnce({ isConnected: false });
    await rerender(
      <QueryClientProvider client={qc}>
        <CachedMediaImage
          uri="https://stackerstash.com/media/s/999/expired-3/thumb.webp"
          invalidateQueryKeys={[['items']]}
          testID="signed-img"
        />
      </QueryClientProvider>
    );
    await fireEvent(getByTestId('signed-img'), 'error');
    await waitFor(() => {
      expect(NetInfo.fetch).toHaveBeenCalledTimes(2);
    });
    expect(invalidateSpy).toHaveBeenCalledTimes(1);
  });
});
