import React from 'react';
import { Alert } from 'react-native';
import { render, screen, waitFor, fireEvent, cleanup, act } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as ImagePicker from 'expo-image-picker';
import { ItemDetailScreen } from '../screens/vault/ItemDetailScreen';
import * as apiModule from '../services/api';
import { api } from '../services/api';

let mockRole: string | undefined = 'OWNER';
let mockOffline = false;
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u1' },
    currentWorkspace: { id: 'ws_1', name: 'V', default_currency: 'USD', role: mockRole },
  }),
}));
jest.mock('../hooks/useNetworkStatus', () => ({
  useNetworkStatus: () => ({ isOffline: mockOffline }),
}));
jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: {
    getItem: jest.fn(),
    getItemValuations: jest.fn(),
    getContainers: jest.fn(),
    deleteItem: jest.fn(),
    updateItem: jest.fn(),
    duplicateItem: jest.fn(),
    getCertUrl: jest.fn(),
    appraiseItem: jest.fn(),
    getAppraisalJob: jest.fn(),
    uploadPhoto: jest.fn(),
    deletePhoto: jest.fn(),
    rotatePhoto: jest.fn(),
    setPrimaryPhoto: jest.fn(),
  },
  openSafeExternalUrl: jest.fn(),
}));
jest.mock('../components/PhotoCropModal', () => ({
  PhotoCropModal: (p: any) => {
    const { Text, TouchableOpacity, View } = require('react-native');
    const R = require('react');
    return p.visible
      ? R.createElement(View, { testID: 'crop-modal' }, [
          R.createElement(Text, { key: 'u', testID: 'crop-uri' }, p.uri),
          R.createElement(TouchableOpacity, { key: 'a', testID: 'crop-apply', onPress: () => p.onApply('file:///cropped.jpg') }),
          R.createElement(TouchableOpacity, { key: 'c', testID: 'crop-cancel', onPress: p.onCancel }),
        ])
      : null;
  },
}));
jest.mock('../screens/vault/ItemFormModal', () => ({
  ItemFormModal: (p: any) => {
    const { Text, TouchableOpacity, View } = require('react-native');
    const R = require('react');
    return p.visible
      ? R.createElement(View, { testID: 'form-modal' }, [
          R.createElement(Text, { key: 'e', testID: 'form-error' }, p.errorMessage || ''),
          R.createElement(TouchableOpacity, { key: 's', testID: 'form-submit', onPress: () => p.onSubmit({ title: 'New title' }) }),
          R.createElement(TouchableOpacity, { key: 'c', testID: 'form-close', onPress: p.onClose }),
        ])
      : null;
  },
}));

const photos = [
  { id: 'p2', url: 'https://x.test/b.jpg', label: 'REVERSE', is_primary: false },
  { id: 'p1', url: 'https://x.test/a.jpg', label: 'OBVERSE', is_primary: true },
  { id: 'p3', image_url: 'https://x.test/c.jpg', label: 'WEIRD', is_primary: false },
  { id: 'bad', label: 'OTHER' },
];

const baseItem: any = {
  id: 'i1', title: 'Morgan Dollar', category: 'COIN', market_value: '145.00', melt_value: '20.00',
  metal_type: 'SILVER', grading_service: 'PCGS', cert_number: '123', notes: 'Nice toning', container_name: 'Safe',
  year: 1921, photos,
};

const navigation = { goBack: jest.fn(), push: jest.fn(), navigate: jest.fn() };
let client: QueryClient;
const mount = async (item: any = baseItem) => {
  (api.getItem as jest.Mock).mockResolvedValue(item);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const out = await render(
    <QueryClientProvider client={client}>
      <ItemDetailScreen route={{ params: { id: 'i1' } }} navigation={navigation} />
    </QueryClientProvider>
  );
  await screen.findByTestId('item-detail-scroll');
  return out;
};
const alertButtons = (n = 0) => (Alert.alert as jest.Mock).mock.calls[n][2] as any[];
const realSetTimeout = global.setTimeout;
const sleep = (ms: number) => act(async () => { await new Promise((r) => realSetTimeout(r, ms)); });
const bannerGone = async () => {
  await sleep(700);
  expect(screen.queryByTestId('appraisal-progress-banner')).toBeNull();
};

