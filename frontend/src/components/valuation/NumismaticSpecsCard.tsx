import { useState } from "react";
import { Compass, Edit3, Save, ShieldQuestion, X, Ruler } from "lucide-react";
import { getCounterfeitDiagnosticForItem } from "../../data/coinPingProfiles";
import type { CollectionItem } from "../../lib/api";
import {
  ATTRIBUTION_STATUS_LABELS,
  ERROR_CLASSIFICATION_LABELS,
  findSpecificDieMarkerOverlay,
  isEligibleForCoinTriage,
  PMD_TYPE_LABELS,
  type AttributionPatch,
} from "../../lib/attribution";
import { DieMarkerOverlay } from "../numismatics/DieMarkerOverlay";
import { PmdTriageWizard } from "../numismatics/PmdTriageWizard";

interface NumismaticSpecsCardProps {
  item: CollectionItem;
  onSaveSpecs?: (patch: Partial<CollectionItem>) => Promise<void>;
  isSaving?: boolean;
}

const PROVENANCE_BADGE: Record<string, string> = {
  USER: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  STATIC: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  STATIC_CATALOG: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  TRANSITION: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  PCGS: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  NUMISTA: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  AI: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
};

export function NumismaticSpecsCard({ item, onSaveSpecs, isSaving }: NumismaticSpecsCardProps) {
  const [editing, setEditing] = useState(false);
  const [showOverlay, setShowOverlay] = useState(false);
  const [showTriage, setShowTriage] = useState(false);
  const [form, setForm] = useState({
    mint_mark: item.mint_mark || "",
    mintage: item.mintage ? String(item.mintage) : "",
    is_key_date: Boolean(item.is_key_date),
    variety: item.variety || "",
    vam_number: item.vam_number || "",
    fs_number: item.fs_number || "",
    overton_number: item.overton_number || "",
    sheldon_number: item.sheldon_number || "",
    coneca_number: item.coneca_number || "",
    breen_number: item.breen_number || "",
    snow_number: item.snow_number || "",
    attribution_status: item.attribution_status || "UNCHECKED",
    error_classification: item.error_classification || "NONE",
    pmd_type: item.pmd_type || "NONE",
    error_type: item.error_type || "",
    composition: item.composition || "",
    gross_weight_grams: item.gross_weight_grams || "",
    diameter_mm: item.diameter_mm || "",
    thickness_mm: item.thickness_mm || "",
    edge_type: item.edge_type || "",
    designer: item.designer || "",
  });

  function startEdit() {
    setForm({
      mint_mark: item.mint_mark || "",
      mintage: item.mintage ? String(item.mintage) : "",
      is_key_date: Boolean(item.is_key_date),
      variety: item.variety || "",
      vam_number: item.vam_number || "",
      fs_number: item.fs_number || "",
      overton_number: item.overton_number || "",
      sheldon_number: item.sheldon_number || "",
      coneca_number: item.coneca_number || "",
      breen_number: item.breen_number || "",
      snow_number: item.snow_number || "",
      attribution_status: item.attribution_status || "UNCHECKED",
      error_classification: item.error_classification || "NONE",
      pmd_type: item.pmd_type || "NONE",
      error_type: item.error_type || "",
      composition: item.composition || "",
      gross_weight_grams: item.gross_weight_grams || "",
      diameter_mm: item.diameter_mm || "",
      thickness_mm: item.thickness_mm || "",
      edge_type: item.edge_type || "",
      designer: item.designer || "",
    });
    setEditing(true);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    try {
      await onSaveSpecs!({
        mint_mark: form.mint_mark.trim(),
        mintage: form.mintage ? Number(form.mintage) : null,
        is_key_date: form.is_key_date,
        variety: form.variety.trim(),
        vam_number: form.vam_number.trim(),
        fs_number: form.fs_number.trim(),
        overton_number: form.overton_number.trim(),
        sheldon_number: form.sheldon_number.trim(),
        coneca_number: form.coneca_number.trim(),
        breen_number: form.breen_number.trim(),
        snow_number: form.snow_number.trim(),
        attribution_status: form.attribution_status,
        error_classification: form.error_classification,
        pmd_type: form.pmd_type,
        error_type: form.error_type.trim(),
        composition: form.composition.trim(),
        gross_weight_grams: form.gross_weight_grams || null,
        diameter_mm: form.diameter_mm || null,
        thickness_mm: form.thickness_mm || null,
        edge_type: form.edge_type.trim(),
        designer: form.designer.trim(),
      });
      setEditing(false);
    } catch {
      // Keep edit mode open so user can retry or adjust inputs
    }
  }

  async function handleApplyTriage(patch: AttributionPatch) {
    if (!onSaveSpecs) return;
    await onSaveSpecs(patch);
    setShowTriage(false);
  }

  const prov = item.specs_provenance || {};
  const catalogEntries = Object.entries(item.catalog_numbers || {});
  const attrs = (item.attributes || {}) as Record<string, any>;
  const auth = attrs.authentication || attrs.specs?.authentication;
  const localCounterfeit = getCounterfeitDiagnosticForItem(item);
  const counterfeitAlert = auth?.counterfeit_alert || localCounterfeit;
  const storageFit = attrs.storage_fit || attrs.specs?.storage_fit;
  const serialAnalysis = attrs.serial_analysis || attrs.specs?.serial_analysis;

  const rows: { key: string; label: string; value: string | null }[] = [
    { key: "mint_mark", label: "Mint Mark", value: item.mint_mark || null },
    {
      key: "mintage",
      label: "Mintage",
      value: item.mintage ? item.mintage.toLocaleString() : null,
    },
    {
      key: "is_key_date",
      label: "Key Date Tier",
      value:
        item.key_date_tier && item.key_date_tier !== "COMMON"
          ? item.key_date_tier.replace(/_/g, " ")
          : item.is_key_date
            ? "KEY DATE"
            : null,
    },
    {
      key: "survival_estimate_total",
      label: "Survival (Estimate — Total)",
      value: item.survival_estimate_total
        ? `${item.survival_estimate_total.toLocaleString()} (Estimate${(item as unknown as { estimate_source?: string }).estimate_source ? ` · ${(item as unknown as { estimate_source?: string }).estimate_source}` : ""})`
        : null,
    },
    {
      key: "survival_estimate_ms65",
      label: "Survival (Estimate — MS-65)",
      value: item.survival_estimate_ms65
        ? `${item.survival_estimate_ms65.toLocaleString()} (Estimate${(item as unknown as { estimate_source?: string }).estimate_source ? ` · ${(item as unknown as { estimate_source?: string }).estimate_source}` : ""})`
        : null,
    },
    {
      key: "conditional_rarity_ratio",
      label: "MS-65 / Mintage Ratio",
      value:
        item.survival_estimate_ms65 && item.mintage
          ? `${((item.survival_estimate_ms65 / item.mintage) * 100).toFixed(4)}%`
          : null,
    },
    {
      key: "cert_population",
      label: "Cert Population",
      value:
        item.cert_population !== undefined && item.cert_population !== null
          ? `${item.cert_population.toLocaleString()}${
              item.cert_population_higher !== undefined && item.cert_population_higher !== null
                ? ` (${item.cert_population_higher.toLocaleString()} higher)`
                : ""
            }`
          : null,
    },
    {
      key: "transition_variant",
      label: "Transition Variant",
      value: item.transition_variant ? item.transition_variant.replace(/_/g, " ") : null,
    },
    { key: "variety", label: "Variety / VAM", value: item.variety || null },
    { key: "vam_number", label: "VAM #", value: item.vam_number || null },
    { key: "fs_number", label: "FS #", value: item.fs_number || null },
    { key: "overton_number", label: "Overton #", value: item.overton_number || null },
    { key: "sheldon_number", label: "Sheldon #", value: item.sheldon_number || null },
    { key: "coneca_number", label: "CONECA #", value: item.coneca_number || null },
    { key: "breen_number", label: "Breen #", value: item.breen_number || null },
    { key: "snow_number", label: "Snow #", value: item.snow_number || null },
    {
      key: "attribution_status",
      label: "Attribution Status",
      value:
        item.attribution_status && item.attribution_status !== "UNCHECKED"
          ? ATTRIBUTION_STATUS_LABELS[item.attribution_status] || item.attribution_status
          : null,
    },
    {
      key: "error_classification",
      label: "Error Classification",
      value:
        item.error_classification && item.error_classification !== "NONE"
          ? ERROR_CLASSIFICATION_LABELS[item.error_classification] || item.error_classification
          : null,
    },
    {
      key: "pmd_type",
      label: "PMD Type",
      value:
        item.pmd_type && item.pmd_type !== "NONE"
          ? PMD_TYPE_LABELS[item.pmd_type] || item.pmd_type
          : null,
    },
    { key: "error_type", label: "Error Type", value: item.error_type || null },
    { key: "composition", label: "Composition", value: item.composition || null },
    {
      key: "gross_weight_grams",
      label: "Gross Weight",
      value: item.gross_weight_grams ? `${Number(item.gross_weight_grams).toFixed(2)} g` : null,
    },
    {
      key: "diameter_mm",
      label: "Diameter",
      value: item.diameter_mm ? `${Number(item.diameter_mm).toFixed(2)} mm` : null,
    },
    {
      key: "thickness_mm",
      label: "Thickness",
      value: item.thickness_mm ? `${Number(item.thickness_mm).toFixed(2)} mm` : null,
    },
    { key: "edge_type", label: "Edge", value: item.edge_type || null },
    { key: "designer", label: "Designer", value: item.designer || null },
  ];

  const itemCatalogCode =
    item.fs_number ||
    item.vam_number ||
    item.overton_number ||
    item.sheldon_number ||
    item.coneca_number;
  const specificOverlay = findSpecificDieMarkerOverlay({
    series: item.series,
    title: item.title,
    year: item.year,
    mintMark: item.mint_mark,
    catalogCode: itemCatalogCode,
  });
  const canTriage = Boolean(onSaveSpecs) && isEligibleForCoinTriage(item);

  return (
    <div className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Ruler className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-slate-100 tracking-wide uppercase">
            Numismatic Specifications
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {specificOverlay && (
            <button
              type="button"
              onClick={() => setShowOverlay((v) => !v)}
              className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-amber-300 transition"
            >
              <Compass className="h-3.5 w-3.5" /> {showOverlay ? "Hide Markers" : "Die Markers"}
            </button>
          )}
          {canTriage && (
            <button
              type="button"
              onClick={() => setShowTriage((v) => !v)}
              className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-amber-300 transition"
            >
              <ShieldQuestion className="h-3.5 w-3.5" /> {showTriage ? "Hide Triage" : "PMD Triage"}
            </button>
          )}
          {onSaveSpecs &&
            (!editing ? (
              <button
                type="button"
                onClick={startEdit}
                className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-amber-300 transition"
              >
                <Edit3 className="h-3.5 w-3.5" /> Edit Specs
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setEditing(false)}
                className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-slate-200 transition"
              >
                <X className="h-3.5 w-3.5" /> Cancel
              </button>
            ))}
        </div>
      </div>

      {showOverlay && specificOverlay && (
        <DieMarkerOverlay
          overlay={specificOverlay}
          series={item.series}
          title={item.title}
          year={item.year}
          mintMark={item.mint_mark}
          catalogCode={itemCatalogCode}
          obverseImageUrl={item.photos?.find((p) => p.label === "OBVERSE")?.url || item.primary_photo_url}
          reverseImageUrl={item.photos?.find((p) => p.label === "REVERSE")?.url || null}
        />
      )}

      {showTriage && canTriage && (
        <PmdTriageWizard
          seriesHint={item.series || item.title}
          itemTitle={item.title}
          knownVarietyTitle={specificOverlay?.title || null}
          onApplyOutcome={handleApplyTriage}
          onClose={() => setShowTriage(false)}
        />
      )}

      {editing ? (
        <form onSubmit={handleSubmit} className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <label className="block sm:col-span-2">
            <span className="text-slate-400 block mb-1">Key Date</span>
            <input
              type="checkbox"
              checked={form.is_key_date}
              onChange={(e) => setForm((f) => ({ ...f, is_key_date: e.target.checked }))}
              className="rounded border-slate-700 bg-slate-950 text-amber-500 focus:ring-amber-500/40"
            />
            <span className="ml-2 text-slate-300">Flag as key / semi-key date</span>
          </label>
          {(
            [
              ["mint_mark", "Mint Mark", "text"],
              ["mintage", "Mintage", "number"],
              ["variety", "Variety / VAM", "text"],
              ["vam_number", "VAM #", "text"],
              ["fs_number", "FS #", "text"],
              ["overton_number", "Overton #", "text"],
              ["sheldon_number", "Sheldon #", "text"],
              ["coneca_number", "CONECA #", "text"],
              ["breen_number", "Breen #", "text"],
              ["snow_number", "Snow #", "text"],
              ["error_type", "Error Type", "text"],
              ["composition", "Composition", "text"],
              ["gross_weight_grams", "Gross Weight (g)", "number"],
              ["diameter_mm", "Diameter (mm)", "number"],
              ["thickness_mm", "Thickness (mm)", "number"],
              ["edge_type", "Edge Type", "text"],
              ["designer", "Designer", "text"],
            ] as const
          ).map(([field, label, type]) => (
            <label key={field} className="block">
              <span className="text-slate-400 block mb-1">{label}</span>
              <input
                type={type}
                step={type === "number" ? "any" : undefined}
                value={String(form[field] ?? "")}
                onChange={(e) => setForm((f) => ({ ...f, [field]: e.target.value }))}
                className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-slate-100 focus:border-amber-500/60 focus:outline-none"
              />
            </label>
          ))}
          <div className="sm:col-span-2 flex justify-end pt-1">
            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold transition disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {isSaving ? "Saving..." : "Save Specs"}
            </button>
          </div>
        </form>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2.5 text-sm">
          {rows.map(({ key, label, value }) => {
            const source = prov[key];
            return (
              <div key={key} className="flex items-center justify-between border-b border-slate-800/60 pb-1.5">
                <span className="text-slate-400 text-xs">{label}</span>
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-xs text-slate-100">{value || "—"}</span>
                  {source && value && (
                    <span
                      className={`px-1.5 py-0.2 rounded text-[10px] border ${
                        PROVENANCE_BADGE[source] || "bg-slate-800 text-slate-400 border-slate-700"
                      }`}
                    >
                      {source}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
          {catalogEntries.length > 0 && (
            <div className="sm:col-span-2 flex flex-wrap items-center gap-2 pt-1">
              <span className="text-xs text-slate-400">Catalog Refs:</span>
              {catalogEntries.map(([cat, num]) => (
                <span
                  key={cat}
                  className="px-2 py-0.5 rounded-md bg-slate-950 border border-slate-800 text-xs font-mono text-slate-200"
                >
                  {cat} #{num}
                </span>
              ))}
            </div>
          )}
          {(storageFit?.pvc_risk || attrs.pvc_risk) && (
            <div className="sm:col-span-2 rounded-xl p-3 bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs">
              <span className="font-semibold block mb-0.5">⚠️ PVC Flip Preservation Alert:</span>
              {storageFit?.flip_fit?.preservation_alert ||
                "Soft PVC/vinyl flips can leach plasticizers over time. Re-house into archival Mylar (Saflip) or an Air-Tite capsule."}
            </div>
          )}
          {counterfeitAlert && (
            <div
              className="sm:col-span-2 rounded-xl p-3 bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs space-y-1"
              data-testid="numismatic-counterfeit-card"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-rose-300">
                  ⚠️ High Risk Counterfeit Checklist: {counterfeitAlert.target}
                </span>
                <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-[10px] font-bold text-rose-300">
                  {counterfeitAlert.risk_level} Risk
                </span>
              </div>
              {Array.isArray(counterfeitAlert.common_fakes) && counterfeitAlert.common_fakes.length > 0 && (
                <p className="text-[11px] text-rose-200/80">
                  <span className="font-semibold">Common fakes:</span> {counterfeitAlert.common_fakes.join(" · ")}
                </p>
              )}
              {Array.isArray(counterfeitAlert.diagnostics) && counterfeitAlert.diagnostics.length > 0 && (
                <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-rose-100/90">
                  {counterfeitAlert.diagnostics.map((d: string, i: number) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {(auth?.ping_specs || storageFit || serialAnalysis) && (
            <div className="sm:col-span-2 flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800/80">
              {auth?.ping_specs && (
                <span className="px-2 py-0.5 rounded-md bg-amber-500/10 border border-amber-500/30 text-[11px] font-mono text-amber-300">
                  Ping: {auth.ping_specs.f1_fundamental_hz} Hz (±{auth.ping_specs.tolerance_pct}%)
                </span>
              )}
              {storageFit?.air_tite_capsule && (
                <span className="px-2 py-0.5 rounded-md bg-sky-500/10 border border-sky-500/30 text-[11px] font-mono text-sky-300">
                  Capsule: Air-Tite {storageFit.air_tite_capsule.model}
                </span>
              )}
              {storageFit?.tube_od_family?.tube_model && (
                <span className="px-2 py-0.5 rounded-md bg-sky-500/10 border border-sky-500/30 text-[11px] font-mono text-sky-200">
                  Tube: {storageFit.tube_od_family.tube_model}
                </span>
              )}
              {storageFit?.multi_brand_capsules?.lighthouse_caps?.series && (
                <span className="px-2 py-0.5 rounded-md bg-cyan-500/10 border border-cyan-500/30 text-[11px] font-mono text-cyan-300">
                  Lighthouse: {storageFit.multi_brand_capsules.lighthouse_caps.series}
                </span>
              )}
              {storageFit?.flip_fit?.window_fit?.label && (
                <span className="px-2 py-0.5 rounded-md bg-slate-700/60 border border-slate-600 text-[11px] font-mono text-slate-200">
                  2x2 Flip: {storageFit.flip_fit.window_fit.label}
                </span>
              )}
              {storageFit?.bar_capsule_fit?.capsule && (
                <span className="px-2 py-0.5 rounded-md bg-sky-500/10 border border-sky-500/30 text-[11px] font-mono text-sky-300">
                  Bar Capsule: {storageFit.bar_capsule_fit.capsule}
                </span>
              )}
              {storageFit?.bar_holder?.label && (
                <span className="px-2 py-0.5 rounded-md bg-indigo-500/10 border border-indigo-500/30 text-[11px] font-mono text-indigo-300">
                  Bar Holder: {storageFit.bar_holder.label}
                </span>
              )}
              {serialAnalysis?.is_star_note && (
                <span className="px-2 py-0.5 rounded-md bg-indigo-500/10 border border-indigo-500/30 text-[11px] font-mono text-indigo-300">
                  ★ Star Note {serialAnalysis.frb_bank ? `(${serialAnalysis.frb_bank})` : ""}
                </span>
              )}
              {Array.isArray(serialAnalysis?.patterns) && serialAnalysis.patterns.length > 0 && (
                <span className="px-2 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-500/30 text-[11px] font-mono text-emerald-300">
                  Fancy: {serialAnalysis.patterns.join(", ")}
                </span>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

