import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, ExternalLink, Pause, Play, Share2, Trash2, X } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";
import {
  ApiError,
  api,
  isPlanLimitError,
  type ContainerNode,
  type Showcase,
  type ShowcaseInput,
  type ShowcaseScopeType,
} from "../../lib/api";
import { Modal } from "../Modal";
import { useToast } from "../ToastProvider";

export interface ShowcaseScopeDefault {
  scope_type: ShowcaseScopeType;
  scope_id_or_tag?: string;
  title?: string;
}

interface ShowcaseManagerModalProps {
  open: boolean;
  onClose: () => void;
  canEdit: boolean;
  defaultScope?: ShowcaseScopeDefault;
}

export const SHOWCASES_QUERY_KEY = ["showcases"] as const;

function flattenContainers(
  nodes: ContainerNode[],
  depth = 0,
): Array<{ id: string; label: string }> {
  const out: Array<{ id: string; label: string }> = [];
  for (const n of nodes) {
    out.push({ id: n.id, label: `${"— ".repeat(depth)}${n.name}` });
    if (n.children?.length) out.push(...flattenContainers(n.children, depth + 1));
  }
  return out;
}

export function showcaseUrl(showcase: Pick<Showcase, "public_path">): string {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  return `${origin}${showcase.public_path}`;
}

function Toggle({
  id,
  label,
  hint,
  checked,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  checked: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <label htmlFor={id} className="flex items-start gap-2.5 text-sm cursor-pointer">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 rounded border-slate-700 bg-slate-950 text-amber-500"
      />
      <span>
        <span className="block font-medium text-slate-100">{label}</span>
        <span className="block text-xs text-slate-400">{hint}</span>
      </span>
    </label>
  );
}