beforeEach(() => {
  mockRole = 'OWNER';
  mockOffline = false;
  jest.clearAllMocks();
  (Alert.alert as jest.Mock).mockReset();
  (api.getItemValuations as jest.Mock).mockResolvedValue([]);
  (api.getContainers as jest.Mock).mockResolvedValue([]);
  (apiModule.openSafeExternalUrl as jest.Mock).mockResolvedValue(true);
});
afterEach(async () => {
  await cleanup();
  global.setTimeout = realSetTimeout;
});

describe('ItemDetailScreen loading and errors', () => {
  it('shows a spinner, an offline notice, and an error with retry', async () => {
    (api.getItem as jest.Mock).mockReturnValue(new Promise(() => undefined));
    const c = new QueryClient();
    const view = await render(
      <QueryClientProvider client={c}><ItemDetailScreen route={{ params: { id: 'i1' } }} navigation={navigation} /></QueryClientProvider>
    );
    expect(screen.getByTestId('item-loading')).toBeTruthy();
    await view.unmount();

    mockOffline = true;
    const c2 = new QueryClient();
    await render(
      <QueryClientProvider client={c2}><ItemDetailScreen route={{ params: { id: 'i1' } }} navigation={navigation} /></QueryClientProvider>
    );
    expect(screen.getByText(/You're offline and this item isn't saved/)).toBeTruthy();
    await cleanup();
    mockOffline = false;

    (api.getItem as jest.Mock).mockRejectedValueOnce(new Error('gone')).mockResolvedValueOnce(baseItem);
    const c3 = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    await render(
      <QueryClientProvider client={c3}><ItemDetailScreen route={{ params: { id: 'i1' } }} navigation={navigation} /></QueryClientProvider>
    );
    expect(await screen.findByText('gone')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('item-retry-button'));
    expect(await screen.findByText('Morgan Dollar')).toBeTruthy();
  });

  it('shows a generic error message for non-Error failures', async () => {
    (api.getItem as jest.Mock).mockRejectedValueOnce('x');
    const c = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    await render(
      <QueryClientProvider client={c}><ItemDetailScreen route={{ params: { id: 'i1' } }} navigation={navigation} /></QueryClientProvider>
    );
    expect(await screen.findByText('Please check your connection and try again.')).toBeTruthy();
  });
});

