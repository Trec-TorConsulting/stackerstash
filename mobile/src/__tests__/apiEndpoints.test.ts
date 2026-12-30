import { api, apiFetch, ApiError, openSafeExternalUrl, resolveMediaUrl, setOnUnauthorizedHandler, createFormDataFilePart } from '../services/api';
import * as storage from '../services/storage';
import { Linking, Platform } from 'react-native';

jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

type Case = [name: string, call: () => Promise<unknown>, method: string, path: string, body?: unknown];

const originalFetch = globalThis.fetch;
const OriginalFormData = globalThis.FormData;

/** React Native-style FormData that records raw parts (Node's FormData rejects RN file descriptors). */
class RecordingFormData {
  _parts: [string, unknown][] = [];
  append(key: string, value: unknown) {
    this._parts.push([key, value]);
  }
}
let fetchMock: jest.Mock;

function lastCall() {
  const [url, init] = fetchMock.mock.calls[fetchMock.mock.calls.length - 1];
  return { url: url as string, init: init as RequestInit };
}

beforeEach(() => {
  jest.restoreAllMocks();
  jest.spyOn(storage, 'getAuthToken').mockReturnValue('tok');
  jest.spyOn(storage, 'getActiveWorkspaceId').mockReturnValue('ws1');
  jest.spyOn(storage, 'getBaseApiUrl').mockReturnValue('https://api.test');
  fetchMock = jest.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
  globalThis.fetch = fetchMock as unknown as typeof fetch;
  globalThis.FormData = RecordingFormData as unknown as typeof FormData;
});

afterAll(() => {
  globalThis.fetch = originalFetch;
  globalThis.FormData = OriginalFormData;
});

