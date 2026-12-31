import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, FlaskConical, ListPlus, Plus, RefreshCw, Trash2, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Modal } from "../components/Modal";
import { SignedImage } from "../components/SignedImage";
import { useToast } from "../components/ToastProvider";
import { WhatIfModal } from "../components/registry/WhatIfModal";
import {
  ApiError,
  api,
  getActiveWorkspaceId,
  type RegistryAlbumDetail,
  type RegistrySlot,
  type UserWorkspace,
} from "../lib/api";
import {
  CUSTOM_SLOT_HELP,
  TEMPLATE_SECTION_LABELS,
  TEMPLATE_SUBCATEGORY_LABELS,
  gradeBadgeText,
  groupTemplatesBySection,
  groupTemplatesBySubcategory,
  parseCustomSlots,
  templateSectionKey,
  templateSubcategoryKey,
} from "../lib/registryView";
import { useWorkspacePermissions } from "../lib/workspaceContext";

const FIELD =
  "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";

export function AlbumsPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace } = {}) {
  const { workspace, canEdit } = useWorkspacePermissions(activeWorkspace);
  const wsId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const qc = useQueryClient();
  const toast = useToast();

  const albumsKey = ["albums", wsId];
  const suggestionsKey = ["registry-template-suggestions", wsId];
  const albumsQuery = useQuery({ queryKey: albumsKey, queryFn: api.listAlbums });
  const templatesQuery = useQuery({ queryKey: ["registry-templates"], queryFn: api.listRegistryTemplates });
  const suggestionsQuery = useQuery({
    queryKey: suggestionsKey,
    queryFn: () => api.listRegistryTemplateSuggestions?.() ?? Promise.resolve([]),
  });

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<"template" | "custom">("template");
  const [templateId, setTemplateId] = useState("");
  const [templateSection, setTemplateSection] = useState("ALL");
  const [templateSubcategory, setTemplateSubcategory] = useState("ALL");
  const [templateSearch, setTemplateSearch] = useState("");
  const [name, setName] = useState("");
  const [customText, setCustomText] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);
  const [whatIfOpen, setWhatIfOpen] = useState(false);
  const [pickerSlot, setPickerSlot] = useState<RegistrySlot | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const albums = albumsQuery.data ?? [];
  const templates = templatesQuery.data ?? [];
  const suggestions = suggestionsQuery.data ?? [];
  const sectionGroups = groupTemplatesBySection(templates);
  const activeSectionTemplates =
    templateSection === "ALL"
      ? templates
      : templates.filter((t) => templateSectionKey(t) === templateSection);
  const activeSubGroups =
    templateSection === "ALL" ? [] : groupTemplatesBySubcategory(activeSectionTemplates);
  const showSubFilter = activeSubGroups.length > 1;
  const searchTerm = templateSearch.trim().toLowerCase();
  const filteredTemplates = activeSectionTemplates
    .filter((t) => {
      if (
        showSubFilter &&
        templateSubcategory !== "ALL" &&
        templateSubcategoryKey(t) !== templateSubcategory
      ) {
        return false;
      }
      if (!searchTerm) return true;
      const secLabel = TEMPLATE_SECTION_LABELS[templateSectionKey(t)] ?? "";
      const catLabel = TEMPLATE_SUBCATEGORY_LABELS[templateSubcategoryKey(t)] ?? "";
      return `${t.name} ${t.description} ${secLabel} ${catLabel}`.toLowerCase().includes(searchTerm);
    })
    .sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
  const filteredSectionGroups = groupTemplatesBySection(filteredTemplates);
  const filteredSubGroups = groupTemplatesBySubcategory(filteredTemplates);
  const dropdownGroups =
    templateSection === "ALL"
      ? filteredSectionGroups
      : templateSubcategory === "ALL" && filteredSubGroups.length > 1
        ? filteredSubGroups
        : null;
  const selectedTemplate = templates.find((t) => t.id === templateId);

  useEffect(() => {
    if (albums.length === 0) {
      if (selectedId !== null) setSelectedId(null);
    } else if (!selectedId || !albums.some((a) => a.id === selectedId)) {
      setSelectedId(albums[0].id);
    }
  }, [albums, selectedId]);

  const detailKey = ["album", wsId, selectedId];
  const detailQuery = useQuery({
    queryKey: detailKey,
    queryFn: () => api.getAlbum(selectedId as string),
    enabled: Boolean(selectedId),
  });
  const album: RegistryAlbumDetail | undefined = detailQuery.data;

  function applyDetail(detail: RegistryAlbumDetail) {
    qc.setQueryData(["album", wsId, detail.id], detail);
    qc.invalidateQueries({ queryKey: albumsKey });
    qc.invalidateQueries({ queryKey: suggestionsKey });
  }

  const createAlbum = useMutation({
    mutationFn: api.createAlbum,
    onSuccess: (detail) => {
      setFormError(null);
      setUpgradeNeeded(false);
      setName("");
      setCustomText("");
      applyDetail(detail);
      setSelectedId(detail.id);
      toast.success(`Album "${detail.name}" created.`);
    },
    onError: (err: Error) => {
      setFormError(err.message || "Failed to create album.");
      setUpgradeNeeded(err instanceof ApiError && err.status === 402);
    },
  });

  const autoMatch = useMutation({
    mutationFn: (id: string) => api.autoMatchAlbum(id),
    onSuccess: (detail) => {
      applyDetail(detail);
      toast.success("Auto-match complete.");
    },
    onError: (err: Error) => toast.error(err.message || "Auto-match failed."),
  });

  const removeAlbum = useMutation({
    mutationFn: (id: string) => api.deleteAlbum(id),
    onSuccess: () => {
      setConfirmDelete(false);
      setSelectedId(null);
      qc.invalidateQueries({ queryKey: albumsKey });
      toast.info("Album deleted.");
    },
    onError: (err: Error) => {
      setConfirmDelete(false);
      toast.error(err.message || "Failed to delete album.");
    },
  });

  const assignSlot = useMutation({
    mutationFn: ({ position, itemId }: { position: number; itemId: string | null }) =>
      api.assignAlbumSlot(selectedId as string, position, itemId),
    onSuccess: (detail) => {
      setPickerSlot(null);
      applyDetail(detail);
    },
    onError: (err: Error) => toast.error(err.message || "Failed to update slot."),
  });

  const addMissing = useMutation({
    mutationFn: (id: string) => api.addMissingSlotsToWantList(id),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["want-items"] });
      toast.success(
        res.created > 0
          ? `Added ${res.created} missing slot${res.created === 1 ? "" : "s"} to your Want-List.`
          : "Every missing slot is already on your Want-List."
      );
    },
    onError: (err: Error) => toast.error(err.message || "Failed to add missing slots."),
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (mode === "template") {
      if (!templateId) {
        setFormError("Choose a template.");
        return;
      }
      createAlbum.mutate({ template_id: templateId, name: name.trim() || undefined });
      return;
    }
    if (!name.trim()) {
      setFormError("Give your custom set a name.");
      return;
    }
    const { slots, errors } = parseCustomSlots(customText);
    if (errors.length > 0) {
      setFormError(errors[0]);
      return;
    }
    if (slots.length === 0) {
      setFormError("Add at least one slot.");
      return;
    }
    createAlbum.mutate({ name: name.trim(), custom_slots: slots });
  }

  const summary = album?.summary;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <BookOpen className="h-6 w-6 text-amber-400" /> Albums &amp; Registry
        </h1>
        <p className="text-sm text-slate-400">
          Track set completion across PCGS, NGC, CACG, ANACS, PMG, PSA, BGS, CGC and raw holdings without moving anything
          out of your containers.
        </p>
      </div>

      {canEdit && suggestions.length > 0 && (
        <section
          aria-label="Suggested for your vault"
          className="p-4 rounded-2xl bg-amber-500/5 border border-amber-500/25 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
              Suggested for Your Vault
            </h2>
            <span className="text-[11px] text-slate-400">
              Auto-matches your existing items into slots
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {suggestions.map((s) => (
              <div
                key={s.template_id}
                className="flex items-center justify-between gap-3 rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-100 truncate">{s.name}</div>
                  <div className="text-xs text-slate-400">
                    {s.matched_count} of {s.slot_count} in vault ({s.completion_pct}%)
                  </div>
                </div>
                <button
                  type="button"
                  disabled={createAlbum.isPending}
                  onClick={() =>
                    createAlbum.mutate({
                      name: s.name,
                      template_id: s.template_id,
                      auto_match: true,
                    })
                  }
                  className="shrink-0 px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
                >
                  Start Album
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {canEdit && (
        <form
          onSubmit={handleCreate}
          aria-label="Create album"
          className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-3"
        >
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Album source">
            {(["template", "custom"] as const).map((m) => (
              <button
                key={m}
                type="button"
                aria-pressed={mode === m}
                onClick={() => setMode(m)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                  mode === m
                    ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                    : "border-slate-700 text-slate-400 hover:text-slate-100"
                }`}
              >
                {m === "template" ? "From template" : "Custom Set Builder"}
              </button>
            ))}
          </div>
          {mode === "template" && sectionGroups.length > 0 && (
            <div className="space-y-2.5">
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Template section filter">
                <button
                  type="button"
                  aria-pressed={templateSection === "ALL"}
                  onClick={() => {
                    setTemplateSection("ALL");
                    setTemplateSubcategory("ALL");
                  }}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold border ${
                    templateSection === "ALL"
                      ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                      : "border-slate-700 text-slate-300 hover:text-slate-100"
                  }`}
                >
                  All ({templates.length})
                </button>
                {sectionGroups.map((group) => (
                  <button
                    key={group.key}
                    type="button"
                    aria-pressed={templateSection === group.key}
                    onClick={() => {
                      setTemplateSection(group.key);
                      setTemplateSubcategory("ALL");
                    }}
                    className={`px-3 py-1.5 rounded-full text-xs font-semibold border ${
                      templateSection === group.key
                        ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                        : "border-slate-700 text-slate-300 hover:text-slate-100"
                    }`}
                  >
                    {group.label} ({group.templates.length})
                  </button>
                ))}
              </div>
              {showSubFilter && (
                <div className="flex flex-wrap gap-1.5" role="group" aria-label="Template denomination filter">
                  <button
                    type="button"
                    aria-pressed={templateSubcategory === "ALL"}
                    onClick={() => setTemplateSubcategory("ALL")}
                    className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                      templateSubcategory === "ALL"
                        ? "bg-slate-800 text-amber-300 border-amber-500/30"
                        : "border-slate-800 text-slate-400 hover:text-slate-100"
                    }`}
                  >
                    All {TEMPLATE_SECTION_LABELS[templateSection]}
                  </button>
                  {activeSubGroups.map((sub) => (
                    <button
                      key={sub.key}
                      type="button"
                      aria-pressed={templateSubcategory === sub.key}
                      onClick={() => setTemplateSubcategory(sub.key)}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                        templateSubcategory === sub.key
                          ? "bg-slate-800 text-amber-300 border-amber-500/30"
                          : "border-slate-800 text-slate-400 hover:text-slate-100"
                      }`}
                    >
                      {sub.label} ({sub.templates.length})
                    </button>
                  ))}
                </div>
              )}
              <input
                type="search"
                aria-label="Search templates"
                value={templateSearch}
                onChange={(e) => setTemplateSearch(e.target.value)}
                placeholder="Search sets (e.g. Morgan, Mercury, Buffalo, Goldback…)"
                className={FIELD}
              />
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {mode === "template" && (
              <label className="text-xs text-slate-400 space-y-1 md:col-span-2">
                <span>Template</span>
                <select aria-label="Template" value={templateId} onChange={(e) => setTemplateId(e.target.value)} className={FIELD}>
                  <option value="">Select a template…</option>
                  {dropdownGroups
                    ? dropdownGroups.map((group) => (
                        <optgroup key={group.key} label={group.label}>
                          {group.templates.map((t) => (
                            <option key={t.id} value={t.id}>
                              {t.name} ({t.slot_count} slots)
                            </option>
                          ))}
                        </optgroup>
                      ))
                    : filteredTemplates.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.slot_count} slots)
                        </option>
                      ))}
                </select>
              </label>
            )}
            <label className="text-xs text-slate-400 space-y-1">
              <span>{mode === "template" ? "Album name (optional)" : "Set name"}</span>
              <input aria-label="Album name" value={name} onChange={(e) => setName(e.target.value)} className={FIELD} />
            </label>
          </div>
          {mode === "template" && selectedTemplate && (
            <div
              data-testid="selected-template-preview"
              className="rounded-xl bg-slate-950/70 border border-slate-800 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
            >
              <div className="space-y-0.5">
                <div className="font-semibold text-slate-100">{selectedTemplate.name}</div>
                {selectedTemplate.description && (
                  <p className="text-slate-400">{selectedTemplate.description}</p>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                  {(() => {
                    const secLabel = TEMPLATE_SECTION_LABELS[templateSectionKey(selectedTemplate)];
                    const subLabel = TEMPLATE_SUBCATEGORY_LABELS[templateSubcategoryKey(selectedTemplate)];
                    return secLabel === subLabel ? secLabel : `${secLabel} · ${subLabel}`;
                  })()}
                </span>
                <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                  {selectedTemplate.slot_count} slots
                </span>
                {(selectedTemplate.key_date_count ?? 0) > 0 && (
                  <span className="px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-300 border border-rose-500/30">
                    {selectedTemplate.key_date_count} key dates
                  </span>
                )}
              </div>
            </div>
          )}
          {mode === "custom" && (
            <label className="block text-xs text-slate-400 space-y-1">
              <span>Slots — {CUSTOM_SLOT_HELP}</span>
              <textarea
                aria-label="Custom slots"
                value={customText}
                onChange={(e) => setCustomText(e.target.value)}
                rows={5}
                placeholder={"1893-S Morgan, 1893, S, dollar, morgan, 1.5\n1895-O Morgan, 1895, O, dollar, morgan"}
                className={`${FIELD} font-mono`}
              />
            </label>
          )}
          {formError && (
            <div
              role="alert"
              className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex flex-wrap items-center justify-between gap-2"
            >
              <span>{formError}</span>
              {upgradeNeeded && (
                <Link to="/settings#billing" className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs">
                  Upgrade Plan
                </Link>
              )}
            </div>
          )}
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={createAlbum.isPending}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-sm font-semibold"
            >
              <Plus className="h-4 w-4" />
              {createAlbum.isPending ? "Creating…" : "Create album"}
            </button>
          </div>
        </form>
      )}

      {albumsQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading albums…</p>
      ) : albumsQuery.isError ? (
        <p role="alert" className="text-sm text-rose-300">
          Unable to load albums.
        </p>
      ) : albums.length === 0 ? (
        <p className="text-sm text-slate-500">No albums yet. Create one from a template or build a custom set.</p>
      ) : (
        <>
          <div role="tablist" aria-label="Albums" className="flex flex-wrap gap-2">
            {albums.map((a) => (
              <button
                key={a.id}
                role="tab"
                aria-selected={a.id === selectedId}
                onClick={() => setSelectedId(a.id)}
                className={`px-3 py-2 rounded-xl text-sm border ${
                  a.id === selectedId
                    ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                    : "bg-slate-900 border-slate-800 text-slate-300 hover:border-slate-600"
                }`}
              >
                {a.name}
                <span className="ml-2 text-xs text-slate-400">{a.summary.completion_pct.toFixed(0)}%</span>
              </button>
            ))}
          </div>

          {detailQuery.isLoading && <p className="text-sm text-slate-500">Loading album…</p>}
          {detailQuery.isError && (
            <p role="alert" className="text-sm text-rose-300">
              Unable to load this album.
            </p>
          )}

          {album && summary && (
            <section aria-label={`${album.name} album`} className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                <Stat label="Completion" value={`${summary.completion_pct.toFixed(1)}%`} testId="stat-completion" />
                <Stat label="Owned / Missing" value={`${summary.owned_slots} / ${summary.missing_slots}`} testId="stat-owned" />
                <Stat label="Average grade" value={summary.average_grade.toFixed(2)} testId="stat-average" />
                <Stat label="Cross-Slab Score" value={summary.total_score.toFixed(2)} testId="stat-score" />
                <Stat
                  label="Graders"
                  value={
                    Object.entries(summary.grading_services)
                      .map(([svc, n]) => `${svc === "NONE" ? "Raw" : svc} ${n}`)
                      .join(" · ") || "—"
                  }
                  testId="stat-graders"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {canEdit && suggestions.length > 0 && (
        <section
          aria-label="Suggested for your vault"
          className="p-4 rounded-2xl bg-amber-500/5 border border-amber-500/25 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
              Suggested for Your Vault
            </h2>
            <span className="text-[11px] text-slate-400">
              Auto-matches your existing items into slots
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {suggestions.map((s) => (
              <div
                key={s.template_id}
                className="flex items-center justify-between gap-3 rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-100 truncate">{s.name}</div>
                  <div className="text-xs text-slate-400">
                    {s.matched_count} of {s.slot_count} in vault ({s.completion_pct}%)
                  </div>
                </div>
                <button
                  type="button"
                  disabled={createAlbum.isPending}
                  onClick={() =>
                    createAlbum.mutate({
                      name: s.name,
                      template_id: s.template_id,
                      auto_match: true,
                    })
                  }
                  className="shrink-0 px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
                >
                  Start Album
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {canEdit && (
                  <button
                    type="button"
                    onClick={() => autoMatch.mutate(album.id)}
                    disabled={autoMatch.isPending}
                    className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-sm font-semibold disabled:opacity-50"
                  >
                    <RefreshCw className="h-4 w-4 text-amber-400" /> Auto-match vault
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setWhatIfOpen(true)}
                  className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-sm font-semibold"
                >
                  <FlaskConical className="h-4 w-4 text-amber-400" /> What If?
                </button>
                {canEdit && suggestions.length > 0 && (
        <section
          aria-label="Suggested for your vault"
          className="p-4 rounded-2xl bg-amber-500/5 border border-amber-500/25 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
              Suggested for Your Vault
            </h2>
            <span className="text-[11px] text-slate-400">
              Auto-matches your existing items into slots
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {suggestions.map((s) => (
              <div
                key={s.template_id}
                className="flex items-center justify-between gap-3 rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-100 truncate">{s.name}</div>
                  <div className="text-xs text-slate-400">
                    {s.matched_count} of {s.slot_count} in vault ({s.completion_pct}%)
                  </div>
                </div>
                <button
                  type="button"
                  disabled={createAlbum.isPending}
                  onClick={() =>
                    createAlbum.mutate({
                      name: s.name,
                      template_id: s.template_id,
                      auto_match: true,
                    })
                  }
                  className="shrink-0 px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
                >
                  Start Album
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {canEdit && (
                  <button
                    type="button"
                    onClick={() => addMissing.mutate(album.id)}
                    disabled={addMissing.isPending || summary.missing_slots === 0}
                    className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-sm font-semibold disabled:opacity-50"
                  >
                    <ListPlus className="h-4 w-4 text-amber-400" /> Add Missing Slots to Want-List
                  </button>
                )}
                {canEdit && suggestions.length > 0 && (
        <section
          aria-label="Suggested for your vault"
          className="p-4 rounded-2xl bg-amber-500/5 border border-amber-500/25 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
              Suggested for Your Vault
            </h2>
            <span className="text-[11px] text-slate-400">
              Auto-matches your existing items into slots
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {suggestions.map((s) => (
              <div
                key={s.template_id}
                className="flex items-center justify-between gap-3 rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-100 truncate">{s.name}</div>
                  <div className="text-xs text-slate-400">
                    {s.matched_count} of {s.slot_count} in vault ({s.completion_pct}%)
                  </div>
                </div>
                <button
                  type="button"
                  disabled={createAlbum.isPending}
                  onClick={() =>
                    createAlbum.mutate({
                      name: s.name,
                      template_id: s.template_id,
                      auto_match: true,
                    })
                  }
                  className="shrink-0 px-2.5 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
                >
                  Start Album
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {canEdit && (
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(true)}
                    aria-label={`Delete album ${album.name}`}
                    className="ml-auto p-2 rounded-lg text-rose-400 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                )}
              </div>

              <ul
                aria-label="Album slots"
                className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2.5"
              >
                {album.slots.map((slot) => (
                  <SlotCell
                    key={slot.position}
                    slot={slot}
                    interactive={canEdit}
                    onSelect={() => setPickerSlot(slot)}
                  />
                ))}
              </ul>

              <WhatIfModal open={whatIfOpen} album={album} onClose={() => setWhatIfOpen(false)} />
              <ConfirmDialog
                open={confirmDelete}
                title="Delete album?"
                description={`"${album.name}" and its slot assignments will be removed. Your vault items are not affected.`}
                confirmLabel="Delete album"
                isPending={removeAlbum.isPending}
                onConfirm={() => removeAlbum.mutate(album.id)}
                onCancel={() => setConfirmDelete(false)}
              />
              {pickerSlot && (
                <SlotPicker
                  albumId={album.id}
                  slot={pickerSlot}
                  pending={assignSlot.isPending}
                  onClose={() => setPickerSlot(null)}
                  onAssign={(itemId) => assignSlot.mutate({ position: pickerSlot.position, itemId })}
                />
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}

function Stat({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="text-lg font-semibold font-mono text-slate-100" data-testid={testId}>
        {value}
      </div>
    </div>
  );
}

function SlotCell({
  slot,
  interactive,
  onSelect,
}: {
  slot: RegistrySlot;
  interactive: boolean;
  onSelect: () => void;
}) {
  const owned = slot.status === "OWNED" && slot.item;
  const body = (
    <>
      <div className="aspect-square w-full rounded-lg overflow-hidden bg-slate-950 flex items-center justify-center">
        {owned ? (
          <SignedImage
            src={slot.item?.thumbnail_url}
            alt={slot.item?.title || slot.label}
            className="h-full w-full object-cover"
            fallbackClassName="flex h-full w-full flex-col items-center justify-center text-[10px] text-slate-500"
          />
        ) : (
          <span className="text-[11px] text-slate-600">Missing</span>
        )}
      </div>
      <div className="mt-1.5 text-xs font-medium truncate" title={slot.label}>
        {slot.label}
        {slot.is_key_date && <span className="ml-1 text-amber-400" title="Key date">★</span>}
      </div>
      {owned && slot.item ? (
        <div className="mt-1 flex flex-wrap items-center gap-1 text-[10px]">
          <span
            className={`px-1.5 py-0.5 rounded border ${
              slot.item.is_slab
                ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                : "bg-slate-800 text-slate-300 border-slate-700"
            }`}
          >
            {gradeBadgeText(slot.item)}
          </span>
          <span className="text-slate-500">{slot.item.is_slab ? "Slab" : "Raw"}</span>
          {slot.score_label === "Raw Est." && <span className="text-slate-500">Raw Est.</span>}
          {slot.item.badges.filter((b) => b !== "RAW").map((b) => (
            <span key={b} className="px-1 rounded bg-emerald-500/15 text-emerald-300">
              {b}
            </span>
          ))}
          {slot.manual_override && <span className="text-amber-300">pinned</span>}
        </div>
      ) : (
        <div className="mt-1 flex flex-wrap items-center gap-1 text-[10px]">
          <span className="text-slate-600">Not owned</span>
          {(() => {
            const tier = (slot.slot_tier || (slot.is_key_date ? "KEY_DATE" : "COMMON")).toUpperCase();
            if (tier === "KEY_DATE") {
              return (
                <span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40 font-semibold">
                  Key Date
                </span>
              );
            }
            if (tier === "SEMI_KEY") {
              return (
                <span className="px-1.5 py-0.5 rounded bg-orange-500/15 text-orange-300 border border-orange-500/30 font-medium">
                  Semi-Key
                </span>
              );
            }
            if (tier === "VARIETY") {
              return (
                <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 font-medium">
                  Variety
                </span>
              );
            }
            return (
              <span className="px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400 border border-slate-700/80">
                Common
              </span>
            );
          })()}
        </div>
      )}
    </>
  );
  const classes = `block w-full text-left p-2 rounded-xl border ${
    owned
      ? "bg-slate-900 border-slate-700"
      : "bg-slate-950/40 border-dashed border-slate-800 opacity-60 grayscale"
  }`;
  return (
    <li data-testid={`slot-${slot.position}`} data-status={slot.status}>
      {interactive ? (
        <button
          type="button"
          onClick={onSelect}
          aria-label={`${owned ? "Change" : "Assign"} slot ${slot.label}`}
          className={`${classes} hover:border-amber-500/40`}
        >
          {body}
        </button>
      ) : (
        <div className={classes}>{body}</div>
      )}
    </li>
  );
}

function SlotPicker({
  albumId,
  slot,
  pending,
  onClose,
  onAssign,
}: {
  albumId: string;
  slot: RegistrySlot;
  pending: boolean;
  onClose: () => void;
  onAssign: (itemId: string | null) => void;
}) {
  const candidates = useQuery({
    queryKey: ["slot-candidates", albumId, slot.position],
    queryFn: () => api.listSlotCandidates(albumId, slot.position),
  });
  return (
    <Modal
      open
      onClose={onClose}
      ariaLabel={`Assign ${slot.label}`}
      panelClassName="w-full max-w-lg max-h-[85vh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl space-y-3"
    >
      <div className="flex items-start justify-between gap-2">
        <h2 className="text-lg font-semibold">{slot.label}</h2>
        <button type="button" onClick={onClose} aria-label="Close slot picker" className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-800">
          <X className="h-4 w-4" />
        </button>
      </div>
      {candidates.isLoading ? (
        <p className="text-sm text-slate-500">Finding matching items…</p>
      ) : (candidates.data ?? []).length === 0 ? (
        <p className="text-sm text-slate-500">No matching vault items for this slot.</p>
      ) : (
        <ul className="space-y-2">
          {(candidates.data ?? []).map((c) => (
            <li key={c.item.id} className="flex items-center justify-between gap-3 p-2 rounded-xl bg-slate-950 border border-slate-800">
              <div className="min-w-0">
                <div className="text-sm text-slate-100 truncate">{c.item.title}</div>
                <div className="text-xs text-slate-400">{gradeBadgeText(c.item)}</div>
              </div>
              <button
                type="button"
                disabled={pending}
                onClick={() => onAssign(c.item.id)}
                className="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-xs font-semibold"
              >
                Use this
              </button>
            </li>
          ))}
        </ul>
      )}
      {slot.status === "OWNED" && (
        <button
          type="button"
          disabled={pending}
          onClick={() => onAssign(null)}
          className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
        >
          Clear slot
        </button>
      )}
    </Modal>
  );
}