describe('ItemDetailScreen display', () => {
  it('shows values, melt, cert, specs, notes, container, and sorted valid photos', async () => {
    await mount();
    expect(screen.getByText('Morgan Dollar')).toBeTruthy();
    expect(screen.getByText('$145.00')).toBeTruthy();
    expect(screen.getAllByText('$20.00').length).toBeGreaterThan(0);
    expect(screen.getByText('In: Safe')).toBeTruthy();
    expect(screen.getByText('Nice toning')).toBeTruthy();
    expect(screen.getByText('Verify PCGS Cert #123')).toBeTruthy();
    expect(screen.getByTestId('spec-card-identity')).toBeTruthy();
    expect(screen.getByLabelText(/Front Coin photo 1 of 3, primary/)).toBeTruthy();
    expect(screen.getByLabelText(/WEIRD photo 3 of 3/)).toBeTruthy();
    expect(screen.queryByTestId('view-only-banner')).toBeNull();
  });

  it('falls back to totals, "Unvalued", the primary photo, and untitled names', async () => {
    await mount({ id: 'i2', category: 'PAPER', total_market_value: 12, total_melt_value: 5, metal_type: 'NONE', primary_photo_url: 'https://x.test/p.jpg' });
    expect(screen.getByText('Untitled Item')).toBeTruthy();
    expect(screen.getByText('$12')).toBeTruthy();
    expect(screen.queryByText('Melt Value')).toBeNull();
    expect(screen.getByTestId('photo-slide-fallback')).toBeTruthy();
    expect(screen.queryByTestId('verify-cert-button')).toBeNull();
    await cleanup();
    await mount({ id: 'i3', name: 'Named', category: 'COIN' });
    expect(screen.getByText('Named')).toBeTruthy();
    expect(screen.getAllByText('Unvalued').length).toBeGreaterThan(0);
    expect(screen.getByText('No Photos Uploaded')).toBeTruthy();
    expect(screen.queryByTestId('photo-set-primary-btn')).toBeNull();
  });

  it('is read-only for viewers', async () => {
    mockRole = 'VIEWER';
    await mount();
    expect(screen.getByTestId('view-only-banner')).toBeTruthy();
    expect(screen.queryByTestId('edit-item-button')).toBeNull();
    expect(screen.queryByTestId('appraise-button')).toBeNull();
    expect(screen.queryByTestId('photo-tools')).toBeNull();
    expect(api.getContainers).not.toHaveBeenCalled();
  });

  it('opens the lightbox on a slide and navigates photos by pill', async () => {
    await mount();
    await fireEvent.press(screen.getByTestId('photo-slide-1'));
    expect(await screen.findByTestId('lightbox-active-image')).toBeTruthy();
    expect(screen.getByText('2 / 3')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('lightbox-pill-2'));
    expect(screen.getByText('3 / 3')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('lightbox-close-button'));
  });

  it('tracks carousel scrolling and opens the fallback photo lightbox', async () => {
    await mount();
    await fireEvent(screen.getByTestId('photo-slide-0').parent!.parent!, 'momentumScrollEnd', { nativeEvent: { contentOffset: { x: 0 } } });
    await cleanup();
    await mount({ id: 'i2', title: 'T', category: 'COIN', primary_photo_url: 'https://x.test/p.jpg' });
    await fireEvent.press(screen.getByTestId('photo-slide-fallback'));
    expect(await screen.findByTestId('lightbox-active-image')).toBeTruthy();
    expect(screen.queryByTestId('lightbox-pill-0')).toBeNull();
  });
});