const cases: Case[] = [
  ['register', () => api.register({ email: 'a@b.c', password: 'p' }), 'POST', '/auth/register', { email: 'a@b.c', password: 'p' }],
  ['login', () => api.login({ email: 'a@b.c', password: 'p' }), 'POST', '/auth/login', { email: 'a@b.c', password: 'p' }],
  ['mfaVerify', () => api.mfaVerify({ mfa_token: 'mfa-tok', code: '123456' }), 'POST', '/auth/mfa/verify', { mfa_token: 'mfa-tok', code: '123456' }],
  ['me', () => api.me(), 'GET', '/auth/me'],
  ['getWorkspaces', () => api.getWorkspaces(), 'GET', '/auth/workspaces'],
  ['createWorkspace', () => api.createWorkspace({ name: 'V' }), 'POST', '/auth/workspaces', { name: 'V' }],
  ['createItem trims the name fallback', () => api.createItem({ name: '  Coin ' } as never), 'POST', '/catalog/items', { name: '  Coin ', title: 'Coin' }],
  ['createItem without a title', () => api.createItem({}), 'POST', '/catalog/items', { title: '' }],
  ['updateItem', () => api.updateItem('i1', { title: 'T' } as never), 'PATCH', '/catalog/items/i1', { title: 'T' }],
  ['deleteItem', () => api.deleteItem('i1'), 'DELETE', '/catalog/items/i1'],
  ['deletePhoto', () => api.deletePhoto('i1', 'p1'), 'DELETE', '/catalog/items/i1/photos/p1'],
  ['duplicateItem', () => api.duplicateItem('i1'), 'POST', '/catalog/items/i1/duplicate'],
  ['rotatePhoto default degrees', () => api.rotatePhoto('i1', 'p1'), 'POST', '/catalog/items/i1/photos/p1/rotate', { degrees: 90 }],
  ['rotatePhoto custom degrees', () => api.rotatePhoto('i1', 'p1', 180), 'POST', '/catalog/items/i1/photos/p1/rotate', { degrees: 180 }],
  ['setPrimaryPhoto', () => api.setPrimaryPhoto('i1', 'p1'), 'PATCH', '/catalog/items/i1/photos/p1/primary'],
  ['bulkUpdateItems', () => api.bulkUpdateItems({ item_ids: ['a'], clear_container: true }), 'POST', '/catalog/items/bulk-update', { item_ids: ['a'], clear_container: true }],
  ['getContainers', () => api.getContainers(), 'GET', '/catalog/containers'],
  ['createContainer', () => api.createContainer({ name: 'Safe' } as never), 'POST', '/catalog/containers', { name: 'Safe' }],
  ['updateContainer', () => api.updateContainer('c1', { name: 'Box' } as never), 'PATCH', '/catalog/containers/c1', { name: 'Box' }],
  ['deleteContainer', () => api.deleteContainer('c1'), 'DELETE', '/catalog/containers/c1'],
  ['getInsuranceReport', () => api.getInsuranceReport(), 'GET', '/catalog/items/export/insurance-report'],
  ['getItemValuations', () => api.getItemValuations('i1'), 'GET', '/valuation/items/i1/valuations'],
  ['getCertUrl', () => api.getCertUrl('i1'), 'GET', '/valuation/items/i1/cert-url'],
  ['appraiseItem', () => api.appraiseItem('i1'), 'POST', '/valuation/items/i1/appraise'],
  ['getAppraisalJob', () => api.getAppraisalJob('j1'), 'GET', '/valuation/jobs/j1'],
  ['getSummary', () => api.getSummary(), 'GET', '/analytics/summary'],
  ['refreshSpots', () => api.refreshSpots(), 'POST', '/valuation/spots/refresh'],
  ['updateWorkspace', () => api.updateWorkspace('w1', { name: 'N' } as never), 'PATCH', '/auth/workspaces/w1', { name: 'N' }],
  ['setDefaultWorkspace', () => api.setDefaultWorkspace('w1'), 'POST', '/auth/workspaces/w1/set-default'],
  ['deleteWorkspace', () => api.deleteWorkspace('w1'), 'DELETE', '/auth/workspaces/w1'],
  ['getWorkspaceMembers', () => api.getWorkspaceMembers('w1'), 'GET', '/auth/workspaces/w1/members'],
  ['getWorkspaceInvites', () => api.getWorkspaceInvites('w1'), 'GET', '/auth/workspaces/w1/invites'],
  ['createWorkspaceInvite default role', () => api.createWorkspaceInvite('w1', 'x@y.z'), 'POST', '/auth/workspaces/w1/invites', { email: 'x@y.z', role: 'EDITOR' }],
  ['createWorkspaceInvite viewer', () => api.createWorkspaceInvite('w1', 'x@y.z', 'VIEWER'), 'POST', '/auth/workspaces/w1/invites', { email: 'x@y.z', role: 'VIEWER' }],
  ['previewInvite encodes token', () => api.previewInvite('a/b'), 'GET', '/auth/invites/a%2Fb'],
  ['acceptInvite', () => api.acceptInvite('tk'), 'POST', '/auth/invites/tk/accept'],
  ['declineInvite', () => api.declineInvite('tk'), 'POST', '/auth/invites/tk/decline'],
  ['deleteWorkspaceInvite', () => api.deleteWorkspaceInvite('w1', 'v1'), 'DELETE', '/auth/workspaces/w1/invites/v1'],
  ['updateWorkspaceMemberRole', () => api.updateWorkspaceMemberRole('w1', 'm1', 'VIEWER'), 'PATCH', '/auth/workspaces/w1/members/m1', { role: 'VIEWER' }],
  ['removeWorkspaceMember', () => api.removeWorkspaceMember('w1', 'm1'), 'DELETE', '/auth/workspaces/w1/members/m1'],
  ['leaveWorkspace', () => api.leaveWorkspace('w1'), 'POST', '/auth/workspaces/w1/leave'],
  ['getWorkspaceSettings', () => api.getWorkspaceSettings(), 'GET', '/settings/workspace'],
  ['updateWorkspaceSettings', () => api.updateWorkspaceSettings({ name: 'Z' }), 'PATCH', '/settings/workspace', { name: 'Z' }],
  ['getCredentials', () => api.getCredentials(), 'GET', '/settings/credentials'],
  ['upsertCredential encodes provider', () => api.upsertCredential('open ai', 'sk'), 'PUT', '/settings/credentials/open%20ai', { value: 'sk' }],
  ['deleteCredential', () => api.deleteCredential('groq'), 'DELETE', '/settings/credentials/groq'],
  ['deleteAccount', () => api.deleteAccount('pw'), 'DELETE', '/auth/me', { password: 'pw' }],
  ['getBillingStatus', () => api.getBillingStatus(), 'GET', '/billing/status'],
  ['verifyIapPurchase', () => api.verifyIapPurchase({ platform: 'ios', product_id: 'p', transaction_id: 't' }), 'POST', '/billing/iap/verify', { platform: 'ios', product_id: 'p', transaction_id: 't' }],
];

