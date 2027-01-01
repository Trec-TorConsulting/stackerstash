import React from 'react';
import { render, screen, waitFor, fireEvent, cleanup, act } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { VaultHomeScreen } from '../screens/vault/VaultHomeScreen';
import { api } from '../services/api';

let mockRole = 'OWNER';
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ currentWorkspace: { id: 'ws_1', name: 'Stash One', role: mockRole } }),
}));
jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: { getItemsPage: jest.fn(), getItems: jest.fn(), getContainers: jest.fn(), createItem: jest.fn() },
}));

let mockFilterProps: any;
jest.mock('../screens/vault/FilterModal', () => ({
  FilterModal: (p: any) => {
    mockFilterProps = p;
    return null;
  },
}));
jest.mock('../screens/vault/VaultManagementModal', () => ({
  VaultManagementModal: (p: any) => {
    const { Text } = require('react-native');
    return p.visible ? require('react').createElement(Text, { testID: 'vault-modal', onPress: p.onClose }, 'vault modal') : null;
  },
}));
let mockFormProps: any;
jest.mock('../screens/vault/ItemFormModal', () => ({
  ItemFormModal: (p: any) => {
    mockFormProps = p;
    return null;
  },
}));

const nav = { navigate: jest.fn() };
const mk = (over: any) => ({ id: over.id, title: over.id, category: 'COIN', ...over });
const page = (items: any[], extra: any = {}) => ({ items, total: items.length, page: 1, page_size: 40, has_next: false, ...extra });

const mount = async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><VaultHomeScreen navigation={nav} /></QueryClientProvider>);
};
const applyFilters = async (f: any) => {
  await act(async () => mockFilterProps.onApply({ category: '', metalType: '', gradedStatus: 'all', gradingService: '', minYear: '', maxYear: '', sortBy: '-created_at', ...f }));
};
const visibleOrder = () => screen.getAllByRole('button').map((b) => b.props.accessibilityLabel as string).filter((l) => l?.includes(', value') || /^item_/.test(l || ''));

const items = [
  mk({ id: 'a_gold', title: 'Gold Eagle', category: 'SLAB', metal_type: 'GOLD', year: '1999', is_graded: true, grading_service: 'PCGS', cert_number: '1', market_value: '2000', primary_thumbnail_url: 'https://x.test/t.jpg', estimated_grade: 'MS-69' }),
  mk({ id: 'b_silver', title: 'Silver Round', metal_type: 'SILVER', year: 2010, market_value: '30', category: 'ROUND', grade: 'F12' }),
  mk({ id: 'c_paper', name: 'Note', category: 'PAPER', year: null, total_market_value: 5, photos: [{ thumbnail_url: 'https://x.test/p.jpg' }], metal_type: '' }),
  mk({ id: 'd_old', title: 'Old Coin', year: '1850s', metal_type: 'SILVER', is_graded: true, grading_service: 'NGC', market_value: '$1' }),
];

beforeEach(() => {
  mockRole = 'OWNER';
  jest.clearAllMocks();
  mockFormProps = undefined;
  (api.getItemsPage as jest.Mock).mockReset();
  (api.getItemsPage as jest.Mock).mockResolvedValue(page(items));
  (api.getContainers as jest.Mock).mockResolvedValue([]);
});
afterEach(async () => { await cleanup(); });

