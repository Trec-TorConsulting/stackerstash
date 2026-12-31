/**
 * Typed clients for PWA feature surfaces not yet in the core `api` object.
 * Paths match backend Django Ninja routers mounted under `/api/v1`.
 */
import { apiFetch } from './api';

function enc(seg: string): string {
  return encodeURIComponent(String(seg));
}

export const parityApi = {
  // Registry / albums
  listRegistryTemplates: () => apiFetch<any[]>('/registry/templates'),
  listRegistryTemplateSuggestions: () => apiFetch<any[]>('/registry/templates/suggestions'),
  listAlbums: () => apiFetch<any[]>('/registry/sets/'),
  getAlbum: (id: string) => apiFetch<any>(`/registry/sets/${enc(id)}`),
  createAlbum: (payload: Record<string, unknown>) =>
    apiFetch<any>('/registry/sets/', { method: 'POST', body: JSON.stringify(payload) }),
  deleteAlbum: (id: string) =>
    apiFetch<void>(`/registry/sets/${enc(id)}`, { method: 'DELETE' }),
  autoMatchAlbum: (id: string) =>
    apiFetch<any>(`/registry/sets/${enc(id)}/auto-match`, { method: 'POST' }),
  whatIfAlbum: (id: string, payload: Record<string, unknown>) =>
    apiFetch<any>(`/registry/sets/${enc(id)}/what-if`, { method: 'POST', body: JSON.stringify(payload) }),
  pushMissingToWantList: (id: string, payload: Record<string, unknown>) =>
    apiFetch<any>(`/registry/sets/${enc(id)}/push-missing-to-want-list`, { method: 'POST', body: JSON.stringify(payload) }),

  // Want list
  listWantItems: () => apiFetch<unknown[]>('/wantlist/'),
  createWantItem: (payload: Record<string, unknown>) =>
    apiFetch<unknown>('/wantlist/', { method: 'POST', body: JSON.stringify(payload) }),
  deleteWantItem: (id: string) =>
    apiFetch<void>(`/wantlist/${enc(id)}`, { method: 'DELETE' }),

  // Alerts
  listAlertRules: () => apiFetch<unknown[]>('/alerts/rules'),
  createAlertRule: (payload: Record<string, unknown>) =>
    apiFetch<unknown>('/alerts/rules', { method: 'POST', body: JSON.stringify(payload) }),
  patchAlertRule: (id: string, payload: Record<string, unknown>) =>
    apiFetch<unknown>(`/alerts/rules/${enc(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteAlertRule: (id: string) =>
    apiFetch<void>(`/alerts/rules/${enc(id)}`, { method: 'DELETE' }),

  // Deal finder / liquidity
  listDealSkus: () => apiFetch<Array<{ code: string; label: string }>>('/liquidity/skus'),
  listDeals: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(params).toString();
    return apiFetch<unknown[]>(`/liquidity/deals${qs ? `?${qs}` : ''}`);
  },

  // Dealer desk
  listBuyTickets: () => apiFetch<unknown[]>('/dealer/buy-tickets'),
  listDealerCustomers: () => apiFetch<unknown[]>('/dealer/customers'),
  getDealerSettings: () => apiFetch<unknown>('/dealer/settings'),

  // POS
  getPosSettings: () => apiFetch<unknown>('/pos/settings'),
  listPosCatalog: () => apiFetch<unknown[]>('/pos/catalog'),
  listPosTransactions: () => apiFetch<unknown[]>('/pos/transactions'),

  // Tax
  listTaxLots: () => apiFetch<unknown[]>('/tax/lots'),
  getTaxSummary: () => apiFetch<unknown>('/tax/summary'),
  listTaxSnapshots: () => apiFetch<unknown[]>('/tax/snapshots'),

  // Grading
  listGradingBatches: () => apiFetch<unknown[]>('/grading/batches'),
  createGradingBatch: (payload: Record<string, unknown>) =>
    apiFetch<unknown>('/grading/batches', { method: 'POST', body: JSON.stringify(payload) }),

  // Group grading
  listGroupBatches: () => apiFetch<unknown[]>('/group-grading/batches'),
  createGroupBatch: (payload: Record<string, unknown>) =>
    apiFetch<unknown>('/group-grading/batches', { method: 'POST', body: JSON.stringify(payload) }),

  // Emergency
  listBeneficiaries: () => apiFetch<unknown[]>('/emergency/beneficiaries'),
  listEmergencyTags: () => apiFetch<unknown[]>('/emergency/tags'),
  listAccessRequests: () => apiFetch<unknown[]>('/emergency/access-requests'),

  // Verification (mounted under catalog)
  listItemVerifications: (itemId: string) =>
    apiFetch<unknown[]>(`/catalog/items/${enc(itemId)}/verifications`),
  createItemVerification: (itemId: string, payload: Record<string, unknown>) =>
    apiFetch<unknown>(`/catalog/items/${enc(itemId)}/verifications`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Syndication
  listSyndicationChannels: () => apiFetch<unknown>('/syndication/channels'),
  listSyndicationConnections: () => apiFetch<unknown[]>('/syndication/connections'),
  listSyndicationJobs: () => apiFetch<unknown[]>('/syndication/jobs'),
};
