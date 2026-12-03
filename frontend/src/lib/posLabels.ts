/**
 * Thermal label renderer (ZPL for Zebra; print-ready HTML for Rollo / DYMO / Brother offline fallback).
 * Mirror of `backend/apps/pos/labels.py`: the same 203-dpi layouts yield byte-identical ZPL, so labels
 * print at a coin show without a connection. The cost is only ever emitted in cipher form.
 */
import { encodeCost } from "./posCipher";
import { formatUsd } from "./posMoney";

export const LABEL_DPI = 203;
export type LabelSize = "SLAB" | "FLIP" | "TRAY";

/** [width_in, height_in] */
export const LABEL_SIZES: Record<LabelSize, [number, number]> = {
  SLAB: [1.5, 0.5],
  FLIP: [2, 2],
  TRAY: [2.25, 1.25],
};

export const LABEL_SIZE_NAMES: Record<LabelSize, string> = {
  SLAB: '1.5" x 0.5" slab edge',
  FLIP: '2" x 2" flip insert',
  TRAY: '2.25" x 1.25" tray tag',
};

export interface LabelItemData {
  sku: string;
  title: string;
  grading_service?: string;
  grade?: string;
  cert_number?: string;
  asking_price?: string | number | null;
  /** Plaintext cost; encoded through the cipher before printing and never printed as-is. */
  cost?: string | number | null;
  /** Pre-encoded cost from the server catalog snapshot (used when the plaintext cost is not on the device). */
  costCode?: string;
}

interface Element {
  kind: "qr" | "bar" | "text";
  x: number;
  y: number;
  size: number;
  field?: string;
  width?: number;
  lines?: number;
}

const el = (
  kind: Element["kind"],
  x: number,
  y: number,
  size: number,
  field?: string,
  width?: number,
  lines?: number
): Element => ({ kind, x, y, size, field, width, lines });

export const LAYOUTS: Record<LabelSize, Element[]> = {
  SLAB: [
    el("qr", 6, 6, 3),
    el("text", 100, 8, 22, "title", 195, 1),
    el("text", 100, 36, 20, "grade_cert"),
    el("text", 100, 62, 26, "price"),
    el("text", 230, 66, 20, "cost"),
  ],
  FLIP: [
    el("qr", 20, 20, 6),
    el("text", 200, 24, 30, "title", 190, 2),
    el("text", 200, 100, 28, "grade"),
    el("text", 200, 140, 24, "cert"),
    el("bar", 20, 200, 60),
    el("text", 20, 300, 56, "price"),
    el("text", 260, 320, 30, "cost"),
  ],
  TRAY: [
    el("qr", 10, 10, 4),
    el("text", 130, 12, 28, "title", 310, 2),
    el("text", 130, 80, 24, "grade"),
    el("text", 130, 110, 22, "cert"),
    el("text", 10, 190, 48, "price"),
    el("text", 300, 200, 28, "cost"),
  ],
};

export function dimsDots(size: LabelSize): [number, number] {
  const dims = LABEL_SIZES[size];
  if (!dims) throw new Error(`Unknown label size: ${size}`);
  // Math.round is half-up for positives, matching the backend's ROUND_HALF_UP.
  return [Math.round(dims[0] * LABEL_DPI), Math.round(dims[1] * LABEL_DPI)];
}

/** Strip ZPL control characters and collapse whitespace. */
export function sanitize(text: string | null | undefined): string {
  return String(text ?? "")
    .replace(/[\^~]/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .join(" ");
}

export function prepareFields(data: LabelItemData, cipher: string | null | undefined): Record<string, string> {
  const service = data.grading_service && data.grading_service !== "NONE" ? data.grading_service : "";
  const grade = [service, data.grade ?? ""].filter(Boolean).join(" ");
  const cert = data.cert_number ? `Cert ${data.cert_number}` : "";
  const hasCost = data.cost !== null && data.cost !== undefined && data.cost !== "";
  return {
    sku: sanitize(data.sku),
    title: sanitize(data.title),
    grade: sanitize(grade),
    cert: sanitize(cert),
    grade_cert: sanitize([grade, data.cert_number ?? ""].filter(Boolean).join(" ")),
    price: formatUsd(data.asking_price),
    cost: data.costCode ?? (cipher && hasCost ? encodeCost(data.cost, cipher) : ""),
  };
}

export function renderZpl(
  size: LabelSize,
  items: LabelItemData[],
  opts: { cipher?: string | null; copies?: number } = {}
): string {
  const [w, h] = dimsDots(size);
  const copies = Math.max(1, Math.min(Math.trunc(opts.copies ?? 1), 99));
  const out = items.map((data) => {
    const f = prepareFields(data, opts.cipher);
    const parts = ["^XA", "^CI28", `^PW${w}`, `^LL${h}`, "^LH0,0"];
    for (const e of LAYOUTS[size]) {
      if (e.kind === "qr") {
        parts.push(`^FO${e.x},${e.y}^BQN,2,${e.size}^FDQA,${f.sku}^FS`);
      } else if (e.kind === "bar") {
        parts.push(`^FO${e.x},${e.y}^BY2^BCN,${e.size},Y,N,N^FD${f.sku}^FS`);
      } else {
        const val = f[e.field as string];
        if (!val) continue;
        const block = e.width ? `^FB${e.width},${e.lines},0,L` : "";
        parts.push(`^FO${e.x},${e.y}^A0N,${e.size},${e.size}${block}^FD${val}^FS`);
      }
    }
    parts.push(`^PQ${copies}`, "^XZ");
    return parts.join("\n");
  });
  return `${out.join("\n")}\n`;
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] as string);
}

/**
 * Offline print fallback for non-Zebra printers: one `@page`-sized sheet per label (no QR; the SKU is
 * printed large so it can be typed or scanned from the Code 128 ZPL / server PDF later).
 */
export function renderPrintHtml(
  size: LabelSize,
  items: LabelItemData[],
  opts: { cipher?: string | null; copies?: number } = {}
): string {
  const [wIn, hIn] = LABEL_SIZES[size];
  const copies = Math.max(1, Math.min(Math.trunc(opts.copies ?? 1), 99));
  const pages: string[] = [];
  for (const data of items) {
    const f = prepareFields(data, opts.cipher);
    for (let i = 0; i < copies; i += 1) {
      pages.push(
        `<section class="label"><b class="sku">${escapeHtml(f.sku)}</b><span class="title">${escapeHtml(f.title)}</span>` +
          `<span>${escapeHtml(f.grade_cert)}</span><b class="price">${escapeHtml(f.price)}</b><i>${escapeHtml(f.cost)}</i></section>`
      );
    }
  }
  return (
    `<!doctype html><html><head><meta charset="utf-8"><title>Labels</title><style>` +
    `@page{size:${wIn}in ${hIn}in;margin:0}body{margin:0;font-family:Helvetica,Arial,sans-serif}` +
    `.label{box-sizing:border-box;width:${wIn}in;height:${hIn}in;padding:.04in;overflow:hidden;page-break-after:always;` +
    `display:flex;flex-direction:column;font-size:${Math.max(7, hIn * 9)}pt}.sku{font-size:1.2em}.price{font-size:1.4em}` +
    `</style></head><body>${pages.join("")}</body></html>`
  );
}
