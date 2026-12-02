import * as Print from 'expo-print';
import * as Sharing from 'expo-sharing';
import { Share } from 'react-native';
import { api, type InsuranceReport } from './api';

export function escapeHtml(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function money(v: string | number | null | undefined): string {
  const n = Number(v);
  if (v == null || v === '' || !Number.isFinite(n)) return '—';
  return `$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** Render the backend's insurance replacement report JSON as printable HTML. */
export function buildInsuranceReportHtml(report: InsuranceReport): string {
  const rows = report.items
    .map(
      (it) => `
      <tr>
        <td>${escapeHtml(it.title)}</td>
        <td>${escapeHtml(it.category)}</td>
        <td class="num">${escapeHtml(it.quantity)}</td>
        <td>${escapeHtml(it.container || '—')}</td>
        <td>${escapeHtml(it.metal_type && it.metal_type !== 'NONE' ? it.metal_type : '—')}</td>
        <td class="num">${escapeHtml(it.fine_troy_oz || '—')}</td>
        <td>${escapeHtml([it.grading_service, it.cert_number].filter((x) => x && x !== 'NONE').join(' ') || '—')}</td>
        <td>${escapeHtml(it.serial_number || '—')}</td>
        <td class="num">${escapeHtml(money(it.replacement_value))}${it.is_estimate ? ' *' : ''}</td>
      </tr>`
    )
    .join('');

  return `<!DOCTYPE html>
<html>
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <style>
      body { font-family: -apple-system, Helvetica, Arial, sans-serif; color: #0f172a; padding: 24px; }
      h1 { font-size: 22px; margin: 0 0 4px; }
      .meta { color: #475569; font-size: 12px; margin-bottom: 16px; }
      .totals { display: flex; gap: 24px; margin-bottom: 16px; font-size: 14px; }
      table { width: 100%; border-collapse: collapse; font-size: 11px; }
      th, td { border: 1px solid #cbd5e1; padding: 5px 6px; text-align: left; vertical-align: top; }
      th { background: #f1f5f9; }
      td.num { text-align: right; white-space: nowrap; }
      .foot { margin-top: 12px; color: #475569; font-size: 10px; }
    </style>
  </head>
  <body>
    <h1>Insurance Replacement Report</h1>
    <div class="meta">${escapeHtml(report.workspace_name)} • Generated ${escapeHtml(
      new Date(report.generated_at).toLocaleString()
    )}</div>
    <div class="totals">
      <div><strong>Items:</strong> ${escapeHtml(report.item_count)}</div>
      <div><strong>Total replacement value:</strong> ${escapeHtml(money(report.total_market_value))}</div>
      <div><strong>Total melt value:</strong> ${escapeHtml(money(report.total_melt_value))}</div>
    </div>
    <table>
      <thead>
        <tr>
          <th>Item</th><th>Category</th><th>Qty</th><th>Container</th><th>Metal</th>
          <th>Fine oz</th><th>Grading / Cert</th><th>Serial</th><th>Replacement value</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
    <div class="foot">* Estimated value. Values are indicative market replacement values, not a formal appraisal.</div>
  </body>
</html>`;
}

export type InsuranceExportResult =
  | { kind: 'shared'; uri: string; itemCount: number }
  | { kind: 'saved'; uri: string; itemCount: number }
  | { kind: 'empty' };

/**
 * Fetch the insurance replacement report from the backend, render it to a PDF
 * and open the native share sheet. Falls back to sharing a plain-text summary if
 * the PDF cannot be shared on the device.
 */
export async function exportInsuranceReport(): Promise<InsuranceExportResult> {
  const report = await api.getInsuranceReport();
  if (!report || report.item_count === 0 || report.items.length === 0) {
    return { kind: 'empty' };
  }
  const html = buildInsuranceReportHtml(report);
  const { uri } = await Print.printToFileAsync({ html });

  const canShare = await Sharing.isAvailableAsync();
  if (canShare) {
    await Sharing.shareAsync(uri, {
      mimeType: 'application/pdf',
      dialogTitle: 'Insurance Replacement Report',
      UTI: 'com.adobe.pdf',
    });
    return { kind: 'shared', uri, itemCount: report.item_count };
  }

  await Share.share({
    title: 'Insurance Replacement Report',
    message: `Insurance Replacement Report — ${report.workspace_name}\nItems: ${report.item_count}\nTotal replacement value: ${money(report.total_market_value)}\nPDF saved at: ${uri}`,
  });
  return { kind: 'saved', uri, itemCount: report.item_count };
}
