import { parityApi } from '../services/parityApi';
import * as apiMod from '../services/api';

jest.mock('../services/api', () => {
  const actual = jest.requireActual('../services/api');
  return {
    ...actual,
    apiFetch: jest.fn(),
  };
});

const apiFetch = apiMod.apiFetch as jest.Mock;

beforeEach(() => {
  apiFetch.mockReset();
  apiFetch.mockResolvedValue([]);
});

describe('parityApi', () => {
  const cases: Array<[string, () => Promise<unknown>, string, string?]> = [
    ['listAlbums', () => parityApi.listAlbums(), 'GET', '/registry/sets/'],
    ['listWantItems', () => parityApi.listWantItems(), 'GET', '/wantlist/'],
    ['listAlertRules', () => parityApi.listAlertRules(), 'GET', '/alerts/rules'],
    ['listDeals', () => parityApi.listDeals(), 'GET', '/liquidity/deals'],
    ['listBuyTickets', () => parityApi.listBuyTickets(), 'GET', '/dealer/buy-tickets'],
    ['listPosTransactions', () => parityApi.listPosTransactions(), 'GET', '/pos/transactions'],
    ['listTaxLots', () => parityApi.listTaxLots(), 'GET', '/tax/lots'],
    ['listGradingBatches', () => parityApi.listGradingBatches(), 'GET', '/grading/batches'],
    ['listGroupBatches', () => parityApi.listGroupBatches(), 'GET', '/group-grading/batches'],
    ['listBeneficiaries', () => parityApi.listBeneficiaries(), 'GET', '/emergency/beneficiaries'],
    [
      'listItemVerifications',
      () => parityApi.listItemVerifications('i1'),
      'GET',
      '/catalog/items/i1/verifications',
    ],
    [
      'listSyndicationConnections',
      () => parityApi.listSyndicationConnections(),
      'GET',
      '/syndication/connections',
    ],
  ];

  it.each(cases)('%s hits %s %s', async (_name, call, _method, path) => {
    await call();
    expect(apiFetch.mock.calls.some((c) => c[0] === path)).toBe(true);
  });

  it('createAlbum posts JSON body', async () => {
    await parityApi.createAlbum({ name: 'A' });
    expect(apiFetch).toHaveBeenCalledWith('/registry/sets/', {
      method: 'POST',
      body: JSON.stringify({ name: 'A' }),
    });
  });
});