describe('ItemDetailScreen actions', () => {
  it('edits the item and reports save errors', async () => {
    (api.updateItem as jest.Mock).mockRejectedValueOnce(new Error('invalid')).mockResolvedValueOnce({});
    await mount();
    await fireEvent.press(screen.getByTestId('edit-item-button'));
    await fireEvent.press(screen.getByTestId('form-submit'));
    await waitFor(() => expect(screen.getByTestId('form-error')).toHaveTextContent('invalid'));
    await fireEvent.press(screen.getByTestId('form-submit'));
    await waitFor(() => expect(screen.queryByTestId('form-modal')).toBeNull());
    expect(api.updateItem).toHaveBeenCalledWith('i1', { title: 'New title' });
    await fireEvent.press(screen.getByTestId('edit-item-button'));
    await fireEvent.press(screen.getByTestId('form-close'));
    expect(screen.queryByTestId('form-modal')).toBeNull();
  });

  it('confirms deletion and navigates back; shows errors otherwise', async () => {
    (api.deleteItem as jest.Mock).mockRejectedValueOnce(new Error('locked')).mockResolvedValueOnce(undefined);
    await mount();
    await fireEvent.press(screen.getByTestId('delete-item-button'));
    await alertButtons().find((b) => b.text === 'Delete').onPress();
    expect(await screen.findByTestId('item-action-error')).toHaveTextContent('locked');
    await alertButtons().find((b) => b.text === 'Delete').onPress();
    await waitFor(() => expect(navigation.goBack).toHaveBeenCalled());
  });

  it('shows a default delete error message', async () => {
    (api.deleteItem as jest.Mock).mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(screen.getByTestId('delete-item-button'));
    await alertButtons().find((b) => b.text === 'Delete').onPress();
    expect(await screen.findByText('Failed to delete item.')).toBeTruthy();
  });

  it('duplicates the item (push, navigate fallback, and failure)', async () => {
    (api.duplicateItem as jest.Mock).mockResolvedValueOnce({ id: 'copy1' }).mockRejectedValueOnce(new Error('quota')).mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(screen.getByTestId('duplicate-item-button'));
    await alertButtons(0).find((b) => b.text === 'Duplicate').onPress();
    expect(navigation.push).toHaveBeenCalledWith('ItemDetail', { id: 'copy1' });

    await fireEvent.press(screen.getByTestId('duplicate-item-button'));
    await alertButtons(1).find((b) => b.text === 'Duplicate').onPress();
    expect(await screen.findByText('quota')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('duplicate-item-button'));
    await alertButtons(2).find((b) => b.text === 'Duplicate').onPress();
    expect(await screen.findByText('Failed to duplicate item.')).toBeTruthy();
  });

  it('falls back to navigate when push is unavailable', async () => {
    (api.duplicateItem as jest.Mock).mockResolvedValue({ id: 'copy2' });
    (api.getItem as jest.Mock).mockResolvedValue(baseItem);
    const nav = { goBack: jest.fn(), navigate: jest.fn() };
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    await render(
      <QueryClientProvider client={client}><ItemDetailScreen route={{ params: { id: 'i1' } }} navigation={nav} /></QueryClientProvider>
    );
    await screen.findByTestId('duplicate-item-button');
    await fireEvent.press(screen.getByTestId('duplicate-item-button'));
    await alertButtons().find((b) => b.text === 'Duplicate').onPress();
    expect(nav.navigate).toHaveBeenCalledWith('ItemDetail', { id: 'copy2' });
  });

  it('verifies certificates with every outcome', async () => {
    (api.getCertUrl as jest.Mock)
      .mockResolvedValueOnce({ url: null })
      .mockResolvedValueOnce({ url: 'https://pcgs.test/123' })
      .mockResolvedValueOnce({ url: 'https://pcgs.test/123' })
      .mockRejectedValueOnce(new Error('lookup down'))
      .mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(screen.getByTestId('verify-cert-button'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('Verification Unavailable', expect.any(String)));
    await fireEvent.press(screen.getByTestId('verify-cert-button'));
    await waitFor(() => expect(apiModule.openSafeExternalUrl).toHaveBeenCalledWith('https://pcgs.test/123'));
    (apiModule.openSafeExternalUrl as jest.Mock).mockResolvedValueOnce(false);
    await fireEvent.press(screen.getByTestId('verify-cert-button'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('Could Not Open Link', expect.any(String)));
    await fireEvent.press(screen.getByTestId('verify-cert-button'));
    expect(await screen.findByText('lookup down')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('verify-cert-button'));
    expect(await screen.findByText('Failed to look up certificate.')).toBeTruthy();
  });

  it('toggles the market value lock and reports failures', async () => {
    (api.updateItem as jest.Mock).mockResolvedValueOnce({}).mockRejectedValueOnce(new Error('nope')).mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(screen.getByTestId('lock-value-button'));
    await waitFor(() => expect(api.updateItem).toHaveBeenCalledWith('i1', { lock_market_value: true }));
    await fireEvent.press(screen.getByTestId('lock-value-button'));
    expect(await screen.findByText('nope')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('lock-value-button'));
    expect(await screen.findByText('Failed to update value lock.')).toBeTruthy();
  });
});

describe('ItemDetailScreen appraisal', () => {
  const fastTimers = () => {
    jest.spyOn(global, 'setTimeout').mockImplementation(((fn: () => void, ms?: number, ...a: unknown[]) =>
      realSetTimeout(fn, ms === 1200 ? 0 : ms === 1500 || ms === 2500 ? 400 : ms, ...a)) as never);
  };

  it('polls to completion, showing step progress', async () => {
    fastTimers();
    (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'j1', status: 'PENDING' });
    (api.getAppraisalJob as jest.Mock)
      .mockResolvedValueOnce({ id: 'j1', status: 'RUNNING', steps: { SEARCH_COMPS: 'RUNNING' } })
      .mockResolvedValueOnce({ id: 'j1', status: 'RUNNING', steps: { SEARCH_COMPS: 'DONE' } })
      .mockResolvedValueOnce({ id: 'j1', status: 'RUNNING' })
      .mockResolvedValueOnce({ id: 'j1', status: 'COMPLETED' });
    await mount();
    await fireEvent.press(screen.getByTestId('appraise-button'));
    expect(await screen.findByText('Appraisal completed!')).toBeTruthy();
    await bannerGone();
    expect(api.getAppraisalJob).toHaveBeenCalledTimes(4);
  });

  it('ignores a second press while appraising and surfaces job failures', async () => {
    fastTimers();
    (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'j1', status: 'PENDING' });
    (api.getAppraisalJob as jest.Mock).mockResolvedValue({ id: 'j1', status: 'FAILED', error_message: 'No comps' });
    await mount();
    await fireEvent.press(screen.getByTestId('reappraise-button'));
    await fireEvent.press(screen.getByTestId('appraise-button'));
    expect(await screen.findByText('No comps')).toBeTruthy();
    expect(api.appraiseItem).toHaveBeenCalledTimes(1);
    await bannerGone();
  });

  it('uses default failure text and handles start errors', async () => {
    fastTimers();
    (api.appraiseItem as jest.Mock)
      .mockResolvedValueOnce({ id: 'j1', status: 'FAILED' })
      .mockRejectedValueOnce(new Error('rate limited'))
      .mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(screen.getByTestId('appraise-button'));
    expect(await screen.findByText('Appraisal failed')).toBeTruthy();
    await bannerGone();
    await fireEvent.press(screen.getByTestId('appraise-button'));
    expect(await screen.findByText('rate limited')).toBeTruthy();
    await bannerGone();
    await fireEvent.press(screen.getByTestId('appraise-button'));
    expect(await screen.findByText('Failed to start appraisal')).toBeTruthy();
  });

  it('gives up polling after 90 attempts', async () => {
    fastTimers();
    (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'j1', status: 'RUNNING' });
    (api.getAppraisalJob as jest.Mock).mockResolvedValue({ id: 'j1', status: 'RUNNING' });
    await mount();
    await fireEvent.press(screen.getByTestId('appraise-button'));
    for (let i = 0; i < 100 && (api.getAppraisalJob as jest.Mock).mock.calls.length < 90; i++) await sleep(50);
    expect(api.getAppraisalJob).toHaveBeenCalledTimes(90);
    expect(await screen.findByText('Appraisal failed')).toBeTruthy();
  }, 20000);
});

