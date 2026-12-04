import { Platform } from 'react-native';
import * as ExpoIap from 'expo-iap';
import { ApiError, api } from './api';

/** Must match backend `_IAP_PRODUCT_TO_TIER` in billing_api.py */
export const IAP_PRODUCT_IDS = [
  'com.stackerstash.plus.monthly',
  'com.stackerstash.unlimited.monthly',
  'com.stackerstash.dealer_pro.monthly',
  'com.stackerstash.dedicated.monthly',
] as const;

export type IapProductId = (typeof IAP_PRODUCT_IDS)[number];

export type IapProduct = {
  id: string;
  title: string;
  description: string;
  displayPrice: string;
};

export class IapUnavailableError extends Error {
  constructor(message = 'In-app purchases are unavailable on this device or store products are not configured.') {
    super(message);
    this.name = 'IapUnavailableError';
  }
}

let connectionReady = false;

async function ensureConnection(): Promise<void> {
  if (connectionReady) return;
  try {
    await ExpoIap.initConnection();
    connectionReady = true;
  } catch (err) {
    throw new IapUnavailableError(
      err instanceof Error ? err.message : 'Could not connect to the App Store / Play Billing.'
    );
  }
}

function asProductList(raw: unknown): IapProduct[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((item: any) => {
      const id = String(item?.id || item?.productId || item?.productIdAndroid || '');
      if (!id) return null;
      return {
        id,
        title: String(item?.title || item?.name || id),
        description: String(item?.description || ''),
        displayPrice: String(item?.displayPrice || item?.localizedPrice || item?.price || ''),
      } satisfies IapProduct;
    })
    .filter(Boolean) as IapProduct[];
}

export async function fetchSubscriptionProducts(): Promise<IapProduct[]> {
  await ensureConnection();
  try {
    const raw = await ExpoIap.fetchProducts({
      skus: [...IAP_PRODUCT_IDS],
      type: 'subs',
    });
    const products = asProductList(raw);
    if (!products.length) {
      throw new IapUnavailableError(
        'No subscription products returned. Configure App Store Connect / Play Console SKUs first.'
      );
    }
    return products;
  } catch (err) {
    if (err instanceof IapUnavailableError) throw err;
    throw new IapUnavailableError(
      err instanceof Error ? err.message : 'Failed to load subscription products.'
    );
  }
}

function purchaseFields(purchase: any): {
  product_id: string;
  transaction_id: string;
  receipt_data: string;
} {
  const product_id = String(
    purchase?.productId || purchase?.productIdAndroid || purchase?.id || ''
  );
  const transaction_id = String(
    purchase?.transactionId ||
      purchase?.id ||
      purchase?.purchaseToken ||
      purchase?.orderId ||
      ''
  );
  const receipt_data = String(
    purchase?.purchaseToken ||
      purchase?.jwsRepresentationIOS ||
      purchase?.transactionReceipt ||
      purchase?.verificationData?.jwsRepresentation ||
      ''
  );
  if (!product_id || !transaction_id) {
    throw new Error('Purchase completed without a product or transaction id.');
  }
  return { product_id, transaction_id, receipt_data };
}

export async function purchaseSubscription(productId: string): Promise<void> {
  await ensureConnection();
  try {
    const result = await ExpoIap.requestPurchase({
      type: 'subs',
      request:
        Platform.OS === 'ios'
          ? { apple: { sku: productId } }
          : { google: { skus: [productId] } },
    });
    const purchases = Array.isArray(result) ? result : result ? [result] : [];
    if (!purchases.length) {
      throw new IapUnavailableError('Purchase was cancelled or returned no transaction.');
    }
    for (const purchase of purchases) {
      const fields = purchaseFields(purchase);
      await api.verifyIapPurchase({
        platform: Platform.OS === 'ios' ? 'ios' : 'android',
        ...fields,
      });
      try {
        await ExpoIap.finishTransaction({ purchase, isConsumable: false });
      } catch {
        // Non-fatal: entitlement already verified server-side.
      }
    }
  } catch (err) {
    if (err instanceof IapUnavailableError) throw err;
    if (err instanceof ApiError) throw err;
    throw new IapUnavailableError(
      err instanceof Error ? err.message : 'Purchase failed.'
    );
  }
}

export type RestoreResult = {
  verified: number;
  storeContacted: boolean;
};

/**
 * Contacts the platform store for existing entitlements, then verifies each with the backend.
 * Must not succeed by only refetching /billing/status.
 */
export async function restoreAndVerifyPurchases(): Promise<RestoreResult> {
  await ensureConnection();
  try {
    if (Platform.OS === 'ios' && typeof (ExpoIap as any).syncIOS === 'function') {
      try {
        await (ExpoIap as any).syncIOS();
      } catch {
        // syncIOS can fail on simulator; continue to available purchases.
      }
    }
    const available = await ExpoIap.getAvailablePurchases();
    const list = Array.isArray(available) ? available : [];
    let verified = 0;
    for (const purchase of list) {
      try {
        const fields = purchaseFields(purchase);
        if (!IAP_PRODUCT_IDS.includes(fields.product_id as IapProductId)) continue;
        await api.verifyIapPurchase({
          platform: Platform.OS === 'ios' ? 'ios' : 'android',
          ...fields,
        });
        verified += 1;
      } catch {
        // Continue verifying remaining purchases.
      }
    }
    return { verified, storeContacted: true };
  } catch (err) {
    if (err instanceof IapUnavailableError) throw err;
    throw new IapUnavailableError(
      err instanceof Error ? err.message : 'Unable to restore purchases from the store.'
    );
  }
}
