import React from 'react';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react-native';
import {
  ItemFormModal,
  itemToFormState,
  validateItemForm,
  buildItemPayload,
  flattenContainers,
} from '../screens/vault/ItemFormModal';

afterEach(async () => {
  await cleanup();
});

const blank = () => itemToFormState(null);

describe('itemToFormState', () => {
  it('applies defaults for a new item and maps values from an existing one', () => {
    const s = blank();
    expect(s).toMatchObject({ category: 'COIN', status: 'IN_COLLECTION', quantity: '1', metal_type: 'NONE', weight_unit: 'OZ_T', grading_service: 'NONE', title: '' });
    const e = itemToFormState({ name: 'Eagle', category: 'BAR', quantity: 3, year: 2020, container_id: 'c1', grading_service: 'PCGS' } as never);
    expect(e).toMatchObject({ title: 'Eagle', category: 'BAR', quantity: '3', year: '2020', container_id: 'c1', grading_service: 'PCGS' });
  });
});

describe('validateItemForm', () => {
  it('validates title, quantity, numbers, and dates', () => {
    expect(validateItemForm(blank())).toEqual({ ok: false, error: 'Please enter a title.' });
    expect(validateItemForm({ ...blank(), title: 'x', quantity: '0' }).error).toBe('Quantity must be at least 1.');
    expect(validateItemForm({ ...blank(), title: 'x', quantity: '1.5' }).error).toBe('Quantity must be at least 1.');
    expect(validateItemForm({ ...blank(), title: 'x', weight_value: 'abc' }).error).toBe('weight value must be a number.');
    expect(validateItemForm({ ...blank(), title: 'x', market_value_unit: 'zz' }).error).toBe('market value unit must be a number.');
    expect(validateItemForm({ ...blank(), title: 'x', purchase_date: '1/2/2020' }).error).toBe('Purchase date must be YYYY-MM-DD.');
    expect(validateItemForm({ ...blank(), title: 'x', purchase_date: '2020-01-02', purchase_price: '5' })).toEqual({ ok: true });
  });
});

describe('buildItemPayload', () => {
  it('sends only non-empty fields (plus title) on create, with intake metadata', () => {
    const p = buildItemPayload({ ...blank(), title: ' Morgan ', year: '1921', quantity: '2', mintage: '1000', purchase_price: '5', purchase_date: '2020-01-01', weight_value: '1', container_id: 'c1' }, null);
    expect(p).toMatchObject({
      title: 'Morgan', year: '1921', quantity: 2, mintage: 1000, purchase_price: '5', purchase_date: '2020-01-01',
      weight_value: '1', container_id: 'c1', intake_source: 'MANUAL', auto_appraise: false, category: 'COIN',
    });
    expect(p).not.toHaveProperty('country');
  });

  it('sends only dirty fields on edit, nulling cleared nullable fields', () => {
    const original = itemToFormState({ title: 'A', year: 1900, purchase_price: '10', purchase_date: '2020-01-01', mintage: 5, diameter_mm: '20', thickness_mm: '2', weight_value: '1', container_id: 'c1', market_value_unit: '' } as never);
    expect(buildItemPayload({ ...original }, original)).toEqual({});
    const cleared = buildItemPayload(
      { ...original, purchase_price: '', purchase_date: '', mintage: '', diameter_mm: '', weight_value: '', container_id: '', title: 'B ', quantity: '0' },
      original
    );
    expect(cleared).toMatchObject({ title: 'B', purchase_price: null, purchase_date: null, mintage: null, diameter_mm: null, container_id: null, quantity: 1 });
    expect(cleared).not.toHaveProperty('weight_value');
    const edited = buildItemPayload({ ...original, purchase_price: '12', purchase_date: '2021-02-02', mintage: '7', weight_value: '2', market_value_unit: '99' }, original);
    expect(edited).toMatchObject({ purchase_price: '12', purchase_date: '2021-02-02', mintage: 7, weight_value: '2', market_value_unit: '99', lock_market_value: true, valuation_source: 'MANUAL' });
    expect(edited).not.toHaveProperty('intake_source');
    const noValue = buildItemPayload({ ...original, market_value_unit: '   ' }, { ...original, market_value_unit: 'x' });
    expect(noValue).not.toHaveProperty('market_value_unit');
  });
});

describe('flattenContainers', () => {
  it('flattens nested containers with depth', () => {
    const tree = [{ id: 'a', children: [{ id: 'b' }] }, { id: 'c' }] as never;
    expect(flattenContainers(tree).map((r) => [r.node.id, r.depth])).toEqual([['a', 0], ['b', 1], ['c', 0]]);
  });
});