describe('api endpoint wrappers', () => {
  it.each(cases)('%s', async (...row) => {
    const [, call, method, path, body] = row as Case;
    await call();
    const { url, init } = lastCall();
    expect(url).toBe(`https://api.test/api/v1${path}`);
    expect(init.method ?? 'GET').toBe(method);
    if (body !== undefined) expect(JSON.parse(init.body as string)).toEqual(body);
  });

  it('builds item list queries, dropping empty params', async () => {
    await api.getItems({ q: 'eagle', category: '', sort: 'title' });
    expect(lastCall().url).toBe('https://api.test/api/v1/catalog/items?q=eagle&sort=title');
    await api.getItems();
    expect(lastCall().url).toBe('https://api.test/api/v1/catalog/items');
    await api.getItemsPage({ page: 2, page_size: 10, q: 'x', category: 'COIN', sort: 'year' });
    const url = new URL(lastCall().url);
    expect(Object.fromEntries(url.searchParams)).toEqual({
      paginated: 'true', page: '2', page_size: '10', q: 'x', category: 'COIN', sort: 'year',
    });
    await api.getItemsPage();
    expect(lastCall().url).toBe('https://api.test/api/v1/catalog/items?paginated=true');
  });

  it('uploads photos, identify images, and CSV files as multipart form data', async () => {
    await api.uploadPhoto('i1', 'file:///tmp/a.jpg', 'REVERSE', true, 'ROUND', false, { autoCrop: false });
    let { url, init } = lastCall();
    expect(url).toBe('https://api.test/api/v1/catalog/items/i1/photos');
    const entries = (init.body as any)._parts as [string, unknown][];
    const form = Object.fromEntries(entries.filter(([k]) => k !== 'file'));
    expect(form).toEqual({
      label: 'REVERSE', is_primary: 'true', auto_crop: 'false', remove_background: 'false',
      clean_cutout: 'false', shape_hint: 'ROUND',
    });

    await api.uploadPhoto('i1', 'file:///tmp/a.jpg');
    const defaults = Object.fromEntries(((lastCall().init.body as any)._parts as [string, unknown][]).filter(([k]) => k !== 'file'));
    expect(defaults).toMatchObject({ label: 'OBVERSE', auto_crop: 'true', remove_background: 'true' });
    expect(defaults).not.toHaveProperty('shape_hint');

    await api.identifyImages(['file:///1.jpg', 'file:///2.jpg']);
    ({ url, init } = lastCall());
    expect(url).toBe('https://api.test/api/v1/vision/identify');
    const parts = (init.body as any)._parts as [string, unknown][];
    expect(parts.filter(([k]) => k === 'files')).toHaveLength(2);
    expect(parts).toContainEqual(['intake_mode', 'camera']);
    expect(parts.some(([k]) => k === 'barcode_hint')).toBe(false);
    expect(parts.some(([k]) => k === 'ocr_text_hint')).toBe(false);

    await api.identifyImages(['file:///1.jpg'], 'camera', {
      barcodeHint: '6255905-034',
      ocrTextHint: '  NGC MS 69\n2021 Morgan  ',
    });
    const hintParts = (lastCall().init.body as any)._parts as [string, unknown][];
    expect(hintParts).toContainEqual(['barcode_hint', '6255905-034']);
    expect(hintParts).toContainEqual(['ocr_text_hint', 'NGC MS 69\n2021 Morgan']);

    await api.identifyImages(['file:///1.jpg'], 'camera', {
      barcodeHint: 'invalid barcode with spaces!',
      ocrTextHint: '   ',
    });
    const badParts = (lastCall().init.body as any)._parts as [string, unknown][];
    expect(badParts.some(([k]) => k === 'barcode_hint')).toBe(false);
    expect(badParts.some(([k]) => k === 'ocr_text_hint')).toBe(false);

    await api.importCsv('file:///c.csv');
    expect(lastCall().url).toBe('https://api.test/api/v1/catalog/items/import/csv');
    await api.previewCsvImport('file:///c.csv', 'x.csv');
    expect(lastCall().url).toBe('https://api.test/api/v1/catalog/items/import/preview');
    await api.importMappedCsv('file:///c.csv', { a: 'b' }, true);
    let mapped = (lastCall().init.body as any)._parts as [string, unknown][];
    expect(mapped).toContainEqual(['mapping', '{"a":"b"}']);
    expect(mapped).toContainEqual(['import_photos', 'true']);
    await api.importMappedCsv('file:///c.csv', {}, false);
    mapped = (lastCall().init.body as any)._parts as [string, unknown][];
    expect(mapped).toContainEqual(['import_photos', 'false']);
  });
});