describe('VaultHomeScreen', () => {
  it('lists items with badges, values, and navigates to details', async () => {
    await mount();
    expect(await screen.findByText('Gold Eagle')).toBeTruthy();
    expect(screen.getByText('$2000')).toBeTruthy();
    expect(screen.getByText('$30')).toBeTruthy();
    expect(screen.getByText('$1')).toBeTruthy();
    expect(screen.getByText('$5')).toBeTruthy();
    expect(screen.getByText('MS-69')).toBeTruthy();
    expect(screen.getByText('F12')).toBeTruthy();
    expect(screen.getByText('PCGS')).toBeTruthy();
    expect(screen.getByText('Note')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Gold Eagle, 1999, value $2000'));
    expect(nav.navigate).toHaveBeenCalledWith('ItemDetail', { id: 'a_gold' });
    await fireEvent.press(screen.getByLabelText('Switch vault, current vault Stash One'));
    expect(screen.getByTestId('vault-modal')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('vault-modal'));
    expect(screen.queryByTestId('vault-modal')).toBeNull();
    await fireEvent.press(screen.getByTestId('containers-btn'));
    expect(nav.navigate).toHaveBeenCalledWith('Containers');
    await fireEvent.press(screen.getByTestId('import-csv-btn'));
    expect(nav.navigate).toHaveBeenCalledWith('ImportCsv');
  });

  it('shows fine weight on a metal item in the vault list', async () => {
    (api.getItemsPage as jest.Mock).mockResolvedValue(
      page([
        mk({
          id: 'weighed',
          title: 'Weighed Silver',
          metal_type: 'SILVER',
          weight_value: '1',
          weight_unit: 'OZ_T',
          fine_troy_oz: '0.999',
          market_value: '30',
        }),
      ]),
    );
    await mount();
    expect(await screen.findByTestId('vault-item-weight')).toHaveTextContent(/1 ozt/);
    expect(screen.getByTestId('vault-item-weight')).toHaveTextContent(/0\.999 ozt fine/);
  });

  it('debounces search and filters by category pill, sending both to the API', async () => {
    await mount();
    await screen.findByText('Gold Eagle');
    await fireEvent.changeText(screen.getByLabelText('Search items'), '  eagle ');
    await waitFor(() => expect(api.getItemsPage).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'eagle', category: '' }), expect.anything()));
    await fireEvent.press(screen.getByLabelText('Filter by Paper'));
    await waitFor(() => expect(api.getItemsPage).toHaveBeenLastCalledWith(expect.objectContaining({ category: 'PAPER', q: 'eagle' }), expect.anything()));
  });

  it('applies faceted filters client-side and counts them on the filter button', async () => {
    await mount();
    await screen.findByText('Gold Eagle');
    await applyFilters({ metalType: 'SILVER' });
    expect(screen.queryByText('Gold Eagle')).toBeNull();
    expect(screen.getByText('Silver Round')).toBeTruthy();
    expect(screen.getByLabelText('Filters, 1 active')).toBeTruthy();

    await applyFilters({ gradedStatus: 'graded' });
    expect(screen.getAllByText(/Gold Eagle|Old Coin/).length).toBe(2); // only SLAB items are graded
    expect(screen.queryByText('Silver Round')).toBeNull();
    expect(screen.queryByText('Note')).toBeNull();

    await applyFilters({ gradedStatus: 'raw' });
    expect(screen.getByText('Note')).toBeTruthy();
    expect(screen.getByText('Silver Round')).toBeTruthy();
    expect(screen.queryByText('Old Coin')).toBeNull();

    await applyFilters({ gradingService: 'ngc' });
    expect(screen.getByText('Old Coin')).toBeTruthy();
    expect(screen.queryByText('Gold Eagle')).toBeNull();

    await applyFilters({ minYear: '2000' });
    expect(screen.getByText('Silver Round')).toBeTruthy(); // 2010
    expect(screen.getByText('Note')).toBeTruthy(); // no year → kept
    expect(screen.queryByText('Gold Eagle')).toBeNull(); // 1999
    expect(screen.queryByText('Old Coin')).toBeNull(); // 1850

    await applyFilters({ maxYear: '1900' });
    expect(screen.getByText('Old Coin')).toBeTruthy(); // 1850s → 1850
    expect(screen.queryByText('Silver Round')).toBeNull();

    await applyFilters({ minYear: 'abc', maxYear: 'zzz' });
    expect(screen.getByText('Gold Eagle')).toBeTruthy();

    await applyFilters({ category: 'PAPER' });
    expect(await screen.findByText('Note')).toBeTruthy();
    expect(screen.queryByText('Gold Eagle')).toBeNull();

    await act(async () => mockFilterProps.onReset());
    expect(await screen.findByText('Gold Eagle')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Filters'));
  });

  it('sorts by value and title', async () => {
    await mount();
    await screen.findByText('Gold Eagle');
    const names = () => screen.getAllByText(/^(Gold Eagle|Silver Round|Note|Old Coin)$/).map((n) => n.props.children);
    await applyFilters({ sortBy: '-market_value_total' });
    expect(names()).toEqual(['Gold Eagle', 'Silver Round', 'Note', 'Old Coin']);
    await applyFilters({ sortBy: 'market_value_total' });
    expect(names()).toEqual(['Old Coin', 'Note', 'Silver Round', 'Gold Eagle']);
    await applyFilters({ sortBy: 'title' });
    expect(names()).toEqual(['Note', 'Gold Eagle', 'Old Coin', 'Silver Round']); // Note sorts by its title field
  });

  it('shows empty states for search, editors, and viewers', async () => {
    (api.getItemsPage as jest.Mock).mockResolvedValue(page([]));
    await mount();
    expect(await screen.findByText(/Use the Scan tab below/)).toBeTruthy();
    await applyFilters({ metalType: 'GOLD' });
    expect(screen.getByText('No items match your active search or filters.')).toBeTruthy();
    await cleanup();
    mockFormProps = undefined;

    mockRole = 'VIEWER';
    await mount();
    expect(await screen.findByText(/This vault is empty/)).toBeTruthy();
    expect(screen.queryByTestId('add-item-btn')).toBeNull();
    expect(mockFormProps).toBeUndefined();
  });

  it('shows load errors with retry', async () => {
    (api.getItemsPage as jest.Mock).mockRejectedValueOnce(new Error('server down')).mockRejectedValueOnce('weird');
    await mount();
    expect(await screen.findByText('server down')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('vault-retry-btn'));
    expect(await screen.findByText('Please check your connection and try again.')).toBeTruthy();
    (api.getItemsPage as jest.Mock).mockResolvedValue(page(items));
    await fireEvent.press(screen.getByTestId('vault-retry-btn'));
    expect(await screen.findByText('Gold Eagle')).toBeTruthy();
  });

  it('falls back to getItems when getItemsPage is unavailable', async () => {
    const original = (api as any).getItemsPage;
    (api as any).getItemsPage = undefined;
    (api.getItems as jest.Mock).mockResolvedValue(items);
    await mount();
    expect(await screen.findByText('Gold Eagle')).toBeTruthy();
    expect(api.getItems).toHaveBeenCalled();
    (api as any).getItemsPage = original;
  });

  it('loads additional pages when the end is reached', async () => {
    (api.getItemsPage as jest.Mock)
      .mockResolvedValueOnce(page([mk({ id: 'p1', title: 'Page One' })], { has_next: true, page: 1 }))
      .mockResolvedValueOnce(page([mk({ id: 'p2', title: 'Page Two' })], { page: 2 }));
    await mount();
    await screen.findByText('Page One');
    const list = screen.getByTestId('vault-items-list');
    await act(async () => list.props.onEndReached());
    expect(await screen.findByText('Page Two')).toBeTruthy();
    await act(async () => list.props.onEndReached()); // no next page: no-op
    expect(api.getItemsPage).toHaveBeenCalledTimes(2);
  });

  it('creates items via the form and opens the new item', async () => {
    (api.createItem as jest.Mock).mockRejectedValueOnce(new Error('bad data')).mockRejectedValueOnce({}).mockResolvedValueOnce({ id: 'new1' }).mockResolvedValueOnce({});
    await mount();
    await screen.findByText('Gold Eagle');
    await fireEvent.press(screen.getByTestId('add-item-btn'));
    expect(mockFormProps.visible).toBe(true);
    await act(async () => mockFormProps.onSubmit({ title: 'X' }));
    await waitFor(() => expect(mockFormProps.errorMessage).toBe('bad data'));
    await act(async () => mockFormProps.onSubmit({ title: 'X' }));
    await waitFor(() => expect(mockFormProps.errorMessage).toBe('Failed to create item.'));
    await act(async () => mockFormProps.onSubmit({ title: 'X' }));
    await waitFor(() => expect(nav.navigate).toHaveBeenCalledWith('ItemDetail', { id: 'new1' }));
    await waitFor(() => expect(mockFormProps.visible).toBe(false));
    await act(async () => mockFormProps.onSubmit({ title: 'Y' }));
    await waitFor(() => expect(api.createItem).toHaveBeenCalledTimes(4));
    await act(async () => mockFormProps.onClose());
  });
});
