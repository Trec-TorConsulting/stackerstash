import React from 'react';
import { Alert, Image, TouchableOpacity } from 'react-native';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react-native';
import { NavigationContainer } from '@react-navigation/native';
import { ScanReviewScreen } from '../screens/scan/ScanReviewScreen';
import { CaptureScreen } from '../screens/scan/CaptureScreen';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { manipulateAsync } from 'expo-image-manipulator';
import * as ImagePicker from 'expo-image-picker';
import { enqueueScan } from '../services/offlineQueue';
import { isDeviceOffline } from '../hooks/useNetworkStatus';

jest.mock('../services/api');

// Identity mock so ScanReview save/identify tests keep stable URIs; Capture still
// navigates without awaiting normalize. Real normalizeImage is covered below via requireActual.
jest.mock('../scan/normalizeImage', () => ({
  normalizeImage: jest.fn(async (uri: string) => uri),
}));

let mockRole: string | undefined = 'OWNER';
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'user_1', email: 'collector@example.com' },
    currentWorkspace: mockRole ? { id: 'ws_1', name: 'Vault', role: mockRole } : null,
    workspaces: [],
  }),
}));

jest.mock('../services/offlineQueue', () => ({
  enqueueScan: jest.fn(async () => ({ id: 'scan_1' })),
}));

jest.mock('../hooks/useNetworkStatus', () => ({
  isDeviceOffline: jest.fn(async () => false),
  useNetworkStatus: () => ({ isOffline: false }),
  useOfflineQueueCount: () => 0,
}));
jest.mock('expo-haptics', () => ({
  impactAsync: jest.fn(),
  notificationAsync: jest.fn(),
  ImpactFeedbackStyle: { Medium: 'medium', Light: 'light' },
  NotificationFeedbackType: { Success: 'success', Warning: 'warning' },
}));