describe('ItemDetailScreen photo management', () => {
  it('sets primary, rotates, and deletes photos with confirmation, handling failures', async () => {
    (api.setPrimaryPhoto as jest.Mock).mockResolvedValue({});
    (api.rotatePhoto as jest.Mock).mockRejectedValueOnce(new Error('bad image')).mockRejectedValueOnce({}).mockResolvedValue({});
    (api.deletePhoto as jest.Mock).mockResolvedValue(undefined);
    await mount();
    expect(screen.getByText('Primary')).toBeTruthy(); // first sorted photo is OBVERSE (primary)
    await fireEvent.press(screen.getByTestId('photo-slide-1'));
    await fireEvent.press(screen.getByTestId('lightbox-close-button'));
    await fireEvent.press(screen.getByTestId('photo-set-primary-btn'));
    await waitFor(() => expect(api.setPrimaryPhoto).toHaveBeenCalledWith('i1', 'p2'));

    await fireEvent.press(screen.getByTestId('photo-rotate-btn'));
    expect(await screen.findByText('bad image')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('photo-rotate-btn'));
    expect(await screen.findByText('Failed to rotate photo.')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('photo-rotate-btn'));
    await waitFor(() => expect(api.rotatePhoto).toHaveBeenLastCalledWith('i1', 'p2', 90));

    await fireEvent.press(screen.getByTestId('photo-delete-btn'));
    await alertButtons().find((b) => b.text === 'Delete').onPress();
    await waitFor(() => expect(api.deletePhoto).toHaveBeenCalled());
  });

  it('selects new-photo labels and uploads from the library', async () => {
    (api.uploadPhoto as jest.Mock).mockResolvedValue({});
    await mount({ ...baseItem, photos: [] });
    await fireEvent.press(screen.getByTestId('new-photo-label-REVERSE'));
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    await waitFor(() => expect(api.uploadPhoto).toHaveBeenCalledTimes(1));
    expect(api.uploadPhoto).toHaveBeenCalledWith('i1', 'file:///picked_photo_1.jpg_manipulated.jpg', 'REVERSE', true);
  });

  it('handles permission denial, cancel, and picker/upload failures', async () => {
    (ImagePicker.requestMediaLibraryPermissionsAsync as jest.Mock).mockResolvedValueOnce({ granted: false });
    await mount();
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    expect(await screen.findByText('Photo library permission is needed to add photos.')).toBeTruthy();

    (ImagePicker.launchImageLibraryAsync as jest.Mock).mockResolvedValueOnce({ canceled: true });
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    (ImagePicker.launchImageLibraryAsync as jest.Mock).mockResolvedValueOnce({ canceled: false, assets: [] });
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    expect(api.uploadPhoto).not.toHaveBeenCalled();

    (api.uploadPhoto as jest.Mock).mockRejectedValueOnce(new Error('too large'));
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    expect(await screen.findByText('too large')).toBeTruthy();
    (api.uploadPhoto as jest.Mock).mockRejectedValueOnce({});
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    expect(await screen.findByText('Failed to upload photo.')).toBeTruthy();

    (ImagePicker.requestMediaLibraryPermissionsAsync as jest.Mock).mockRejectedValueOnce(new Error('no library'));
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    expect(await screen.findByText('no library')).toBeTruthy();
    (ImagePicker.requestMediaLibraryPermissionsAsync as jest.Mock).mockRejectedValueOnce({});
    await fireEvent.press(screen.getByTestId('photo-add-btn'));
    expect(await screen.findByText('Could not open photo library.')).toBeTruthy();
  });

  it('crops a photo: applies, cancels, and replaces in-place without duplicates', async () => {
    (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'p1' });
    await mount();
    await fireEvent.press(screen.getByTestId('photo-crop-btn'));
    expect(screen.getByTestId('crop-uri')).toHaveTextContent('https://x.test/a.jpg');
    await fireEvent.press(screen.getByTestId('crop-cancel'));
    expect(screen.queryByTestId('crop-modal')).toBeNull();

    await fireEvent.press(screen.getByTestId('photo-crop-btn'));
    await fireEvent.press(screen.getByTestId('crop-apply'));
    await waitFor(() =>
      expect(api.uploadPhoto).toHaveBeenCalledWith(
        'i1',
        'file:///cropped.jpg',
        'OBVERSE',
        true,
        undefined,
        false,
        { autoCrop: false, replacePhotoId: 'p1' }
      )
    );
    expect(api.deletePhoto).not.toHaveBeenCalled();

    // Legacy backend fallback: if server created a new photo id, delete the superseded original.
    (api.uploadPhoto as jest.Mock).mockResolvedValueOnce({ id: 'p_new' });
    (api.deletePhoto as jest.Mock).mockResolvedValueOnce(undefined);
    await fireEvent.press(screen.getByTestId('photo-crop-btn'));
    await fireEvent.press(screen.getByTestId('crop-apply'));
    await waitFor(() => expect(api.deletePhoto).toHaveBeenCalledWith('i1', 'p1'));
  });
});