describe('ItemFormModal', () => {
  const containers: any[] = [{ id: 'c1', name: 'Safe', container_type: 'SAFE', children: [{ id: 'c2', name: 'Box', container_type: 'BOX', children: [] }] }];

  it('validates locally, then submits a create payload', async () => {
    const onSubmit = jest.fn();
    await render(<ItemFormModal visible mode="create" containers={containers} onClose={jest.fn()} onSubmit={onSubmit} />);
    expect(screen.getByText('Add Item Manually')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('item-form-submit'));
    expect(screen.getByTestId('item-form-error')).toHaveTextContent('Please enter a title.');
    expect(onSubmit).not.toHaveBeenCalled();

    await fireEvent.changeText(screen.getByTestId('item-form-title'), 'Peace Dollar');
    await fireEvent.press(screen.getByTestId('item-form-category-BAR'));
    expect(screen.getByTestId('item-form-weight_value')).toBeTruthy(); // bullion section appears
    expect(screen.queryByTestId('item-form-grading_service-PCGS')).toBeNull(); // non-SLAB cannot be graded
    await fireEvent.changeText(screen.getByTestId('item-form-weight_value'), '1');
    await fireEvent.press(screen.getByTestId('item-form-container-c2'));
    await fireEvent.press(screen.getByTestId('item-form-weight_unit-G'));
    await fireEvent.press(screen.getByTestId('item-form-submit'));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({
      title: 'Peace Dollar', category: 'BAR', weight_value: '1', grading_service: 'NONE', container_id: 'c2', weight_unit: 'G',
    });
    await fireEvent.press(screen.getByTestId('item-form-category-SLAB'));
    await fireEvent.press(screen.getByTestId('item-form-grading_service-PCGS'));
    await fireEvent.changeText(screen.getByTestId('item-form-cert_number'), '999');
    await fireEvent.press(screen.getByTestId('item-form-submit'));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(2));
    expect(onSubmit.mock.calls[1][0]).toMatchObject({
      title: 'Peace Dollar', category: 'SLAB', grading_service: 'PCGS', cert_number: '999',
    });
    await fireEvent.press(screen.getByTestId('item-form-container-none'));
  });

  it('shows card-specific and extra specification fields', async () => {
    await render(<ItemFormModal visible mode="create" onClose={jest.fn()} onSubmit={jest.fn()} />);
    expect(screen.queryByTestId('item-form-card_game')).toBeNull();
    expect(screen.queryByTestId('item-form-container-none')).toBeNull();
    await fireEvent.press(screen.getByTestId('item-form-category-CARD'));
    expect(screen.getByTestId('item-form-card_game')).toBeTruthy();
    expect(screen.queryByTestId('item-form-weight_value')).toBeNull();
    await fireEvent.press(screen.getByTestId('item-form-metal_type-GOLD'));
    expect(screen.getByTestId('item-form-weight_value')).toBeTruthy();
    expect(screen.queryByTestId('item-form-mintage')).toBeNull();
    await fireEvent(screen.getByTestId('item-form-more-toggle'), 'valueChange', true);
    expect(screen.getByTestId('item-form-mintage')).toBeTruthy();
    expect(screen.getByTestId('item-form-designer')).toBeTruthy();
  });

  it('prefills edit mode, closes when nothing changed, and saves dirty fields only', async () => {
    const onClose = jest.fn();
    const onSubmit = jest.fn();
    const item: any = { id: 'i1', title: 'Original', category: 'COIN', year: 1900 };
    await render(<ItemFormModal visible mode="edit" item={item} onClose={onClose} onSubmit={onSubmit} />);
    expect(screen.getByText('Edit Item')).toBeTruthy();
    expect(screen.getByTestId('item-form-title').props.value).toBe('Original');
    await fireEvent.press(screen.getByTestId('item-form-submit'));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onSubmit).not.toHaveBeenCalled();

    await fireEvent.changeText(screen.getByTestId('item-form-title'), 'Renamed');
    await fireEvent.press(screen.getByTestId('item-form-submit'));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ title: 'Renamed' }));
    await fireEvent.press(screen.getByTestId('item-form-close'));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('shows server errors and a busy submit button', async () => {
    await render(<ItemFormModal visible mode="create" errorMessage="Server said no" submitting onClose={jest.fn()} onSubmit={jest.fn()} />);
    expect(screen.getByTestId('item-form-error')).toHaveTextContent('Server said no');
    expect(screen.queryByText('Add to Vault')).toBeNull();
  });
});