describe('Scan Section Tests', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
    mockRole = 'OWNER';
    (isDeviceOffline as jest.Mock).mockResolvedValue(false);
    (api.appraiseItem as jest.Mock)?.mockResolvedValue({ id: 'job_123', status: 'PENDING' });
    // Auto-identify on mount must not leak category/shape hints between tests
    (api.identifyImages as jest.Mock)?.mockResolvedValue({ confidence: 0, candidates: [] });
  });

  const mockNavigation = {
    navigate: jest.fn(),
    goBack: jest.fn(),
    reset: jest.fn(),
    popToTop: jest.fn(),
  };

  const defaultProps = {
    route: {
      params: {
        captures: {
          obverseUri: 'file:///path/obverse.jpg',
          reverseUri: 'file:///path/reverse.jpg',
        },
        shapeMode: 'coin' as const,
      },
    },
    navigation: mockNavigation,
  };

  describe('ScanReviewScreen', () => {
    it('seeds CARD category from auto-derived card shapeMode', async () => {
      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen
            {...defaultProps}
            route={{
              params: {
                ...defaultProps.route.params,
                shapeMode: 'card' as const,
              },
            }}
          />
        </QueryClientProvider>
      );

      await waitFor(() => {
        const cardPill = screen.getByLabelText('Category CARD');
        expect(cardPill.props.accessibilityState?.selected).toBe(true);
      });
    });

    it('renders captured photo labels and allows submitting with metadata', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_new_123', name: '1921 Morgan' });
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });
      (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'job_123', status: 'PENDING' });

      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(
        () => {
          expect(screen.getByText('Front (Obverse)')).toBeTruthy();
          expect(screen.getByText('Back (Reverse)')).toBeTruthy();
        },
        { timeout: 5000 }
      );

      const nameInput = screen.getByTestId('item-name-input');
      await act(async () => {
        fireEvent.changeText(nameInput, '1921 Morgan Silver Dollar');
      });

      const saveButton = screen.getByTestId('save-to-vault-btn');
      await act(async () => {
        fireEvent.press(saveButton);
      });

      await waitFor(() => {
        expect(api.createItem).toHaveBeenCalledWith(
          expect.objectContaining({
            title: '1921 Morgan Silver Dollar',
            name: '1921 Morgan Silver Dollar',
            category: 'COIN',
            intake_source: 'CAMERA',
            auto_appraise: false,
          })
        );
        expect(api.uploadPhoto).toHaveBeenCalledWith(
          'item_new_123',
          'file:///path/obverse.jpg',
          'OBVERSE',
          true,
          'coin',
          true
        );
        expect(api.uploadPhoto).toHaveBeenCalledWith(
          'item_new_123',
          'file:///path/reverse.jpg',
          'REVERSE',
          false,
          'coin',
          true
        );
        expect(api.appraiseItem).toHaveBeenCalledWith('item_new_123');
      });
    });

    it('supports 90-degree clockwise image rotation', async () => {
      render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId('rotate-obverse-btn')).toBeTruthy();
      });

      const rotateBtn = screen.getByTestId('rotate-obverse-btn');
      await act(async () => {
        fireEvent.press(rotateBtn);
      });

      expect(manipulateAsync).toHaveBeenCalledWith(
        'file:///path/obverse.jpg',
        [{ rotate: 90 }],
        expect.objectContaining({ compress: 0.92 })
      );
    });

    it('supports swapping front and back photos', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_swapped_1', name: 'Swapped Coin' });
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });

      render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId('swap-photos-btn')).toBeTruthy();
      });

      const swapBtn = screen.getByTestId('swap-photos-btn');
      await act(async () => {
        fireEvent.press(swapBtn);
      });

      const nameInput = screen.getByTestId('item-name-input');
      await act(async () => {
        fireEvent.changeText(nameInput, 'Swapped Coin');
      });

      const saveButton = screen.getByTestId('save-to-vault-btn');
      await act(async () => {
        fireEvent.press(saveButton);
      });

      await waitFor(() => {
        expect(api.uploadPhoto).toHaveBeenCalledWith(
          'item_swapped_1',
          'file:///path/reverse.jpg',
          'OBVERSE',
          true,
          'coin',
          true
        );
      });
    });

    it('populates metadata from AI smart identification and displays alternative matches', async () => {
      (api.identifyImages as jest.Mock).mockResolvedValue({
        confidence: 0.95,
        candidates: [
          {
            name: '1 Utah Goldback',
            category: 'CURRENCY',
            year: 2024,
            denomination: '1 Goldback',
            confidence: 0.95,
          },
          {
            name: '5 Utah Goldback',
            category: 'CURRENCY',
            year: 2024,
            denomination: '5 Goldback',
            confidence: 0.85,
          },
        ],
      });

      render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId('ai-identify-btn')).toBeTruthy();
      });

      const aiButton = screen.getByTestId('ai-identify-btn');
      await act(async () => {
        fireEvent.press(aiButton);
      });

      await waitFor(() => {
        expect(api.identifyImages).toHaveBeenCalled();
        expect(screen.getByDisplayValue('1 Utah Goldback')).toBeTruthy();
        expect(screen.getByTestId('ai-candidates-list')).toBeTruthy();
        expect(screen.getByText('Alternative AI Matches')).toBeTruthy();
      });

      // Tapping the alternative candidate
      const secondCandidate = screen.getByTestId('candidate-option-1');
      await act(async () => {
        fireEvent.press(secondCandidate);
      });

      expect(screen.getByDisplayValue('5 Utah Goldback')).toBeTruthy();
    });

    it('toggles contextual slab details and saves grading information', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_slab_1', name: 'PCGS MS65 Morgan' });
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });

      render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId('toggle-slab-section-btn')).toBeTruthy();
      });

      // Toggle slab section open
      const toggleSlabBtn = screen.getByTestId('toggle-slab-section-btn');
      await act(async () => {
        fireEvent.press(toggleSlabBtn);
      });

      await waitFor(() => {
        expect(screen.getByTestId('slab-fields-container')).toBeTruthy();
      });

      // Choose NGC
      const ngcPill = screen.getByTestId('grading-service-NGC');
      await act(async () => {
        fireEvent.press(ngcPill);
      });

      // Enter Grade and Cert Number
      const gradeInput = screen.getByTestId('grade-input');
      const certInput = screen.getByTestId('cert-number-input');
      await act(async () => {
        fireEvent.changeText(gradeInput, 'MS 67+');
        fireEvent.changeText(certInput, '987654321');
      });

      // Enter name and save
      const nameInput = screen.getByTestId('item-name-input');
      await act(async () => {
        fireEvent.changeText(nameInput, '1881-S Morgan Dollar');
      });

      const saveButton = screen.getByTestId('save-to-vault-btn');
      await act(async () => {
        fireEvent.press(saveButton);
      });

      await waitFor(() => {
        expect(api.createItem).toHaveBeenCalledWith(
          expect.objectContaining({
            title: '1881-S Morgan Dollar',
            grading_service: 'NGC',
            grade: 'MS 67+',
            cert_number: '987654321',
          })
        );
        expect(api.uploadPhoto).toHaveBeenCalledWith(
          'item_slab_1',
          'file:///path/obverse.jpg',
          'OBVERSE',
          true,
          'slab',
          true
        );
      });
    });

    it('handles photo upload failure with resilient retry state machine', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_resilient_123', name: '1921 Morgan' });
      // First attempt: createItem succeeds, uploadPhoto fails
      (api.uploadPhoto as jest.Mock).mockRejectedValueOnce(new Error('Network connection lost'));

      render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId('item-name-input')).toBeTruthy();
      });

      const nameInput = screen.getByTestId('item-name-input');
      await act(async () => {
        fireEvent.changeText(nameInput, '1921 Morgan Silver Dollar');
      });

      const saveButton = screen.getByTestId('save-to-vault-btn');
      await act(async () => {
        fireEvent.press(saveButton);
      });

      await waitFor(() => {
        expect(screen.getByTestId('upload-retry-banner')).toBeTruthy();
        expect(screen.getByText('Retry Photo Upload')).toBeTruthy();
      });

      // Second attempt: user taps Retry Photo Upload. api.createItem should NOT be called again!
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_retry_success', is_primary: true });

      const retryButton = screen.getByTestId('save-to-vault-btn');
      await act(async () => {
        fireEvent.press(retryButton);
      });

      await waitFor(() => {
        expect(api.createItem).toHaveBeenCalledTimes(1);
        expect(api.uploadPhoto).toHaveBeenCalledWith(
          'item_resilient_123',
          'file:///path/obverse.jpg',
          'OBVERSE',
          true,
          'coin',
          true
        );
      });
    });

    it('returns to Capture camera after save success via Scan Next', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_next_scan', name: '1921 Morgan' });
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });
      (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'job_123', status: 'PENDING' });

      const alertSpy = jest.spyOn(Alert, 'alert').mockImplementation(() => {});

      render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByTestId('item-name-input')).toBeTruthy();
      });

      const nameInput = screen.getByTestId('item-name-input');
      await act(async () => {
        fireEvent.changeText(nameInput, '1921 Morgan Silver Dollar');
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('save-to-vault-btn'));
      });

      await waitFor(() => {
        expect(alertSpy).toHaveBeenCalledWith(
          'Success',
          'Item successfully cataloged into your vault!',
          expect.arrayContaining([
            expect.objectContaining({ text: 'Scan Next' }),
            expect.objectContaining({ text: 'View in Vault' }),
          ])
        );
      });

      const alertButtons = alertSpy.mock.calls.at(-1)?.[2] as Array<{
        text: string;
        onPress?: () => void;
      }>;
      const scanNext = alertButtons.find((b) => b.text === 'Scan Next');
      expect(scanNext?.onPress).toBeDefined();

      await act(async () => {
        scanNext?.onPress?.();
      });

      expect(mockNavigation.reset).toHaveBeenCalledWith({
        index: 0,
        routes: [
          {
            name: 'Capture',
            params: expect.objectContaining({ resetToken: expect.any(Number) }),
          },
        ],
      });
    });

    it('queues the scan for later when the device is offline', async () => {
      (isDeviceOffline as jest.Mock).mockResolvedValue(true);
      jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);

      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await act(async () => {
        fireEvent.changeText(screen.getByTestId('item-name-input'), 'Offline Eagle');
      });
      await act(async () => {
        fireEvent.press(screen.getByTestId('save-to-vault-btn'));
      });

      await waitFor(() => {
        expect(enqueueScan).toHaveBeenCalledTimes(1);
      });
      const queued = (enqueueScan as jest.Mock).mock.calls[0][0];
      expect(queued.userId).toBe('user_1');
      expect(queued.workspaceId).toBe('ws_1');
      expect(queued.item.name).toBe('Offline Eagle');
      expect(queued.photos).toHaveLength(2);
      expect(api.createItem).not.toHaveBeenCalled();
    });

    it('opens the crop tool for a captured photo', async () => {
      jest
        .spyOn(Image, 'getSize')
        .mockImplementation(((_uri: string, success: (w: number, h: number) => void) =>
          success(1000, 800)) as any);
      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );
      await waitFor(() => {
        expect(screen.getByTestId('crop-obverse-btn')).toBeTruthy();
      });
      await act(async () => {
        fireEvent.press(screen.getByTestId('crop-obverse-btn'));
      });
      await waitFor(() => {
        expect(screen.getByText('Crop front photo')).toBeTruthy();
      });
    });

    it('allows metal type for FLIPPER category and submits silver', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_flip_1', name: 'Flip Silver' });
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });
      (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'job_1', status: 'PENDING' });

      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByLabelText('Category FLIPPER')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByLabelText('Category FLIPPER'));
      });

      await waitFor(() => {
        expect(screen.getByLabelText('Metal SILVER')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByLabelText('Metal SILVER'));
        fireEvent.changeText(screen.getByTestId('item-name-input'), 'DBD 1.6g Silver In Flip');
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('save-to-vault-btn'));
      });

      await waitFor(() => {
        expect(api.createItem).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'DBD 1.6g Silver In Flip',
            category: 'FLIPPER',
            metal_type: 'SILVER',
          })
        );
      });
    });

    it('allows metal type for CARD category and submits gold', async () => {
      (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_card_1', name: 'Metal Card' });
      (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });
      (api.appraiseItem as jest.Mock).mockResolvedValue({ id: 'job_1', status: 'PENDING' });

      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(screen.getByLabelText('Category CARD')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByLabelText('Category CARD'));
      });

      await waitFor(() => {
        expect(screen.getByLabelText('Metal GOLD')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByLabelText('Metal GOLD'));
        fireEvent.changeText(screen.getByTestId('item-name-input'), 'Gold Metal Pokémon Card');
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('save-to-vault-btn'));
      });

      await waitFor(() => {
        expect(api.createItem).toHaveBeenCalledWith(
          expect.objectContaining({
            title: 'Gold Metal Pokémon Card',
            category: 'CARD',
            metal_type: 'GOLD',
          })
        );
      });
    });

    it('fails closed for Viewer role (no save form)', async () => {
      mockRole = 'VIEWER';
      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );
      expect(screen.getByTestId('view-only-notice')).toBeTruthy();
      expect(screen.queryByTestId('save-to-vault-btn')).toBeNull();
    });

    it('fails closed when the workspace role is missing', async () => {
      mockRole = undefined;
      await render(
        <QueryClientProvider client={queryClient}>
          <ScanReviewScreen {...defaultProps} />
        </QueryClientProvider>
      );
      expect(screen.getByTestId('view-only-notice')).toBeTruthy();
    });
  });

  describe('CaptureScreen', () => {
    it('shows the view-only notice instead of the camera for Viewers', async () => {
      mockRole = 'VIEWER';
      await render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );
      expect(screen.getByTestId('view-only-notice')).toBeTruthy();
      expect(screen.queryByTestId('camera-shutter-btn')).toBeNull();
    });
    it('renders viewfinder with hardware zoom controls and updates zoom state', async () => {
      render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByText('STEP 1: FRONT (OBVERSE)')).toBeTruthy();
        expect(screen.getByTestId('zoom-control-bar')).toBeTruthy();
        expect(screen.getByTestId('zoom-btn-1x')).toBeTruthy();
        expect(screen.getByTestId('zoom-btn-2x')).toBeTruthy();
        expect(screen.getByTestId('zoom-btn-3x')).toBeTruthy();
      });

      const zoom2x = screen.getByTestId('zoom-btn-2x');
      await act(async () => {
        fireEvent.press(zoom2x);
      });

      // Reticle present; shape-mode pills fully removed (auto-derived shape)
      expect(screen.getByTestId('camera-guide-brackets')).toBeTruthy();
      expect(screen.queryByText('Coin')).toBeNull();
      expect(screen.queryByText('Note / Goldback')).toBeNull();
      expect(screen.queryByText('Slab')).toBeNull();
      expect(screen.queryByLabelText('Select coin shape mode')).toBeNull();
      expect(screen.queryByLabelText('Select trading card shape mode')).toBeNull();
    });

    it('provides photo library import button and opens media picker', async () => {
      render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByTestId('photo-library-picker-btn')).toBeTruthy();
      });

      const pickerBtn = screen.getByTestId('photo-library-picker-btn');
      await act(async () => {
        fireEvent.press(pickerBtn);
      });

      expect(ImagePicker.launchImageLibraryAsync).toHaveBeenCalledWith(
        expect.objectContaining({
          allowsMultipleSelection: true,
          quality: 0.9,
        })
      );
    });

    it('does not expose Guided autosnap controls in basics camera', async () => {
      render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByTestId('camera-shutter-btn')).toBeTruthy();
      });
      expect(screen.queryByTestId('toggle-autosnap-btn')).toBeNull();
      expect(screen.queryByTestId('subject-overlay')).toBeNull();
    });

    it('normalizeImage uses a single manipulateAsync pass', async () => {
      (manipulateAsync as jest.Mock).mockClear();
      const { normalizeImage: realNormalize } = jest.requireActual('../scan/normalizeImage');
      const out = await realNormalize('file:///big.jpg');
      expect(out).toContain('big.jpg');
      expect(manipulateAsync).toHaveBeenCalledTimes(1);
    });

    it('advances to reverse immediately on shutter without waiting for Guided', async () => {
      render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByTestId('camera-shutter-btn')).toBeTruthy();
        expect(screen.getByText('STEP 1: FRONT (OBVERSE)')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('camera-shutter-btn'));
      });

      await waitFor(() => {
        expect(screen.getByText('STEP 2: BACK (REVERSE)')).toBeTruthy();
      });
      expect(mockNavigation.navigate).not.toHaveBeenCalledWith(
        'ScanReview',
        expect.anything()
      );
    });

    it('seeds ScanReview immediately after reverse capture (does not await normalize)', async () => {
      render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByTestId('camera-shutter-btn')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('camera-shutter-btn'));
      });
      await waitFor(() => {
        expect(screen.getByText('STEP 2: BACK (REVERSE)')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('camera-shutter-btn'));
      });

      // Reverse shutter navigates with raw/best-available URIs; normalize runs on ScanReview.
      await waitFor(() => {
        expect(mockNavigation.navigate).toHaveBeenCalledWith(
          'ScanReview',
          expect.objectContaining({
            shapeMode: 'coin',
            captures: expect.objectContaining({
              obverseUri: expect.any(String),
              reverseUri: expect.any(String),
            }),
          })
        );
      });
    });

    it('manual shutter stays enabled on the basics camera', async () => {
      render(
        <NavigationContainer>
          <CaptureScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByTestId('camera-shutter-btn')).toBeTruthy();
      });
      const shutter = screen.getByTestId('camera-shutter-btn');
      expect(shutter.props.accessibilityState?.disabled ?? shutter.props.disabled).toBeFalsy();
    });

    it('clears mid-capture state when resetToken changes', async () => {
      const ResetHost: React.FC = () => {
        const [resetToken, setResetToken] = React.useState<number | undefined>(undefined);
        return (
          <>
            <CaptureScreen
              navigation={mockNavigation}
              route={{ params: { resetToken } }}
            />
            <TouchableOpacity
              testID="inject-reset-token"
              onPress={() => setResetToken(1700000000001)}
            />
          </>
        );
      };

      render(
        <NavigationContainer>
          <ResetHost />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByText('STEP 1: FRONT (OBVERSE)')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('camera-shutter-btn'));
      });

      await waitFor(() => {
        expect(screen.getByText('STEP 2: BACK (REVERSE)')).toBeTruthy();
      });

      await act(async () => {
        fireEvent.press(screen.getByTestId('inject-reset-token'));
      });

      await waitFor(() => {
        expect(screen.getByText('STEP 1: FRONT (OBVERSE)')).toBeTruthy();
        expect(screen.getByTestId('photo-library-picker-btn')).toBeTruthy();
      });
    });
  });
});
