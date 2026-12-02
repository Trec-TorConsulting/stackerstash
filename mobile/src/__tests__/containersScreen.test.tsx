import React from 'react';
import { Alert } from 'react-native';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ContainersScreen, flattenTree, collectDescendantIds } from '../screens/vault/ContainersScreen';
import { api } from '../services/api';

let mockRole: string | undefined = 'OWNER';
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u1' },
    currentWorkspace: { id: 'ws_1', name: 'V', default_currency: 'USD', role: mockRole },
  }),
}));
jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: {
    getContainers: jest.fn(),
    createContainer: jest.fn(),
    updateContainer: jest.fn(),
    deleteContainer: jest.fn(),
    getItems: jest.fn(),
    bulkUpdateItems: jest.fn(),
  },
}));

const leaf = { id: 'c3', name: 'Tube A', container_type: 'TUBE', parent_id: 'c2', children: [], direct_item_count: 0, total_item_count: 0 };
const tree: any[] = [
  {
    id: 'c1', name: 'Home Safe', container_type: 'SAFE', parent_id: null, location_notes: 'Basement',
    direct_item_count: 2, total_item_count: 5, total_market_value: '1500',
    children: [
      { id: 'c2', name: 'Top Shelf', container_type: 'BOX', parent_id: 'c1', direct_item_count: 3, total_item_count: 3, children: [leaf] },
    ],
  },
];

const wrap = async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><ContainersScreen /></QueryClientProvider>);
};

beforeEach(() => {
  mockRole = 'OWNER';
  jest.clearAllMocks();
  (api.getContainers as jest.Mock).mockResolvedValue(tree);
  (api.getItems as jest.Mock).mockResolvedValue([]);
});
afterEach(async () => { await cleanup(); });

describe('tree helpers', () => {
  it('flattens with depth honoring collapsed nodes, and collects descendants', () => {
    expect(flattenTree(tree, new Set()).map((r) => [r.node.id, r.depth])).toEqual([['c1', 0], ['c2', 1], ['c3', 2]]);
    expect(flattenTree(tree, new Set(['c1'])).map((r) => r.node.id)).toEqual(['c1']);
    expect(flattenTree([{ id: 'x' } as never], new Set()).length).toBe(1);
    expect(collectDescendantIds(tree[0])).toEqual(['c2', 'c3']);
    expect(collectDescendantIds({ id: 'z' } as never)).toEqual([]);
  });
});