describe('apiFetch', () => {
  it('prefixes /api paths verbatim and normalises relative paths', async () => {
    await apiFetch('/api/v2/thing');
    expect(lastCall().url).toBe('https://api.test/api/v2/thing');
    await apiFetch('relative');
    expect(lastCall().url).toBe('https://api.test/api/v1/relative');
  });

  it('keeps caller-provided headers and does not override Content-Type for FormData', async () => {
    await apiFetch('/x', {
      method: 'POST',
      body: JSON.stringify({}),
      headers: { Accept: 'text/csv', Authorization: 'Bearer other', 'X-Workspace-Id': 'custom', 'Content-Type': 'text/plain' },
    });
    const h = lastCall().init.headers as Headers;
    expect(h.get('Accept')).toBe('text/csv');
    expect(h.get('Authorization')).toBe('Bearer other');
    expect(h.get('X-Workspace-Id')).toBe('custom');
    expect(h.get('Content-Type')).toBe('text/plain');

    await apiFetch('/x', { method: 'POST', body: new FormData() });
    expect((lastCall().init.headers as Headers).has('Content-Type')).toBe(false);
    await apiFetch('/x', { method: 'POST', body: '{}' });
    expect((lastCall().init.headers as Headers).get('Content-Type')).toBe('application/json');
  });

  it('omits auth headers when signed out', async () => {
    (storage.getAuthToken as jest.Mock).mockReturnValue(null);
    (storage.getActiveWorkspaceId as jest.Mock).mockReturnValue(null);
    await apiFetch('/x');
    const h = lastCall().init.headers as Headers;
    expect(h.has('Authorization')).toBe(false);
    expect(h.has('X-Workspace-Id')).toBe(false);
  });

  it('clears the token and notifies on 401 (handler optional)', async () => {
    const setToken = jest.spyOn(storage, 'setAuthToken').mockResolvedValue(undefined as never);
    fetchMock.mockResolvedValue({ ok: false, status: 401, json: async () => ({}) });
    const handler = jest.fn();
    setOnUnauthorizedHandler(handler);
    await expect(apiFetch('/x')).rejects.toMatchObject({ status: 401, code: 'UNAUTHORIZED' });
    expect(setToken).toHaveBeenCalledWith(null);
    expect(handler).toHaveBeenCalledTimes(1);
    setOnUnauthorizedHandler(null);
    await expect(apiFetch('/x')).rejects.toBeInstanceOf(ApiError);

    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 401,
      json: async () => ({ detail: 'Invalid MFA code.' }),
    });
    await expect(apiFetch('/auth/mfa/verify')).rejects.toMatchObject({
      message: 'Invalid MFA code.',
      status: 401,
      code: 'UNAUTHORIZED',
    });
  });

  it('maps error payloads (detail, message, error, non-object, non-JSON, 204)', async () => {
    const fail = (status: number, json: () => Promise<unknown>) =>
      fetchMock.mockResolvedValueOnce({ ok: false, status, json });
    fail(400, async () => ({ detail: 'bad detail', code: 'E1' }));
    await expect(apiFetch('/x')).rejects.toMatchObject({ message: 'bad detail', code: 'E1', status: 400 });
    fail(400, async () => ({ message: 'bad message' }));
    await expect(apiFetch('/x')).rejects.toMatchObject({ message: 'bad message' });
    fail(400, async () => ({ error: 'bad error' }));
    await expect(apiFetch('/x')).rejects.toMatchObject({ message: 'bad error' });
    fail(500, async () => ({}));
    await expect(apiFetch('/x')).rejects.toMatchObject({ message: 'API error 500' });
    fail(500, async () => 'plain');
    await expect(apiFetch('/x')).rejects.toMatchObject({ message: 'API error 500', details: 'plain' });
    fail(502, async () => { throw new Error('html'); });
    await expect(apiFetch('/x')).rejects.toMatchObject({ message: 'API error 502' });

    fetchMock.mockResolvedValueOnce({ ok: true, status: 204, json: jest.fn() });
    await expect(apiFetch('/x')).resolves.toBeUndefined();
  });
});

