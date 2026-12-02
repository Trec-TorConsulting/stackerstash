import React from 'react';
import { Alert } from 'react-native';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react-native';
import * as DocumentPicker from 'expo-document-picker';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ImportCsvScreen } from '../screens/vault/ImportCsvScreen';
import { api } from '../services/api';

let mockRole = 'OWNER';
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ currentWorkspace: { id: 'ws_1', name: 'V', role: mockRole } }),
}));
jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: { previewCsvImport: jest.fn(), importMappedCsv: jest.fn() },
}));

const preview = (over: any = {}) => ({
  detected_preset: 'numista',
  headers: ['Name', 'Yr', 'Notes'],
  suggested_mapping: { Name: 'title', Yr: 'year', Notes: 'bogus_field' },
  total_rows: 12,
  ...over,
});

const nav = { navigate: jest.fn() };
const mount = async () => {
  const client = new QueryClient();
  return render(<QueryClientProvider client={client}><ImportCsvScreen navigation={nav} /></QueryClientProvider>);
};
const pick = async () => fireEvent.press(await screen.findByLabelText('Select CSV document'));

beforeEach(() => {
  mockRole = 'OWNER';
  jest.clearAllMocks();
  (Alert.alert as jest.Mock).mockReset();
  (api.previewCsvImport as jest.Mock).mockResolvedValue(preview());
});
afterEach(async () => { await cleanup(); });

describe('ImportCsvScreen', () => {
  it('blocks viewers', async () => {
    mockRole = 'VIEWER';
    await mount();
    expect(screen.getByText(/Your role in this vault is Viewer/)).toBeTruthy();
    expect(screen.queryByLabelText('Select CSV document')).toBeNull();
  });

  it('ignores a cancelled or empty picker result', async () => {
    (DocumentPicker.getDocumentAsync as jest.Mock).mockResolvedValueOnce({ canceled: true }).mockResolvedValueOnce({ canceled: false, assets: [] });
    await mount();
    await pick();
    await pick();
    expect(api.previewCsvImport).not.toHaveBeenCalled();
  });

  it('shows preview details including unknown presets and unknown field keys', async () => {
    (api.previewCsvImport as jest.Mock).mockResolvedValue(preview({ detected_preset: 'mystery' }));
    await mount();
    await pick();
    expect(await screen.findByText('Auto-Detected Format')).toBeTruthy();
    expect(screen.getByText('mock_collection.csv')).toBeTruthy();
    expect(screen.getByText('Title')).toBeTruthy();
    expect(screen.getByText('bogus_field')).toBeTruthy();
    expect(screen.getByText('12 items')).toBeTruthy();
  });

  it.each([
    ['stackerstash', 'Stacker Stash Native'],
    ['pcgs_ngc', 'PCGS / NGC Registry'],
    ['custom', 'Custom Spreadsheet'],
  ])('labels the %s preset', async (preset, label) => {
    (api.previewCsvImport as jest.Mock).mockResolvedValue(preview({ detected_preset: preset, suggested_mapping: undefined }));
    await mount();
    await pick();
    expect(await screen.findByText(label)).toBeTruthy();
    expect(screen.getAllByText('Do Not Import (Skip)').length).toBe(3);
  });

  it('remaps and skips columns through the field picker', async () => {
    (api.importMappedCsv as jest.Mock).mockResolvedValue({ created_count: 3, errors: [] });
    await mount();
    await pick();
    await fireEvent.press(await screen.findByLabelText('Map column Notes, currently bogus_field'));
    await fireEvent.press(screen.getByLabelText('Map to Notes'));
    await fireEvent.press(screen.getByLabelText('Map column Name, currently Title'));
    await fireEvent.press(screen.getByLabelText('Do not import this column'));
    await fireEvent.press(screen.getByLabelText('Map column Yr, currently Year'));
    await fireEvent.press(screen.getByLabelText('Cancel column mapping'));
    await fireEvent.press(screen.getByLabelText('Import 12 collectibles'));
    await waitFor(() => expect(api.importMappedCsv).toHaveBeenCalledWith('file:///mock_collection.csv', { Yr: 'year', Notes: 'notes' }, false, 'mock_collection.csv'));
  });

  it('auto-enables photo import when image columns are mapped, and toggles it', async () => {
    (api.previewCsvImport as jest.Mock).mockResolvedValue(preview({ headers: ['Name', 'Pic'], suggested_mapping: { Name: 'title', Pic: 'image_url' } }));
    (api.importMappedCsv as jest.Mock).mockResolvedValue({ created_count: 1, errors: [] });
    await mount();
    await pick();
    const toggle = await screen.findByLabelText('Download and archive photos');
    expect(toggle.props.value).toBe(true);
    await fireEvent(toggle, 'valueChange', false);
    await fireEvent.press(screen.getByLabelText('Import 12 collectibles'));
    await waitFor(() => expect(api.importMappedCsv).toHaveBeenCalledWith(expect.any(String), expect.any(Object), false, expect.any(String)));
  });

  it('reports preview failures with fallback messages', async () => {
    (api.previewCsvImport as jest.Mock).mockRejectedValueOnce(new Error('Bad header')).mockRejectedValueOnce({});
    await mount();
    await pick();
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Import Preview Failed', 'Bad header'));
    await pick();
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Import Preview Failed', 'Could not parse CSV file.'));
    expect(screen.getByLabelText('Select CSV document')).toBeTruthy();
  });

  it('lets the user choose a different file', async () => {
    await mount();
    await pick();
    await fireEvent.press(await screen.findByLabelText('Choose a different file'));
    expect(await screen.findByLabelText('Select CSV document')).toBeTruthy();
  });

  it('reports import failures with fallback messages', async () => {
    (api.importMappedCsv as jest.Mock).mockRejectedValueOnce(new Error('Quota exceeded')).mockRejectedValueOnce({});
    await mount();
    await pick();
    await fireEvent.press(await screen.findByLabelText('Import 12 collectibles'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Import Failed', 'Quota exceeded'));
    await fireEvent.press(screen.getByLabelText('Import 12 collectibles'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Import Failed', 'Failed to import collection.'));
  });

  it('summarises results with queued appraisals and truncated row errors, then returns to the vault', async () => {
    (api.importMappedCsv as jest.Mock).mockResolvedValue({
      created_count: 4,
      queued_appraisals: 4,
      errors: Array.from({ length: 7 }, (_, i) => ({ row: i + 2, error: `bad ${i}` })),
    });
    await mount();
    await pick();
    await fireEvent.press(await screen.findByLabelText('Import 12 collectibles'));
    expect(await screen.findByText('Import Complete!')).toBeTruthy();
    expect(screen.getByText('Queued 4 items for automated catalog valuation.')).toBeTruthy();
    expect(screen.getByText('Skipped Rows (7):')).toBeTruthy();
    expect(screen.getByText('Row 2: bad 0')).toBeTruthy();
    expect(screen.queryByText('Row 7: bad 5')).toBeNull();
    expect(screen.getByText('...and 2 more.')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Go to my vault'));
    expect(nav.navigate).toHaveBeenCalledWith('VaultHome');
  });
});
