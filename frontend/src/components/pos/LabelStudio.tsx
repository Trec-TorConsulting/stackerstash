import { useMemo, useState } from "react";
import { Printer } from "lucide-react";
import { useToast } from "../ToastProvider";
import { saveBlob } from "../../lib/dealerApi";
import { posApi, type PosCatalogItem, type PosSettings } from "../../lib/posApi";
import { encodeCost } from "../../lib/posCipher";
import {
  LABEL_SIZE_NAMES,
  renderPrintHtml,
  renderZpl,
  type LabelItemData,
  type LabelSize,
} from "../../lib/posLabels";
import { BTN, BTN_SECONDARY, FIELD, Section, downloadText, errorMessage, printHtml } from "./posUi";

interface Props {
  online: boolean;
  settings: PosSettings;
  catalog: PosCatalogItem[];
}

interface Selected {
  copies: number;
  price: string;
}

/** Batch thermal label designer: ZPL (client-side, works offline), server PDF, or browser print. */
export function LabelStudio({ online, settings, catalog }: Props) {
  const toast = useToast();
  const [size, setSize] = useState<LabelSize>("FLIP");
  const [includeCost, setIncludeCost] = useState(true);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<Record<string, Selected>>({});
  const [busy, setBusy] = useState(false);

  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return catalog.filter(
      (i) =>
        !q ||
        i.title.toLowerCase().includes(q) ||
        i.sku.toLowerCase().includes(q) ||
        i.cert_number.toLowerCase().includes(q)
    );
  }, [catalog, filter]);

  const chosen = catalog.filter((i) => selected[i.id]);

  function toggle(item: PosCatalogItem) {
    const next = { ...selected };
    if (next[item.id]) delete next[item.id];
    else next[item.id] = { copies: 1, price: item.price };
    setSelected(next);
  }

  function labelData(): LabelItemData[] {
    return chosen.flatMap((item) => {
      const sel = selected[item.id];
      const data: LabelItemData = {
        sku: item.sku,
        title: item.title,
        grading_service: item.grading_service,
        grade: item.grade,
        cert_number: item.cert_number,
        asking_price: sel.price,
        costCode: includeCost ? (item.cost_code ?? "") : "",
      };
      return Array.from({ length: sel.copies }, () => data);
    });
  }

  const cipherPreview = (() => {
    try {
      return encodeCost("145.00", settings.cost_cipher);
    } catch {
      return "";
    }
  })();

  function requireSelection(): boolean {
    if (chosen.length === 0) {
      toast.error("Select at least one item.");
      return false;
    }
    return true;
  }

  function downloadZpl() {
    if (!requireSelection()) return;
    const data = labelData();
    downloadText("labels.zpl", renderZpl(size, data));
    toast.success(`ZPL for ${data.length} label(s) downloaded.`);
  }

  function browserPrint() {
    if (!requireSelection()) return;
    if (!printHtml(renderPrintHtml(size, labelData()))) toast.error("Allow pop-ups to print labels.");
  }

  async function downloadPdf() {
    if (!requireSelection()) return;
    setBusy(true);
    try {
      const blob = await posApi.renderLabels({
        items: chosen.map((i) => ({
          item_id: i.id,
          asking_price: selected[i.id].price,
          copies: selected[i.id].copies,
        })),
        size,
        format: "PDF",
        include_cost: includeCost,
      });
      saveBlob("labels.pdf", blob);
    } catch (err) {
      toast.error(errorMessage(err, "Could not render the PDF."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Section title="Label options">
        <div className="flex flex-wrap gap-3 items-end">
          <label className="text-[11px] text-slate-400 space-y-1">
            Label size
            <select
              aria-label="Label size"
              className={FIELD}
              value={size}
              onChange={(e) => setSize(e.target.value as LabelSize)}
            >
              {(Object.keys(LABEL_SIZE_NAMES) as LabelSize[]).map((s) => (
                <option key={s} value={s}>
                  {LABEL_SIZE_NAMES[s]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-300 pb-2">
            <input type="checkbox" checked={includeCost} onChange={(e) => setIncludeCost(e.target.checked)} />
            Print cost cipher
          </label>
          {includeCost && cipherPreview && (
            <span className="text-xs text-slate-500 pb-2">
              Cipher <code className="text-amber-300">{settings.cost_cipher}</code>: $145.00 prints as{" "}
              <code className="text-amber-300">{cipherPreview}</code>
            </span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={BTN} onClick={downloadZpl}>
            Download ZPL (Zebra)
          </button>
          <button type="button" className={BTN_SECONDARY} disabled={!online || busy} onClick={() => void downloadPdf()}>
            Download PDF (Rollo / DYMO / Brother)
          </button>
          <button type="button" className={BTN_SECONDARY} onClick={browserPrint}>
            <Printer className="inline h-3.5 w-3.5 mr-1" />
            Browser print
          </button>
        </div>
        {!online && (
          <p className="text-xs text-amber-300">Offline: ZPL and browser print still work; PDF needs a connection.</p>
        )}
      </Section>

      <Section title={`Items (${chosen.length} selected)`}>
        <input
          aria-label="Filter label items"
          className={FIELD}
          placeholder="Filter by title, SKU or cert #"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
        {visible.length === 0 ? (
          <p className="text-xs text-slate-500">No sellable inventory to label.</p>
        ) : (
          <ul className="divide-y divide-slate-800 max-h-96 overflow-auto">
            {visible.map((item) => {
              const sel = selected[item.id];
              return (
                <li key={item.id} className="py-2 flex flex-wrap items-center gap-2 text-sm">
                  <label className="flex items-center gap-2 flex-1 min-w-[12rem] text-slate-100">
                    <input
                      type="checkbox"
                      checked={Boolean(sel)}
                      onChange={() => toggle(item)}
                      aria-label={`Select ${item.title}`}
                    />
                    <span>
                      {item.title}
                      <span className="block text-[11px] text-slate-500">{item.sku}</span>
                    </span>
                  </label>
                  {sel && (
                    <>
                      <input
                        aria-label={`Asking price for ${item.title}`}
                        inputMode="decimal"
                        className={`${FIELD} w-28`}
                        value={sel.price}
                        onChange={(e) => setSelected({ ...selected, [item.id]: { ...sel, price: e.target.value } })}
                      />
                      <input
                        aria-label={`Copies for ${item.title}`}
                        type="number"
                        min={1}
                        max={99}
                        className={`${FIELD} w-16`}
                        value={sel.copies}
                        onChange={(e) =>
                          setSelected({
                            ...selected,
                            [item.id]: {
                              ...sel,
                              copies: Math.max(1, Math.min(99, Math.trunc(Number(e.target.value)) || 1)),
                            },
                          })
                        }
                      />
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Section>
    </div>
  );
}
