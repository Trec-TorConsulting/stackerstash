import { resolveWorkspacePermissions } from '../utils/rbac';
import { buildInviteLinks, buildInviteMessage, extractInviteToken, parseInviteUrl } from '../utils/invites';
import { computeCropRect, rotatedSize } from '../utils/cropMath';
import { buildInsuranceReportHtml, escapeHtml } from '../services/insuranceReport';

describe('resolveWorkspacePermissions (fail-closed RBAC)', () => {
  it('grants owner and edit only to OWNER', () => {
    expect(resolveWorkspacePermissions('OWNER')).toMatchObject({ isOwner: true, canEdit: true });
  });
  it('grants edit but not owner to EDITOR', () => {
    expect(resolveWorkspacePermissions('EDITOR')).toMatchObject({ isOwner: false, canEdit: true });
  });
  it('grants nothing to VIEWER', () => {
    expect(resolveWorkspacePermissions('VIEWER')).toMatchObject({ isOwner: false, canEdit: false });
  });
  it.each([undefined, null, '', 'owner', 'ADMIN'])('denies everything for unknown role %p', (role) => {
    expect(resolveWorkspacePermissions(role as any)).toMatchObject({
      isOwner: false,
      canEdit: false,
      role: null,
    });
  });
});

describe('invite link helpers', () => {
  const invite = {
    invite_path: '/invite/abc123',
    token: '',
    workspace_name: 'Silver Stash',
    role: 'EDITOR',
  } as any;

  it('extracts the token from invite_path', () => {
    expect(extractInviteToken(invite)).toBe('abc123');
  });
  it('builds web and deep links', () => {
    const { webUrl, deepLink, token } = buildInviteLinks(invite);
    expect(token).toBe('abc123');
    expect(webUrl.endsWith('/invite/abc123')).toBe(true);
    expect(webUrl.startsWith('http')).toBe(true);
    expect(deepLink).toBe('stackerstash://invite/abc123');
  });
  it('includes both links in the share message', () => {
    const msg = buildInviteMessage(invite);
    expect(msg).toContain('Silver Stash');
    expect(msg).toContain('stackerstash://invite/abc123');
    expect(msg).toContain('/invite/abc123');
  });
  it('parses custom scheme and https invite urls', () => {
    expect(parseInviteUrl('stackerstash://invite/tok_1')).toBe('tok_1');
    expect(parseInviteUrl('https://stackerstash.com/invite/tok_2?x=1')).toBe('tok_2');
    expect(parseInviteUrl('https://stackerstash.com/other')).toBeNull();
  });
});

describe('crop math', () => {
  it('swaps dimensions when rotated 90 degrees', () => {
    expect(rotatedSize(1000, 500, 90)).toEqual({ width: 500, height: 1000 });
    expect(rotatedSize(1000, 500, 180)).toEqual({ width: 1000, height: 500 });
  });
  it('returns the full frame for free aspect without zoom', () => {
    expect(
      computeCropRect({ width: 1000, height: 800, rotation: 0, aspect: 'free', zoom: 1, offsetX: 0, offsetY: 0 })
    ).toEqual({ originX: 0, originY: 0, width: 1000, height: 800 });
  });
  it('centres a 1:1 crop and clamps offsets inside the image', () => {
    const centred = computeCropRect({ width: 1000, height: 800, rotation: 0, aspect: '1:1', zoom: 1, offsetX: 0, offsetY: 0 });
    expect(centred).toEqual({ originX: 100, originY: 0, width: 800, height: 800 });
    const far = computeCropRect({ width: 1000, height: 800, rotation: 0, aspect: '1:1', zoom: 1, offsetX: 5, offsetY: 0 });
    expect(far.originX + far.width).toBeLessThanOrEqual(1000);
  });
  it('tightens the window with zoom', () => {
    const r = computeCropRect({ width: 1000, height: 1000, rotation: 0, aspect: 'free', zoom: 2, offsetX: 0, offsetY: 0 });
    expect(r.width).toBe(500);
    expect(r.height).toBe(500);
  });
});

describe('insurance report rendering', () => {
  it('escapes html in user-provided fields', () => {
    expect(escapeHtml('<b>"x"&</b>')).toBe('&lt;b&gt;&quot;x&quot;&amp;&lt;/b&gt;');
  });
  it('renders items and totals', () => {
    const html = buildInsuranceReportHtml({
      generated_at: '2026-01-01T00:00:00Z',
      workspace_name: 'My <Vault>',
      item_count: 1,
      total_market_value: '1200.5',
      total_melt_value: '900',
      items: [
        {
          title: '1oz Gold Eagle',
          category: 'COIN',
          quantity: 2,
          container: 'Safe',
          metal_type: 'GOLD',
          fine_troy_oz: '1.0000',
          grading_service: 'NONE',
          cert_number: '',
          serial_number: '',
          replacement_value: '2400',
          is_estimate: true,
        },
      ],
    });
    expect(html).toContain('Insurance Replacement Report');
    expect(html).toContain('My &lt;Vault&gt;');
    expect(html).toContain('1oz Gold Eagle');
    expect(html).toContain('$2,400.00 *');
    expect(html).toContain('$1,200.50');
  });
});