describe('resolveMediaUrl / openSafeExternalUrl / createFormDataFilePart', () => {
  it('accepts safe schemes and rewrites relative paths against production', () => {
    expect(resolveMediaUrl(null)).toBeUndefined();
    expect(resolveMediaUrl(5 as never)).toBeUndefined();
    expect(resolveMediaUrl('   ')).toBeUndefined();
    expect(resolveMediaUrl(' https://x/y.jpg ')).toBe('https://x/y.jpg');
    expect(resolveMediaUrl('file:///a.jpg')).toBe('file:///a.jpg');
    expect(resolveMediaUrl('data:image/png;base64,AA')).toBe('data:image/png;base64,AA');
    expect(resolveMediaUrl('http://insecure/a.jpg')).toBe('http://insecure/a.jpg'); // __DEV__ in jest
    expect(resolveMediaUrl('javascript:alert(1)')).toBeUndefined();
    expect(resolveMediaUrl('/media/a.jpg')).toBe(`${storage.PRODUCTION_API_URL.replace(/\/+$/, '')}/media/a.jpg`);
    expect(resolveMediaUrl('media/a.jpg')).toMatch(/\/media\/a\.jpg$/);
  });

  it('opens only supported https links', async () => {
    const can = jest.spyOn(Linking, 'canOpenURL').mockResolvedValue(true);
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined as never);
    await expect(openSafeExternalUrl(undefined)).resolves.toBe(false);
    await expect(openSafeExternalUrl('ftp://x')).resolves.toBe(false);
    await expect(openSafeExternalUrl(' https://ok.test ')).resolves.toBe(true);
    expect(open).toHaveBeenCalledWith('https://ok.test');
    can.mockResolvedValueOnce(false);
    await expect(openSafeExternalUrl('https://no.test')).resolves.toBe(false);
    can.mockRejectedValueOnce(new Error('x'));
    await expect(openSafeExternalUrl('https://err.test')).resolves.toBe(false);
  });

  it('provides byte reads for native parts and a blob for web', async () => {
    fetchMock.mockResolvedValueOnce({ arrayBuffer: async () => new Uint8Array([1, 2]).buffer });
    const part = await createFormDataFilePart('file:///a.jpg', 'a.jpg');
    expect(part).toMatchObject({ uri: 'file:///a.jpg', name: 'a.jpg', type: 'image/jpeg' });
    expect(Array.from(await part.bytes())).toEqual([1, 2]);
    fetchMock.mockRejectedValueOnce(new Error('x'));
    expect((await part.bytes()).length).toBe(0);

    const original = Platform.OS;
    (Platform as any).OS = 'web';
    try {
      const blob = { bytes: undefined as unknown };
      fetchMock.mockResolvedValueOnce({ blob: async () => blob });
      expect(await createFormDataFilePart('blob:x', 'b.jpg', 'image/png')).toBe(blob);
      expect(typeof blob.bytes).toBe('function');
      fetchMock.mockRejectedValueOnce(new Error('x'));
      expect(await createFormDataFilePart('blob:y', 'c.jpg')).toMatchObject({ uri: 'blob:y' });
    } finally {
      (Platform as any).OS = original;
    }
  });
});