export function ShowcaseManagerModal({
  open,
  onClose,
  canEdit,
  defaultScope,
}: ShowcaseManagerModalProps) {
  const qc = useQueryClient();
  const toast = useToast();
  const uid = useId();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [scopeType, setScopeType] = useState<ShowcaseScopeType>("VAULT");
  const [containerId, setContainerId] = useState("");
  const [tag, setTag] = useState("");
  const [customSlug, setCustomSlug] = useState("");
  const [showMarketValue, setShowMarketValue] = useState(true);
  const [showCostBasis, setShowCostBasis] = useState(false);
  const [maskCerts, setMaskCerts] = useState(true);
  const [allowInquiries, setAllowInquiries] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const defaultType = defaultScope?.scope_type ?? "VAULT";
  const defaultValue = defaultScope?.scope_id_or_tag ?? "";
  const defaultTitle = defaultScope?.title ?? "";
  useEffect(() => {
    if (!open) return;
    setFormError(null);
    setUpgradeNeeded(false);
    setScopeType(defaultType);
    setContainerId(defaultType === "CONTAINER" ? defaultValue : "");
    setTag(defaultType === "TAG" ? defaultValue : "");
    setTitle(defaultTitle);
  }, [open, defaultType, defaultValue, defaultTitle]);

  const showcasesQuery = useQuery({
    queryKey: SHOWCASES_QUERY_KEY,
    queryFn: api.listShowcases,
    enabled: open && canEdit,
  });
  const containersQuery = useQuery({
    queryKey: ["containers"],
    queryFn: api.getContainers,
    enabled: open && canEdit,
  });
  const containerOptions = flattenContainers(containersQuery.data ?? []);

  const createMut = useMutation({
    mutationFn: (payload: ShowcaseInput) => api.createShowcase(payload),
    onSuccess: () => {
      setTitle("");
      setDescription("");
      setCustomSlug("");
      setFormError(null);
      setUpgradeNeeded(false);
      qc.invalidateQueries({ queryKey: SHOWCASES_QUERY_KEY });
      toast.success("Showcase link created.");
    },
    onError: (err: Error) => {
      setFormError(err.message || "Failed to create showcase.");
      setUpgradeNeeded(isPlanLimitError(err));
    },
  });

  const toggleMut = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      api.updateShowcase(id, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: SHOWCASES_QUERY_KEY }),
    onError: (err: Error) => {
      setUpgradeNeeded(err instanceof ApiError && err.status === 402);
      toast.error(err.message || "Failed to update showcase.");
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteShowcase(id),
    onSuccess: () => {
      setConfirmDeleteId(null);
      qc.invalidateQueries({ queryKey: SHOWCASES_QUERY_KEY });
      toast.info("Showcase link revoked.");
    },
    onError: (err: Error) => toast.error(err.message || "Failed to delete showcase."),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (!title.trim()) {
      setFormError("Give your showcase a title.");
      return;
    }
    if (scopeType === "CONTAINER" && !containerId) {
      setFormError("Choose a container to showcase.");
      return;
    }
    if (scopeType === "TAG" && !tag.trim()) {
      setFormError("Enter a tag to showcase.");
      return;
    }
    createMut.mutate({
      title: title.trim(),
      description: description.trim(),
      scope_type: scopeType,
      scope_id_or_tag: scopeType === "CONTAINER" ? containerId : scopeType === "TAG" ? tag.trim() : "",
      slug: customSlug.trim() ? customSlug.trim().toLowerCase() : null,
      show_market_value: showMarketValue,
      show_cost_basis: showCostBasis,
      mask_cert_numbers: maskCerts,
      allow_inquiries: allowInquiries,
    });
  }

  async function copyLink(showcase: Showcase) {
    try {
      await navigator.clipboard.writeText(showcaseUrl(showcase));
      setCopiedId(showcase.id);
      window.setTimeout(() => setCopiedId((cur) => (cur === showcase.id ? null : cur)), 2000);
    } catch {
      toast.error("Could not copy the link. Select and copy it manually.");
    }
  }

  const showcases = showcasesQuery.data ?? [];
  const inputCls =
    "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-600";

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabel="Public showcase links"
      panelClassName="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl"
    >
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <h2 className="text-lg font-bold flex items-center gap-2">
            <Share2 className="h-4 w-4 text-amber-400" /> Public Showcase Links
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Share an unlisted, read-only gallery. Cost basis, storage locations, and owner details never
            leave the server unless you opt in (locations and owner email are never shared).
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close showcase manager"
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {!canEdit ? (
        <p className="text-sm text-slate-400">
          Only vault Owners and Editors can manage showcase links.
        </p>
      ) : (
        <div className="space-y-5">
          <section aria-label="Existing showcases" className="space-y-2">
            {showcasesQuery.isLoading && <p className="text-xs text-slate-400">Loading showcases…</p>}
            {showcasesQuery.isError && (
              <p role="alert" className="text-xs text-rose-300">
                {(showcasesQuery.error as Error)?.message || "Unable to load showcases."}
              </p>
            )}
            {!showcasesQuery.isLoading && !showcasesQuery.isError && showcases.length === 0 && (
              <p className="text-xs text-slate-500">No showcase links yet.</p>
            )}
            {showcases.map((sc) => (
              <div
                key={sc.id}
                className="rounded-xl bg-slate-950 border border-slate-800 p-3 space-y-2 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-slate-100 truncate">{sc.title}</div>
                    <div className="text-slate-400">
                      {sc.scope_label} • {sc.view_count} views • {sc.inquiry_count} inquiries
                    </div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full border ${
                      sc.is_live
                        ? "border-emerald-500/40 text-emerald-300 bg-emerald-500/10"
                        : "border-slate-700 text-slate-400"
                    }`}
                  >
                    {sc.is_live ? "Live" : sc.is_active ? "Expired" : "Paused"}
                  </span>
                </div>
                <div className="font-mono text-[11px] text-slate-300 break-all">{showcaseUrl(sc)}</div>
                <div className="flex flex-wrap gap-1.5 text-[11px] text-slate-400">
                  <span>Market value: {sc.show_market_value ? "shown" : "hidden"}</span>
                  <span>• Cost basis: {sc.show_cost_basis ? "shown" : "hidden"}</span>
                  <span>• Cert #: {sc.mask_cert_numbers ? "masked" : "full"}</span>
                  <span>• Inquiries: {sc.allow_inquiries ? "on" : "off"}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void copyLink(sc)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 hover:border-amber-500/40 text-slate-200"
                  >
                    {copiedId === sc.id ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                    {copiedId === sc.id ? "Copied" : `Copy link for ${sc.title}`}
                  </button>
                  <a
                    href={sc.public_path}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 hover:border-amber-500/40 text-slate-200"
                  >
                    <ExternalLink className="h-3.5 w-3.5" /> Open
                  </a>
                  <button
                    type="button"
                    disabled={toggleMut.isPending}
                    onClick={() => toggleMut.mutate({ id: sc.id, is_active: !sc.is_active })}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 hover:border-amber-500/40 text-slate-200 disabled:opacity-50"
                  >
                    {sc.is_active ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                    {sc.is_active ? `Pause ${sc.title}` : `Resume ${sc.title}`}
                  </button>
                  {confirmDeleteId === sc.id ? (
                    <>
                      <button
                        type="button"
                        disabled={deleteMut.isPending}
                        onClick={() => deleteMut.mutate(sc.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-semibold disabled:opacity-50"
                      >
                        Confirm revoke
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-2.5 py-1 rounded-lg border border-slate-700 text-slate-300"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(sc.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-rose-500/30 text-rose-300 hover:bg-rose-500/10"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Revoke {sc.title}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </section>

          <form onSubmit={handleSubmit} aria-label="Create showcase" className="space-y-3 border-t border-slate-800 pt-4">
            <h3 className="text-sm font-semibold text-slate-200">Create a showcase</h3>
            <div>
              <label htmlFor={`${uid}-title`} className="block text-xs text-slate-400 mb-1">
                Title
              </label>
              <input
                id={`${uid}-title`}
                value={title}
                maxLength={120}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Dansco 7070 Album"
                className={inputCls}
              />
            </div>
            <div>
              <label htmlFor={`${uid}-desc`} className="block text-xs text-slate-400 mb-1">
                Description (optional)
              </label>
              <textarea
                id={`${uid}-desc`}
                value={description}
                maxLength={500}
                rows={2}
                onChange={(e) => setDescription(e.target.value)}
                className={inputCls}
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor={`${uid}-scope`} className="block text-xs text-slate-400 mb-1">
                  What to share
                </label>
                <select
                  id={`${uid}-scope`}
                  value={scopeType}
                  onChange={(e) => setScopeType(e.target.value as ShowcaseScopeType)}
                  className={inputCls}
                >
                  <option value="VAULT">Entire vault</option>
                  <option value="CONTAINER">A container (and its children)</option>
                  <option value="TAG">Items with a tag</option>
                </select>
              </div>
              {scopeType === "CONTAINER" && (
                <div>
                  <label htmlFor={`${uid}-container`} className="block text-xs text-slate-400 mb-1">
                    Container
                  </label>
                  <select
                    id={`${uid}-container`}
                    value={containerId}
                    onChange={(e) => setContainerId(e.target.value)}
                    className={inputCls}
                  >
                    <option value="">Select a container…</option>
                    {containerOptions.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              {scopeType === "TAG" && (
                <div>
                  <label htmlFor={`${uid}-tag`} className="block text-xs text-slate-400 mb-1">
                    Tag
                  </label>
                  <input
                    id={`${uid}-tag`}
                    value={tag}
                    maxLength={64}
                    onChange={(e) => setTag(e.target.value)}
                    className={inputCls}
                  />
                </div>
              )}
            </div>

            <fieldset className="space-y-2.5 rounded-xl border border-slate-800 p-3">
              <legend className="px-1 text-xs font-semibold text-amber-300">Privacy redaction</legend>
              <Toggle
                id={`${uid}-mv`}
                label="Show market value"
                hint="Per-item estimated value is included in the public data."
                checked={showMarketValue}
                onChange={setShowMarketValue}
              />
              <Toggle
                id={`${uid}-cost`}
                label="Show cost basis"
                hint="Off by default. When off, purchase and sold prices are removed from the API response."
                checked={showCostBasis}
                onChange={setShowCostBasis}
              />
              <Toggle
                id={`${uid}-cert`}
                label="Mask cert numbers"
                hint="Show only the last 4 digits (****4821) and hide slab label photos."
                checked={maskCerts}
                onChange={setMaskCerts}
              />
              <Toggle
                id={`${uid}-inq`}
                label="Allow inquiries / offers (Plus)"
                hint="Visitors can message you; your email address stays private."
                checked={allowInquiries}
                onChange={setAllowInquiries}
              />
              <p className="text-[11px] text-slate-500">
                Container names, storage locations, notes, vendors, and your email are always removed.
              </p>
            </fieldset>

            <div>
              <label htmlFor={`${uid}-slug`} className="block text-xs text-slate-400 mb-1">
                Custom link name (Plus, optional)
              </label>
              <input
                id={`${uid}-slug`}
                value={customSlug}
                maxLength={63}
                onChange={(e) => setCustomSlug(e.target.value)}
                placeholder="my-morgan-dollars"
                className={inputCls}
              />
            </div>

            {formError && (
              <div role="alert" className="text-xs text-rose-300">
                {formError}
                {upgradeNeeded && (
                  <>
                    {" "}
                    <a href="/settings?tab=billing" className="underline text-amber-300">
                      Upgrade your plan
                    </a>
                  </>
                )}
              </div>
            )}

            <button
              type="submit"
              disabled={createMut.isPending}
              className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold disabled:opacity-50"
            >
              {createMut.isPending ? "Creating…" : "Create showcase link"}
            </button>
          </form>
        </div>
      )}
    </Modal>
  );
}
