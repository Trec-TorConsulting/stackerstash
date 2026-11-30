import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react-native';
import { NavigationContainer } from '@react-navigation/native';
import { IntakeReviewScreen } from '../screens/scan/IntakeReviewScreen';
import { GuidedScanScreen } from '../screens/scan/GuidedScanScreen';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

jest.mock('../services/api');
jest.mock('expo-haptics', () => ({
  impactAsync: jest.fn(),
  notificationAsync: jest.fn(),
  ImpactFeedbackStyle: { Medium: 'medium' },
  NotificationFeedbackType: { Success: 'success' },
}));

describe('IntakeReviewScreen', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
  });

  const mockNavigation = {
    navigate: jest.fn(),
    goBack: jest.fn(),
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

  it('renders captured photo labels and allows submitting', async () => {
    (api.createItem as jest.Mock).mockResolvedValue({ id: 'item_new_123', name: '1921 Morgan' });
    (api.uploadPhoto as jest.Mock).mockResolvedValue({ id: 'photo_1', is_primary: true });

    render(
      <QueryClientProvider client={queryClient}>
        <IntakeReviewScreen {...defaultProps} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Front (Obverse)')).toBeTruthy();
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
      expect(api.createItem).toHaveBeenCalled();
      expect(api.uploadPhoto).toHaveBeenCalledWith(
        'item_new_123',
        'file:///path/obverse.jpg',
        'OBVERSE',
        true
      );
    });
  });

  it('populates metadata from AI smart identification', async () => {
    (api.identifyImages as jest.Mock).mockResolvedValue({
      confidence: 0.95,
      candidates: [
        {
          name: '1 Utah Goldback',
          category: 'CURRENCY',
          year: 2024,
          denomination: '1 Goldback',
        },
      ],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <IntakeReviewScreen {...defaultProps} />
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
      expect(screen.getByDisplayValue('2024')).toBeTruthy();
    });
  });

  it('populates metadata from backend candidate format with title', async () => {
    (api.identifyImages as jest.Mock).mockResolvedValue({
      job_id: 'job_456',
      provider_used: 'GEMINI',
      candidate: {
        title: '1921 Morgan Silver Dollar',
        category: 'COIN',
        year: '1921',
        denomination: '$1',
        metal_type: 'SILVER',
        series: 'Morgan Dollars',
        grade: 'MS63',
      },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <IntakeReviewScreen {...defaultProps} />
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
      expect(screen.getByDisplayValue('1921 Morgan Silver Dollar')).toBeTruthy();
      expect(screen.getByDisplayValue('1921')).toBeTruthy();
      expect(screen.getByDisplayValue('$1')).toBeTruthy();
    });
  });

  describe('GuidedScanScreen', () => {
    it('renders viewfinder and controls when camera permission is granted', async () => {
      render(
        <NavigationContainer>
          <GuidedScanScreen navigation={mockNavigation} />
        </NavigationContainer>
      );

      await waitFor(() => {
        expect(screen.getByText('STEP 1: FRONT (OBVERSE)')).toBeTruthy();
        expect(screen.getByText('Coin')).toBeTruthy();
        expect(screen.getByText('Note / Goldback')).toBeTruthy();
        expect(screen.getByText('Slab')).toBeTruthy();
        expect(screen.getByText('Card')).toBeTruthy();
      });
    });
  });
});
