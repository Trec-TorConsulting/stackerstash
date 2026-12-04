jest.mock('expo-iap', () => ({
  initConnection: jest.fn(async () => true),
  fetchProducts: jest.fn(),
  requestPurchase: jest.fn(),
  getAvailablePurchases: jest.fn(),
  finishTransaction: jest.fn(async () => undefined),
  syncIOS: jest.fn(async () => undefined),
}));

jest.mock('../services/api', () => ({
  api: {
    verifyIapPurchase: jest.fn(async () => ({ tier: 'PLUS' })),
  },
}));

import * as ExpoIap from 'expo-iap';
import { api } from '../services/api';
import {
  fetchSubscriptionProducts,
  IapUnavailableError,
  purchaseSubscription,
  restoreAndVerifyPurchases,
} from '../services/iap';

describe('iap service', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('loads subscription products', async () => {
    (ExpoIap.fetchProducts as jest.Mock).mockResolvedValue([
      { id: 'com.stackerstash.plus.monthly', title: 'Plus', displayPrice: '$9.99' },
    ]);
    const products = await fetchSubscriptionProducts();
    expect(products).toEqual([
      expect.objectContaining({ id: 'com.stackerstash.plus.monthly', displayPrice: '$9.99' }),
    ]);
  });

  it('fails closed when store returns no products', async () => {
    (ExpoIap.fetchProducts as jest.Mock).mockResolvedValue([]);
    await expect(fetchSubscriptionProducts()).rejects.toBeInstanceOf(IapUnavailableError);
  });

  it('purchases and verifies with the backend', async () => {
    (ExpoIap.requestPurchase as jest.Mock).mockResolvedValue({
      productId: 'com.stackerstash.plus.monthly',
      transactionId: 'tx_1',
      purchaseToken: 'tok_1',
    });
    await purchaseSubscription('com.stackerstash.plus.monthly');
    expect(api.verifyIapPurchase).toHaveBeenCalledWith(
      expect.objectContaining({
        product_id: 'com.stackerstash.plus.monthly',
        transaction_id: 'tx_1',
      })
    );
  });

  it('restores by contacting the store then verifying', async () => {
    (ExpoIap.getAvailablePurchases as jest.Mock).mockResolvedValue([
      {
        productId: 'com.stackerstash.plus.monthly',
        transactionId: 'tx_2',
        purchaseToken: 'tok_2',
      },
    ]);
    const result = await restoreAndVerifyPurchases();
    expect(result).toEqual({ verified: 1, storeContacted: true });
    expect(api.verifyIapPurchase).toHaveBeenCalled();
  });
});
