import { api, apiFetch, ApiError, resolveMediaUrl, createFormDataFilePart } from '../services/api';
import * as storage from '../services/storage';

jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

describe('Mobile API Client', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    jest.clearAllMocks();
  });

  afterAll(() => {
    globalThis.fetch = originalFetch;
  });

  it('injects Authorization Bearer and X-Workspace-Id headers', async () => {
    jest.spyOn(storage, 'getAuthToken').mockReturnValue('mock_jwt_token');
    jest.spyOn(storage, 'getActiveWorkspaceId').mockReturnValue('mock_ws_456');
    jest.spyOn(storage, 'getBaseApiUrl').mockReturnValue('https://api.test.com');

    const mockResponse = {
      ok: true,
      status: 200,
      json: jest.fn().mockResolvedValue({ id: 'item_1', name: '1921 Morgan Silver Dollar' }),
    };

    globalThis.fetch = jest.fn().mockResolvedValue(mockResponse);

    const result = await api.getItem('item_1');

    expect(globalThis.fetch).toHaveBeenCalledWith(
      'https://api.test.com/api/v1/catalog/items/item_1',
      expect.objectContaining({
        headers: expect.any(Headers),
      })
    );

    const headersUsed = (globalThis.fetch as jest.Mock).mock.calls[0][1].headers as Headers;
    expect(headersUsed.get('Authorization')).toBe('Bearer mock_jwt_token');
    expect(headersUsed.get('X-Workspace-Id')).toBe('mock_ws_456');
    expect(result).toEqual({ id: 'item_1', name: '1921 Morgan Silver Dollar' });
  });

  it('handles 401 Unauthorized by clearing auth token and throwing ApiError', async () => {
    jest.spyOn(storage, 'getAuthToken').mockReturnValue('expired_token');
    const setAuthTokenSpy = jest.spyOn(storage, 'setAuthToken').mockResolvedValue();

    globalThis.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: jest.fn().mockResolvedValue({ detail: 'Token expired' }),
    });

    await expect(apiFetch('/auth/me')).rejects.toThrow(ApiError);
    expect(setAuthTokenSpy).toHaveBeenCalledWith(null);
  });

  it('correctly passes query parameters for filtered item searches', async () => {
    jest.spyOn(storage, 'getBaseApiUrl').mockReturnValue('https://api.test.com');

    globalThis.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: jest.fn().mockResolvedValue([]),
    });

    await api.getItems({ category: 'COIN', search: 'Silver' });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      'https://api.test.com/api/v1/catalog/items?category=COIN&search=Silver',
      expect.anything()
    );
  });

  it('handles 204 No Content for DELETE endpoints', async () => {
    jest.spyOn(storage, 'getBaseApiUrl').mockReturnValue('https://api.test.com');

    globalThis.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 204,
    });

    const result = await api.deleteItem('del_123');
    expect(result).toBeUndefined();
  });

  describe('resolveMediaUrl', () => {
    it('returns undefined for empty, null, or non-string inputs', () => {
      expect(resolveMediaUrl(null)).toBeUndefined();
      expect(resolveMediaUrl(undefined)).toBeUndefined();
      expect(resolveMediaUrl('')).toBeUndefined();
      expect(resolveMediaUrl('   ')).toBeUndefined();
    });

    it('returns absolute http/https/file/data URLs untouched', () => {
      expect(resolveMediaUrl('https://example.com/photo.jpg')).toBe('https://example.com/photo.jpg');
      expect(resolveMediaUrl('http://example.com/photo.jpg')).toBe('http://example.com/photo.jpg');
      expect(resolveMediaUrl('file:///var/mobile/photo.jpg')).toBe('file:///var/mobile/photo.jpg');
      expect(resolveMediaUrl('data:image/jpeg;base64,abc')).toBe('data:image/jpeg;base64,abc');
    });

    it('prefixes relative media paths with https://stackerstash.com', () => {
      expect(resolveMediaUrl('/media/s/123/abc/photo.jpg')).toBe(
        'https://stackerstash.com/media/s/123/abc/photo.jpg'
      );
      expect(resolveMediaUrl('media/s/123/abc/photo.jpg')).toBe(
        'https://stackerstash.com/media/s/123/abc/photo.jpg'
      );
    });
  });

  describe('createFormDataFilePart', () => {
    it('creates file part with bytes method for Expo compatibility', async () => {
      const mockBlob = new Blob(['mock binary image data'], { type: 'image/jpeg' });
      globalThis.fetch = jest.fn().mockResolvedValue({
        blob: jest.fn().mockResolvedValue(mockBlob),
        arrayBuffer: jest.fn().mockResolvedValue(new ArrayBuffer(8)),
      });

      const part = await createFormDataFilePart('file:///test/path.jpg', 'path.jpg', 'image/jpeg');
      expect(part).toBeDefined();
      expect(typeof (part as any).bytes).toBe('function');
      const bytes = await (part as any).bytes();
      expect(bytes).toBeInstanceOf(Uint8Array);
    });
  });
});
