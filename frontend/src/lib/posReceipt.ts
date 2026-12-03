import { formatUsd } from "./posMoney";
import type { ReceiptSnapshot } from "./posOffline";

function esc(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] as string);
}

/** 80 mm thermal / browser-print receipt generated entirely on the device (works offline). */
export function renderReceiptHtml(r: ReceiptSnapshot): string {
  const row = (l: string, v: string, bold = false) =>
    `<tr${bold ? ' class="b"' : ""}><td>${esc(l)}</td><td class="r">${esc(v)}</td></tr>`;
  const rows = [
    ...r.lines.map((ln) =>
      row(`${ln.quantity > 1 ? `${ln.quantity} x ` : ""}${ln.description}`, formatUsd(ln.lineTotal))
    ),
    row("Subtotal", formatUsd(r.subtotal)),
    ...(Number(r.tradeIn) > 0 ? [row("Trade-in credit", `-${formatUsd(r.tradeIn)}`)] : []),
    row(`Sales tax${r.stateCode ? ` (${r.stateCode})` : ""}`, formatUsd(r.tax)),
    ...(Number(r.surcharge) > 0 ? [row("Card surcharge", formatUsd(r.surcharge))] : []),
    row("TOTAL", formatUsd(r.total), true),
    ...r.tenders.map((t) => row(t.method.charAt(0) + t.method.slice(1).toLowerCase(), formatUsd(t.amount))),
  ].join("");
  return (
    `<!doctype html><html><head><meta charset="utf-8"><title>Receipt</title><style>` +
    `@page{size:80mm auto;margin:4mm}body{font:12px Helvetica,Arial,sans-serif;width:72mm}` +
    `table{width:100%;border-collapse:collapse}td{padding:1px 0}.r{text-align:right}.b{font-weight:700}` +
    `</style></head><body><h3>${esc(r.shopName || "Receipt")}</h3>` +
    `<div>${esc(new Date(r.createdAt).toLocaleString())}</div>` +
    (r.staffName ? `<div>Served by ${esc(r.staffName)}</div>` : "") +
    `<hr><table>${rows}</table><hr>` +
    (r.footer ? `<p>${esc(r.footer)}</p>` : "") +
    `</body></html>`
  );
}
