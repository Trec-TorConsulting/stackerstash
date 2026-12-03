import { useMutation, useQuery } from "@tanstack/react-query";
import { Download, ExternalLink, Loader2, Store, X } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { ApiError } from "../../lib/api";
import { formatUsd } from "../../lib/format";
import {
  saveTextFile,
  syndicationApi,
  triggerArtifactDownload,
  type PreviewResult,
  type SyndicationChannel,
} from "../../lib/syndicationApi";
import { Modal } from "../Modal";
import { useToast } from "../ToastProvider";

interface ExportListModalProps {
  open: boolean;
  onClose: () => void;
  itemIds: string[];
  itemCount: number;
}

function money(value: string | null | undefined): string {
  if (value == null || value === "") return "—";
  const n = Number(value);
  return Number.isFinite(n) ? formatUsd(n) : value;
}

function errMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Request failed.";
}

export function ExportListModal({ open, onClose, itemIds, itemCount }: ExportListModalProps) {
  const titleId = useId();
  const toast = useToast();
  const [channelCode, setChannelCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [whatnotType, setWhatnotType] = useState<"AUCTION" | "BUY_IT_NOW">("AUCTION");
  const [startingBidPct, setStartingBidPct] = useState("100");
  const [username, setUsername] = useState("");
  const [shippingPreset, setShippingPreset] = useState("");
  const [paymentPresets, setPaymentPresets] = useState<string[]>([]);
  const [notes, setNotes] = useState("");
  const [includeProof, setIncludeProof] = useState(true);
  const [pricingMode, setPricingMode] = useState<"FIXED" | "SPOT_PLUS_PREMIUM">("FIXED");
  const [premiumAmount, setPremiumAmount] = useState("0");
  const [shopDomain, setShopDomain] = useState("");
  const [markdown, setMarkdown] = useState("");
  const [proofUrl, setProofUrl] = useState("");
  const [lastArtifactUrl, setLastArtifactUrl] = useState("");
  const [lastArtifactName, setLastArtifactName] = useState("");

  const catalogQuery = useQuery({
    queryKey: ["syndication-channels"],
    queryFn: () => syndicationApi.listChannels(),
    enabled: open,
  });

  const channels = catalogQuery.data?.channels ?? [];
  const resolvedChannelCode = useMemo(() => {
    if (channelCode && channels.some((c) => c.code === channelCode)) return channelCode;
    return (channels.find((c) => c.accessible) ?? channels[0])?.code ?? "";
  }, [channelCode, channels]);
  const selected: SyndicationChannel | undefined = useMemo(
    () => channels.find((c) => c.code === resolvedChannelCode),
    [channels, resolvedChannelCode]
  );

  useEffect(() => {
    if (!open) return;
    setError(null);
    setPreview(null);
    setMarkdown("");
    setProofUrl("");
    setLastArtifactUrl("");
    setLastArtifactName("");
  }, [open]);

  useEffect(() => {
    if (open && resolvedChannelCode && resolvedChannelCode !== channelCode) {
      setChannelCode(resolvedChannelCode);
    }
  }, [open, resolvedChannelCode, channelCode]);

  useEffect(() => {
    if (!catalogQuery.data) return;
    if (!shippingPreset) setShippingPreset(catalogQuery.data.default_shipping_preset);
    if (!paymentPresets.length) setPaymentPresets([...catalogQuery.data.default_payment_presets]);
  }, [catalogQuery.data, shippingPreset, paymentPresets.length]);

  useEffect(() => {
    setPreview(null);
    setMarkdown("");
    setProofUrl("");
    setLastArtifactUrl("");
    setError(null);
  }, [resolvedChannelCode]);

  const previewMut = useMutation({
    mutationFn: () =>
      syndicationApi.preview({ channel: resolvedChannelCode, item_ids: itemIds }),
    onSuccess: (data) => {
      setPreview(data);
      setError(null);
    },
    onError: (err) => setError(errMessage(err)),
  });

  const exportMut = useMutation({
    mutationFn: async () => {
      if (!selected) throw new Error("Select a channel.");
      if (selected.code === "REDDIT_PMSFORSALE") {
        return syndicationApi.pmsforsale({
          item_ids: itemIds,
          username,
          shipping_preset: shippingPreset,
          payment_presets: paymentPresets,
          notes,
          include_proof: includeProof,
        });
      }
      if (selected.kind === "API") {
        return syndicationApi.sync({
          channel: selected.code,
          item_ids: itemIds,
          pricing_mode: selected.code === "SHOPIFY" ? pricingMode : "FIXED",
          premium_amount: premiumAmount,
        });
      }
      const options: Record<string, unknown> = {};
      if (selected.code === "WHATNOT_CSV") {
        options.listing_type = whatnotType;
        options.starting_bid_pct = startingBidPct;
      }
      return syndicationApi.export({
        channel: selected.code,
        item_ids: itemIds,
        options,
      });
    },
    onSuccess: (data) => {
      setError(null);
      if ("results" in data) {
        const ok = data.results.filter((r) => r.status === "OK").length;
        toast.success(`Synced ${ok}/${data.results.length} listing(s) (${data.status}).`);
        return;
      }
      const job = data;
      const md = typeof job.result?.markdown === "string" ? job.result.markdown : "";
      setMarkdown(md);
      setProofUrl(job.proof_image_url || "");
      setLastArtifactUrl(job.artifact_url || "");
      const ext =
        selected?.code === "HIBID_ZIP"
          ? "zip"
          : selected?.code === "REDDIT_PMSFORSALE"
            ? "md"
            : "csv";
      setLastArtifactName(`${(selected?.code || "export").toLowerCase()}.${ext}`);
      if (job.artifact_url && selected?.code !== "REDDIT_PMSFORSALE") {
        triggerArtifactDownload(job.artifact_url, setNameSafe(selected?.label || "export", ext));
      }
      toast.success(
        selected?.code === "REDDIT_PMSFORSALE"
          ? "Proof post ready — copy Markdown and download the watermarked image."
          : `Exported ${job.row_count} row(s).`
      );
    },
    onError: (err) => setError(errMessage(err)),
  });

  const oauthMut = useMutation({
    mutationFn: async () => {
      const channel = selected?.code === "SHOPIFY" ? "SHOPIFY" : "EBAY";
      return syndicationApi.startOAuth(channel, channel === "SHOPIFY" ? shopDomain : "");
    },
    onSuccess: (data) => {
      if (data.authorize_url) {
        window.location.assign(data.authorize_url);
        return;
      }
      toast.success("Connected.");
      void catalogQuery.refetch();
    },
    onError: (err) => setError(errMessage(err)),
  });

  const busy = previewMut.isPending || exportMut.isPending || oauthMut.isPending;
  const isReddit = selected?.code === "REDDIT_PMSFORSALE";
  const isApi = selected?.kind === "API";
  const needsConnect = Boolean(isApi && selected && selected.connected === false);

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabelledBy={titleId}
      panelClassName="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl"
      portal
    >
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <h2 id={titleId} className="text-lg font-semibold text-slate-100 flex items-center gap-2">
            <Store className="h-5 w-5 text-amber-400" /> Export / List to Channel
          </h2>
          <p className="text-sm text-slate-400 mt-1">
            {itemCount} selected item{itemCount === 1 ? "" : "s"} · preview fees, then export or sync
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
          aria-label="Close"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {catalogQuery.isLoading ? (
        <div className="flex items-center gap-2 text-slate-400 text-sm py-8 justify-center">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading channels…
        </div>
      ) : catalogQuery.isError ? (
        <p className="text-sm text-rose-300">{errMessage(catalogQuery.error)}</p>
      ) : (
        <div className="space-y-4">
          <label className="block">
            <span className="text-xs font-medium text-slate-400 uppercase tracking-wide">Channel</span>
            <select
              value={resolvedChannelCode}
              onChange={(e) => setChannelCode(e.target.value)}
              className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            >
              {channels.map((c) => (
                <option key={c.code} value={c.code} disabled={!c.accessible}>
                  {c.label}
                  {!c.accessible ? ` (requires ${c.required_plan})` : ""}
                  {c.kind === "API" && c.connected === false ? " · not connected" : ""}
                  {c.needs_reauth ? " · reconnect" : ""}
                </option>
              ))}
            </select>
          </label>

          {selected && (
            <p className="text-xs text-slate-400">
              Fee estimate: {selected.fee_note}
              {selected.fee_pct !== "0" ? ` (${selected.fee_pct}% + ${money(selected.fee_fixed)})` : ""}
            </p>
          )}

          {selected?.code === "WHATNOT_CSV" && (
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm">
                <span className="text-xs text-slate-400">Listing type</span>
                <select
                  value={whatnotType}
                  onChange={(e) => setWhatnotType(e.target.value as "AUCTION" | "BUY_IT_NOW")}
                  className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
                >
                  <option value="AUCTION">Auction</option>
                  <option value="BUY_IT_NOW">Buy It Now</option>
                </select>
              </label>
              <label className="block text-sm">
                <span className="text-xs text-slate-400">Starting bid %</span>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={startingBidPct}
                  onChange={(e) => setStartingBidPct(e.target.value)}
                  className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
                />
              </label>
            </div>
          )}

          {isReddit && catalogQuery.data && (
            <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <p className="text-sm font-medium text-slate-200">r/pmsforsale Proof Builder</p>
              <label className="block text-sm">
                <span className="text-xs text-slate-400">Reddit username</span>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="u/your_name"
                  className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
                />
              </label>
              <label className="block text-sm">
                <span className="text-xs text-slate-400">Shipping</span>
                <select
                  value={shippingPreset}
                  onChange={(e) => setShippingPreset(e.target.value)}
                  className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
                >
                  {Object.entries(catalogQuery.data.shipping_presets).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <fieldset>
                <legend className="text-xs text-slate-400 mb-1">Payment methods</legend>
                <div className="flex flex-wrap gap-2">
                  {Object.entries(catalogQuery.data.payment_presets).map(([k, v]) => {
                    const on = paymentPresets.includes(k);
                    return (
                      <button
                        key={k}
                        type="button"
                        onClick={() =>
                          setPaymentPresets((prev) =>
                            on ? prev.filter((p) => p !== k) : [...prev, k]
                          )
                        }
                        className={`px-2.5 py-1 rounded-lg text-xs border ${
                          on
                            ? "bg-amber-500/20 border-amber-500/40 text-amber-200"
                            : "bg-slate-900 border-slate-700 text-slate-400"
                        }`}
                      >
                        {v}
                      </button>
                    );
                  })}
                </div>
              </fieldset>
              <label className="block text-sm">
                <span className="text-xs text-slate-400">Notes (optional)</span>
                <textarea
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  rows={2}
                  className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
                />
              </label>
              <label className="flex items-center gap-2 text-sm text-slate-300">
                <input
                  type="checkbox"
                  checked={includeProof}
                  onChange={(e) => setIncludeProof(e.target.checked)}
                />
                Include watermarked proof PNG
              </label>
            </div>
          )}

          {isApi && (
            <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              {needsConnect || selected?.needs_reauth ? (
                <div className="space-y-2">
                  <p className="text-sm text-amber-200">
                    {selected?.needs_reauth
                      ? "Reconnect this marketplace account."
                      : `Connect ${selected?.label} to push listings.`}
                  </p>
                  {selected?.code === "SHOPIFY" && (
                    <input
                      value={shopDomain}
                      onChange={(e) => setShopDomain(e.target.value)}
                      placeholder="my-store.myshopify.com"
                      className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                    />
                  )}
                  <button
                    type="button"
                    disabled={busy || (selected?.code === "SHOPIFY" && !shopDomain.trim())}
                    onClick={() => oauthMut.mutate()}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-100 text-sm font-medium disabled:opacity-40"
                  >
                    <ExternalLink className="h-4 w-4" />
                    {selected?.needs_reauth ? "Reconnect" : "Connect"} {selected?.label}
                  </button>
                </div>
              ) : (
                <p className="text-xs text-emerald-300/90">Marketplace connected · ready to sync</p>
              )}
              {selected?.code === "SHOPIFY" && selected.connected && (
                <div className="grid grid-cols-2 gap-3">
                  <label className="block text-sm">
                    <span className="text-xs text-slate-400">Pricing mode</span>
                    <select
                      value={pricingMode}
                      onChange={(e) =>
                        setPricingMode(e.target.value as "FIXED" | "SPOT_PLUS_PREMIUM")
                      }
                      className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
                    >
                      <option value="FIXED">Fixed asking price</option>
                      <option value="SPOT_PLUS_PREMIUM">Spot + premium</option>
                    </select>
                  </label>
                  <label className="block text-sm">
                    <span className="text-xs text-slate-400">Premium ($)</span>
                    <input
                      value={premiumAmount}
                      onChange={(e) => setPremiumAmount(e.target.value)}
                      disabled={pricingMode !== "SPOT_PLUS_PREMIUM"}
                      className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 disabled:opacity-40"
                    />
                  </label>
                </div>
              )}
            </div>
          )}

          {preview && (
            <div className="rounded-xl border border-slate-800 overflow-hidden">
              <div className="grid grid-cols-4 gap-2 px-3 py-2 bg-slate-950 text-xs text-slate-400">
                <span>Gross</span>
                <span>Fees</span>
                <span>Net proceeds</span>
                <span>Net profit</span>
              </div>
              <div className="grid grid-cols-4 gap-2 px-3 py-2 text-sm text-slate-100">
                <span>{money(preview.totals.gross)}</span>
                <span>{money(preview.totals.fee)}</span>
                <span>{money(preview.totals.net_proceeds)}</span>
                <span>{money(preview.totals.net_profit)}</span>
              </div>
              <div className="max-h-40 overflow-y-auto border-t border-slate-800">
                {preview.items.map((line) => (
                  <div
                    key={line.item_id}
                    className="grid grid-cols-[1fr_auto_auto] gap-2 px-3 py-1.5 text-xs text-slate-300 border-b border-slate-900 last:border-0"
                  >
                    <span className="truncate">{line.title}</span>
                    <span>{money(line.gross)}</span>
                    <span className="text-slate-500">fee {money(line.fee)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {markdown && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-400 uppercase tracking-wide">
                  Markdown post
                </span>
                <button
                  type="button"
                  className="text-xs text-amber-300 hover:text-amber-200"
                  onClick={async () => {
                    await navigator.clipboard.writeText(markdown);
                    toast.success("Markdown copied.");
                  }}
                >
                  Copy
                </button>
              </div>
              <textarea
                readOnly
                value={markdown}
                rows={8}
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-xs font-mono text-slate-300"
              />
              <div className="flex flex-wrap gap-2">
                {proofUrl && (
                  <a
                    href={proofUrl}
                    download="pmsforsale-proof.png"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 text-xs text-slate-100"
                  >
                    <Download className="h-3.5 w-3.5" /> Proof PNG
                  </a>
                )}
                {lastArtifactUrl && (
                  <button
                    type="button"
                    onClick={() => {
                      if (markdown) saveTextFile(markdown, lastArtifactName || "pmsforsale.md", "text/markdown");
                      else triggerArtifactDownload(lastArtifactUrl, lastArtifactName || "export.md");
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 text-xs text-slate-100"
                  >
                    <Download className="h-3.5 w-3.5" /> Download .md
                  </button>
                )}
              </div>
            </div>
          )}

          {error && (
            <p className="text-sm text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-xl px-3 py-2">
              {error}
            </p>
          )}

          <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
            {!isReddit && (
              <button
                type="button"
                disabled={!selected?.accessible || busy || !itemIds.length}
                onClick={() => previewMut.mutate()}
                className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-medium disabled:opacity-40"
              >
                {previewMut.isPending ? "Previewing…" : "Preview fees"}
              </button>
            )}
            <button
              type="button"
              disabled={
                !selected?.accessible ||
                busy ||
                !itemIds.length ||
                needsConnect ||
                (isReddit && username.trim().length < 2)
              }
              onClick={() => exportMut.mutate()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold disabled:opacity-40"
            >
              {exportMut.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {isReddit
                ? "Generate Proof Post"
                : isApi
                  ? "Sync to channel"
                  : "Export"}
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}

function setNameSafe(label: string, ext: string): string {
  const base = label.replace(/[^a-zA-Z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "export";
  return `${base}.${ext}`;
}