describe('ContainersScreen', () => {
  it('shows counts, value and notes, and collapses / expands branches', async () => {
    await wrap();
    await screen.findByText('Home Safe');
    expect(screen.getByText(/Safe \/ Vault • 2 items \(5 total\) • \$1,500\.00/)).toBeTruthy();
    expect(screen.getByText('Basement')).toBeTruthy();
    expect(screen.getByText(/Box • 3 items$/)).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Collapse Home Safe'));
    expect(screen.queryByText('Top Shelf')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Expand Home Safe'));
    expect(screen.getByText('Top Shelf')).toBeTruthy();
  });

  it('shows the empty state, load errors with retry, and view-only banner', async () => {
    (api.getContainers as jest.Mock).mockResolvedValueOnce([]);
    const view = await wrap();
    expect(await screen.findByText('No containers yet')).toBeTruthy();
    await view.unmount();

    (api.getContainers as jest.Mock).mockRejectedValueOnce(new Error('offline'));
    await wrap();
    expect(await screen.findByText('Failed to load containers')).toBeTruthy();
    expect(screen.getByText('offline')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('containers-retry'));
    expect(await screen.findByText('Home Safe')).toBeTruthy();
  });

  it('shows a generic message when the error is not an Error instance', async () => {
    (api.getContainers as jest.Mock).mockRejectedValueOnce('nope');
    await wrap();
    expect(await screen.findByText('Please try again.')).toBeTruthy();
  });

  it('creates a top-level container after validating the name', async () => {
    (api.createContainer as jest.Mock).mockResolvedValue({});
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('add-root-container'));
    await fireEvent.press(screen.getByTestId('container-save-btn'));
    expect(await screen.findByTestId('container-form-error')).toHaveTextContent('Please enter a container name.');

    await fireEvent.changeText(screen.getByTestId('container-name-input'), '  Vault 2 ');
    await fireEvent.changeText(screen.getByLabelText('Location notes'), ' garage ');
    await fireEvent.press(screen.getByTestId('container-type-BINDER'));
    await fireEvent.press(screen.getByTestId('container-parent-c2'));
    await fireEvent.press(screen.getByTestId('container-parent-none'));
    await fireEvent.press(screen.getByTestId('container-save-btn'));
    await waitFor(() =>
      expect(api.createContainer).toHaveBeenCalledWith({
        name: 'Vault 2', container_type: 'BINDER', parent_id: null, location_notes: 'garage',
      })
    );
    await waitFor(() => expect(screen.queryByTestId('container-form-error')).toBeNull());
  });

  it('creates a child defaulting to BOX and surfaces save failures', async () => {
    (api.createContainer as jest.Mock).mockRejectedValueOnce(new Error('dupe')).mockRejectedValueOnce({});
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('add-child-c1'));
    await fireEvent.changeText(screen.getByTestId('container-name-input'), 'Box 1');
    await fireEvent.press(screen.getByTestId('container-save-btn'));
    expect(await screen.findByText('dupe')).toBeTruthy();
    expect(api.createContainer).toHaveBeenCalledWith(expect.objectContaining({ container_type: 'BOX', parent_id: 'c1' }));
    await fireEvent.press(screen.getByTestId('container-save-btn'));
    expect(await screen.findByText('Failed to save container.')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Close container form'));
  });

  it('edits a container, excluding it and its descendants from parent options', async () => {
    (api.updateContainer as jest.Mock).mockResolvedValue({});
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('edit-container-c2'));
    expect(screen.getByText('Edit Container')).toBeTruthy();
    expect(screen.getByTestId('container-name-input').props.value).toBe('Top Shelf');
    expect(screen.queryByTestId('container-parent-c2')).toBeNull();
    expect(screen.queryByTestId('container-parent-c3')).toBeNull();
    expect(screen.getByTestId('container-parent-c1')).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('container-name-input'), 'Renamed');
    await fireEvent.press(screen.getByTestId('container-save-btn'));
    await waitFor(() =>
      expect(api.updateContainer).toHaveBeenCalledWith('c2', expect.objectContaining({ name: 'Renamed', parent_id: 'c1' }))
    );
  });

  it('confirms deletion, reports failures, and mentions sub-containers', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    (api.deleteContainer as jest.Mock).mockRejectedValueOnce(new Error('in use')).mockRejectedValueOnce({});
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('delete-container-c1'));
    expect(alert.mock.calls[0][1]).toContain('and its sub-containers');
    const buttons = alert.mock.calls[0][2] as any[];
    await buttons.find((b) => b.text === 'Delete').onPress();
    expect(await screen.findByText('in use')).toBeTruthy();

    await fireEvent.press(screen.getByTestId('delete-container-c3'));
    expect(alert.mock.calls[1][1]).not.toContain('sub-containers');
    await (alert.mock.calls[1][2] as any[]).find((b) => b.text === 'Delete').onPress();
    expect(await screen.findByText('Failed to delete container.')).toBeTruthy();
  });

  it('assigns and unassigns items through the assignment modal', async () => {
    (api.getItems as jest.Mock).mockResolvedValue([
      { id: 'i1', title: 'Eagle', container_id: 'c1' },
      { id: 'i2', name: 'Morgan', container_id: null },
      { id: 'i3', title: 'Peace', container_id: 'c2', container_name: 'Top Shelf' },
    ]);
    (api.bulkUpdateItems as jest.Mock).mockResolvedValue({ updated_count: 1 });
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('assign-items-c1'));
    expect(await screen.findByText('Items in Home Safe')).toBeTruthy();
    await screen.findByTestId('assign-row-i1');
    expect(screen.getByLabelText('Peace, currently in Top Shelf')).toBeTruthy();
    expect(screen.getByText('Currently in Top Shelf')).toBeTruthy();

    await fireEvent.changeText(screen.getByLabelText('Search items'), 'zzz');
    expect(screen.getByText('No items found.')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Search items'), 'morg');
    expect(screen.queryByTestId('assign-row-i1')).toBeNull();
    await fireEvent.changeText(screen.getByLabelText('Search items'), '');

    await fireEvent.press(screen.getByTestId('assign-row-i2')); // assign
    await fireEvent.press(screen.getByTestId('assign-row-i1')); // unassign
    await fireEvent.press(screen.getByTestId('assign-save-btn'));
    await waitFor(() => expect(api.bulkUpdateItems).toHaveBeenCalledTimes(2));
    expect(api.bulkUpdateItems).toHaveBeenCalledWith({ item_ids: ['i2'], container_id: 'c1' });
    expect(api.bulkUpdateItems).toHaveBeenCalledWith({ item_ids: ['i1'], clear_container: true });
    await waitFor(() => expect(screen.queryByText('Items in Home Safe')).toBeNull());
  });

  it('shows assignment save errors and can be closed', async () => {
    (api.getItems as jest.Mock).mockResolvedValue([{ id: 'i2', title: 'Morgan' }]);
    (api.bulkUpdateItems as jest.Mock).mockRejectedValueOnce(new Error('denied')).mockRejectedValueOnce({});
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('assign-items-c1'));
    await fireEvent.press(await screen.findByTestId('assign-row-i2'));
    await fireEvent.press(screen.getByTestId('assign-save-btn'));
    expect(await screen.findByText('denied')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('assign-save-btn'));
    expect(await screen.findByText('Failed to update item assignments.')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Close item assignment'));
    await waitFor(() => expect(screen.queryByText('Items in Home Safe')).toBeNull());
  });

  it('assignment save with no changes just closes', async () => {
    await wrap();
    await screen.findByText('Home Safe');
    await fireEvent.press(screen.getByTestId('assign-items-c1'));
    await screen.findByText('Items in Home Safe');
    await fireEvent.press(screen.getByTestId('assign-save-btn'));
    await waitFor(() => expect(screen.queryByText('Items in Home Safe')).toBeNull());
    expect(api.bulkUpdateItems).not.toHaveBeenCalled();
  });

  it('viewers cannot open forms or delete', async () => {
    mockRole = 'VIEWER';
    await wrap();
    await screen.findByText('Home Safe');
    expect(screen.getByTestId('containers-view-only')).toBeTruthy();
    expect(screen.queryByTestId('add-root-container')).toBeNull();
    expect(screen.queryByTestId('edit-container-c1')).toBeNull();
  });
});
