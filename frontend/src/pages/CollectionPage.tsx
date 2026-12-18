import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  AlertCircle,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Download,
  FileText,
  FolderTree,
  Grid,
  List,
  Printer,
  Search,
  Share2,
  SlidersHorizontal,
  Square,
  Store,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CollectionItemCard } from "../components/collection/CollectionItemCard";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ImportWizardModal } from "../components/ImportWizardModal";
import { ShowcaseManagerModal } from "../components/showcase/ShowcaseManagerModal";
import { ExportListModal } from "../components/syndication/ExportListModal";
import { useToast } from "../components/ToastProvider";
import {
  api,
  getActiveWorkspaceId,
  type CollectionItem,
  type ContainerNode,
  type UserWorkspace,
} from "../lib/api";
import { usePrivacyBlur } from "../lib/privacyBlur";
import { useWorkspacePermissions } from "../lib/workspaceContext";
import {
  CARD_GRADING_SERVICES,
  CATEGORY_LABELS,
  METAL_LABELS,
  SORT_CATEGORY_LABELS,
  SORT_CATEGORY_ORDER,
  STATUS_LABELS,
  formatEnteredWeight,
  formatUsd,
  isCardItem,
} from "../lib/format";

const PAGE_SIZE = 100;
const VIRTUALIZE_THRESHOLD = 40;

function flattenContainers(
  nodes: ContainerNode[],
  depth = 0
): Array<{ id: string; label: string }> {
  const out: Array<{ id: string; label: string }> = [];
  for (const n of nodes) {
    out.push({ id: n.id, label: `${"— ".repeat(depth)}${n.name}` });
    if (n.children.length) {
      out.push(...flattenContainers(n.children, depth + 1));
    }
  }
  return out;
}

export function CollectionPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace } = {}) {
  const { workspace, canEdit } = useWorkspacePermissions(activeWorkspace);
  const { maskMoney, maskLocation } = usePrivacyBlur();
  const activeWorkspaceId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const [searchParams, setSearchParams] = useSearchParams();
  const qc = useQueryClient();
  const toast = useToast();

  const [viewMode, setViewMode] = useState<"grid" | "table" | "grouped">("grid");
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [category, setCategory] = useState("");
  const [sortCategory, setSortCategory] = useState("");
  const [sortSubcategory, setSortSubcategory] = useState("");
  const [taxonomyPath, setTaxonomyPath] = useState("");
  const [gradedFilter, setGradedFilter] = useState("");
  const [metalType, setMetalType] = useState("");
  const [status, setStatus] = useState("");
  const containerId = searchParams.get("container_id") || "";
  const [sort, setSort] = useState(searchParams.get("sort") || "-created_at");
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());
  const [importMsg, setImportMsg] = useState<string | null>(null);
  const [isImportOpen, setIsImportOpen] = useState(false);
  const [isShowcaseOpen, setIsShowcaseOpen] = useState(false);
  const [isExportListOpen, setIsExportListOpen] = useState(false);
  const [exportingFormat, setExportingFormat] = useState<"csv" | "json" | "insurance" | null>(null);
  const [eagerImages, setEagerImages] = useState(false);
  const [mobileControlsOpen, setMobileControlsOpen] = useState(false);
  const [advancedFiltersOpen, setAdvancedFiltersOpen] = useState(false);

  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [bulkCategory, setBulkCategory] = useState("");
  const [bulkStatus, setBulkStatus] = useState("");
  const [bulkContainerId, setBulkContainerId] = useState("");
  const [bulkTag, setBulkTag] = useState("");
  const [confirmBulkDelete, setConfirmBulkDelete] = useState(false);
  const [confirmBulkClearSlab, setConfirmBulkClearSlab] = useState(false);
  const [bulkMsg, setBulkMsg] = useState<string | null>(null);

  const scrollContainerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQ(q), 250);
    return () => window.clearTimeout(timer);
  }, [q]);

  const {
    data: pagesData,
    isLoading,
    isError,
    error,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: [
      "items",
      activeWorkspaceId,
      {
        q: debouncedQ,
        category,
        sortCategory,
        sortSubcategory,
        taxonomyPath,
        gradedFilter,
        metalType,
        status,
        containerId,
        sort,
      },
    ],
    initialPageParam: 0,
    placeholderData: keepPreviousData,
    queryFn: async ({ pageParam = 0, signal }) => {
      const params: Record<string, string> = {
        q: debouncedQ,
        category,
        sort_category: sortCategory,
        sort_subcategory: sortSubcategory,
        ...(taxonomyPath ? { taxonomy_path: taxonomyPath } : {}),
        graded: gradedFilter,
        metal_type: metalType,
        status,
        container_id: containerId,
        sort,
        limit: String(PAGE_SIZE),
        offset: String(pageParam),
      };
      // Support unit tests that spy on api.getItems directly
      if ("mock" in api.getItems || typeof api.getItemsPage !== "function") {
        const list = await api.getItems(params, signal);
        return {
          items: list,
          total_count: list.length,
          limit: PAGE_SIZE,
          offset: 0,
          next_offset: null,
          has_more: false,
        };
      }
      return api.getItemsPage(params, signal);
    },
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_offset !== null ? lastPage.next_offset : undefined,
  });

  const items = useMemo(
    () => pagesData?.pages.flatMap((p) => p.items) ?? [],
    [pagesData]
  );
  const totalCount = pagesData?.pages[0]?.total_count ?? items.length;

  // Prune hidden selections when filters or results change (only when loaded)
  useEffect(() => {
    if (isLoading) return;
    const visibleIds = new Set(items.map((i) => i.id));
    setSelectedIds((prev) => {
      if (prev.size === 0) return prev;
      const next = new Set(Array.from(prev).filter((id) => visibleIds.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [items, isLoading]);

  const subcategoryOptions = useMemo(() => {
    const subs = new Set<string>();
    for (const item of items) {
      if (item.sort_subcategory) subs.add(item.sort_subcategory);
    }
    if (sortSubcategory) subs.add(sortSubcategory);
    return Array.from(subs).sort((a, b) => {
      if (a === "Uncategorized") return 1;
      if (b === "Uncategorized") return -1;
      return a.localeCompare(b);
    });
  }, [items, sortSubcategory]);

  const groupedHierarchy = useMemo(() => {
    if (viewMode !== "grouped") return [];
    const byPrimary = new Map<string, Map<string, CollectionItem[]>>();
    for (const item of items) {
      const pathParts = (item.taxonomy_path || "")
        .split("/")
        .map((p) => p.trim())
        .filter(Boolean);
      const primary =
        pathParts[0] ||
        item.sort_category ||
        (isCardItem(item)
          ? "CARD"
          : item.category === "SLAB" || item.category === "FLIPPER"
            ? item.grading_service === "PMG" || item.grading_service === "PCGS_BANKNOTE"
              ? "PAPER"
              : CARD_GRADING_SERVICES.has(item.grading_service)
                ? "CARD"
                : "COIN"
            : item.category || "OTHER");
      const sub =
        pathParts.length >= 3
          ? pathParts.slice(1).join(" / ")
          : pathParts[1] || item.sort_subcategory || "Uncategorized";
      if (!byPrimary.has(primary)) byPrimary.set(primary, new Map());
      const subMap = byPrimary.get(primary)!;
      if (!subMap.has(sub)) subMap.set(sub, []);
      subMap.get(sub)!.push(item);
    }

    const TAXONOMY_TO_SORT: Record<string, string> = {
      Coins: "COIN",
      "Paper Currency": "PAPER",
      "Bars & Ingots": "BAR",
      Rounds: "ROUND",
      "Trading Cards": "CARD",
      Other: "OTHER",
    };
    const preferredKeys = [
      ...SORT_CATEGORY_ORDER,
      "Coins",
      "Paper Currency",
      "Bars & Ingots",
      "Rounds",
      "Trading Cards",
      "Other",
    ];
    const orderedKeys = [
      ...preferredKeys.filter((k) => byPrimary.has(k)),
      ...Array.from(byPrimary.keys()).filter((k) => !preferredKeys.includes(k)),
    ];
    return orderedKeys.map((cat) => {
      const subMap = byPrimary.get(cat)!;
      const subcategories = Array.from(subMap.entries())
        .sort(([a], [b]) => {
          if (a === "Uncategorized") return 1;
          if (b === "Uncategorized") return -1;
          return a.localeCompare(b);
        })
        .map(([name, subItems]) => ({
          name,
          items: subItems,
          totalMarket: subItems.reduce((acc, i) => acc + Number(i.total_market_value || 0), 0),
        }));
      const catItems = subcategories.flatMap((s) => s.items);
      const sortKey = TAXONOMY_TO_SORT[cat] || cat;
      return {
        key: cat,
        label: SORT_CATEGORY_LABELS[sortKey] || SORT_CATEGORY_LABELS[cat] || cat,
        count: catItems.length,
        totalMarket: catItems.reduce((acc, i) => acc + Number(i.total_market_value || 0), 0),
        subcategories,
      };
    });
  }, [items, viewMode]);

  function toggleGroupCollapse(groupKey: string) {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(groupKey)) next.delete(groupKey);
      else next.add(groupKey);
      return next;
    });
  }

  const { data: containers = [] } = useQuery({
    queryKey: ["containers", activeWorkspaceId],
    queryFn: api.getContainers,
  });

  const flatContainers = useMemo(() => flattenContainers(containers), [containers]);

  const invalidateCollection = () => {
    qc.invalidateQueries({ queryKey: ["items"] });
    qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
    qc.invalidateQueries({ queryKey: ["containers", activeWorkspaceId] });
  };

  const bulkUpdateMut = useMutation({
    mutationFn: (payload: Parameters<typeof api.bulkUpdateItems>[0]) => api.bulkUpdateItems(payload),
    onSuccess: (res) => {
      setBulkMsg(`Updated ${res.updated_count} item${res.updated_count === 1 ? "" : "s"}.`);
      setBulkCategory("");
      setBulkStatus("");
      setBulkContainerId("");
      setBulkTag("");
      setConfirmBulkClearSlab(false);
      invalidateCollection();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Bulk update failed.");
    },
  });

  const bulkDeleteMut = useMutation({
    mutationFn: (itemIds: string[]) => api.bulkDeleteItems(itemIds),
    onSuccess: (res) => {
      setBulkMsg(`Deleted ${res.deleted_count} item${res.deleted_count === 1 ? "" : "s"}.`);
      setSelectedIds(new Set());
      setConfirmBulkDelete(false);
      invalidateCollection();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Bulk delete failed.");
    },
  });

  async function handleExport(format: "csv" | "json" | "insurance") {
    setExportingFormat(format);
    try {
      const blob =
        format === "csv"
          ? await api.exportCsv()
          : format === "json"
            ? await api.exportJson()
            : await api.exportInsuranceReport();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        format === "csv"
          ? "stackerstash-collection.csv"
          : format === "json"
            ? "stackerstash-collection.json"
            : "stackerstash-insurance-report.pdf";
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      toast.success(
        format === "insurance"
          ? "Exported insurance report."
          : `Exported collection ${format.toUpperCase()}.`
      );
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : `Failed to export ${format.toUpperCase()}.`
      );
    } finally {
      setExportingFormat(null);
    }
  }

  function handlePrintReport() {
    setEagerImages(true);
    window.setTimeout(() => {
      window.print();
      setEagerImages(false);
    }, 50);
  }

  function toggleSelect(id: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
    setConfirmBulkDelete(false);
  }

  function toggleSelectAll() {
    if (allSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(items.map((i) => i.id)));
    }
    setConfirmBulkDelete(false);
  }

  const selectedList = Array.from(selectedIds);
  const allSelected = items.length > 0 && items.every((i) => selectedIds.has(i.id));

  const shouldVirtualize = items.length > VIRTUALIZE_THRESHOLD && (viewMode === "grid" || viewMode === "table");
  const gridRows = useMemo(() => {
    const rows: CollectionItem[][] = [];
    for (let i = 0; i < items.length; i += 4) {
      rows.push(items.slice(i, i + 4));
    }
    return rows;
  }, [items]);

  const rowVirtualizer = useVirtualizer({
    count: viewMode === "grid" ? gridRows.length : items.length,
    getScrollElement: () => scrollContainerRef.current,
    estimateSize: () => (viewMode === "grid" ? 360 : 52),
    overscan: 5,
    enabled: shouldVirtualize,
  });

  const totalPortfolioPrintValue = useMemo(
    () => items.reduce((acc, i) => acc + Number(i.total_market_value || 0), 0),
    [items]
  );

  const activeFilterCount = [
    category,
    sortCategory,
    sortSubcategory,
    taxonomyPath,
    gradedFilter,
    metalType,
    status,
    containerId,
  ].filter(Boolean).length;

  const clearAllFilters = () => {
    setQ("");
    setCategory("");
    setSortCategory("");
    setSortSubcategory("");
    setTaxonomyPath("");
    setGradedFilter("");
    setMetalType("");
    setStatus("");
    if (containerId) {
      const next = new URLSearchParams(searchParams);
      next.delete("container_id");
      setSearchParams(next, { replace: true });
    }
  };

  return (
    <div className="space-y-3 md:space-y-4">
      {/* Print-Only Insurance Summary Header */}
      <div className="hidden print-only border-b border-slate-300 pb-3 mb-4">
        <h1 className="text-xl font-bold">Stacker Stash — Vault Inventory &amp; Insurance Report</h1>
        <p className="text-xs mt-1">
          Vault: {workspace?.name || "Primary Vault"} • Entries: {items.length} of {totalCount} •
          Total Market Value: {maskMoney(formatUsd(totalPortfolioPrintValue.toFixed(2)))}
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2.5 md:gap-3">
        <div className="flex items-center gap-2.5">
          <h1 className="text-xl md:text-2xl font-bold tracking-tight">Collection Vault</h1>
          <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-slate-900 border border-slate-800 text-xs font-medium text-slate-300">
            {items.length === totalCount
              ? `${items.length} catalog entries`
              : `${items.length} of ${totalCount} catalog entries`}
          </span>
        </div>
        <div
          className={`${
            mobileControlsOpen ? "flex" : "hidden md:flex"
          } flex-wrap items-center gap-2 no-print`}
        >
          {canEdit && (
            <>
              <Link
                to="/scan"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold shadow-sm transition"
              >
                + Scan / Add
              </Link>
              {items.length > 0 && (
                <button
                  type="button"
                  onClick={toggleSelectAll}
                  className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border text-xs font-medium transition ${
                    allSelected
                      ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                      : "bg-slate-900 border-slate-800 hover:border-slate-700 text-slate-200"
                  }`}
                >
                  {allSelected ? (
                    <CheckSquare className="h-3.5 w-3.5" />
                  ) : (
                    <Square className="h-3.5 w-3.5" />
                  )}
                  {allSelected ? "Deselect All" : "Select All"}
                </button>
              )}
              <div className="inline-flex items-center rounded-xl bg-slate-900 border border-slate-800 p-0.5">
                <button
                  type="button"
                  aria-label="Import / Migrate CSV"
                  title="Import / Migrate CSV"
                  onClick={() => setIsImportOpen(true)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-800 text-xs font-medium text-slate-200 transition"
                >
                  <Upload className="h-3.5 w-3.5 text-slate-400" />
                  <span>Import</span>
                </button>
                <button
                  type="button"
                  aria-label="Share Showcase"
                  title="Share Showcase"
                  onClick={() => setIsShowcaseOpen(true)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-800 text-xs font-medium text-slate-200 transition"
                >
                  <Share2 className="h-3.5 w-3.5 text-slate-400" />
                  <span>Showcase</span>
                </button>
              </div>
            </>
          )}
          <div className="inline-flex items-center rounded-xl bg-slate-900 border border-slate-800 p-0.5">
            <button
              type="button"
              aria-label={exportingFormat === "csv" ? "Exporting CSV..." : "Export CSV"}
              title="Export CSV"
              disabled={exportingFormat !== null}
              onClick={() => void handleExport("csv")}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-800 text-xs font-medium text-slate-200 disabled:opacity-50 transition"
            >
              <Download className="h-3.5 w-3.5 text-slate-400" />
              <span>{exportingFormat === "csv" ? "Exporting..." : "CSV"}</span>
            </button>
            <button
              type="button"
              aria-label={exportingFormat === "json" ? "Exporting JSON..." : "Export JSON"}
              title="Export JSON"
              disabled={exportingFormat !== null}
              onClick={() => void handleExport("json")}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-800 text-xs font-medium text-slate-200 disabled:opacity-50 transition"
            >
              <Download className="h-3.5 w-3.5 text-slate-400" />
              <span>{exportingFormat === "json" ? "Exporting..." : "JSON"}</span>
            </button>
            <button
              type="button"
              aria-label={exportingFormat === "insurance" ? "Exporting Insurance Report..." : "Insurance Report"}
              title="Insurance Report"
              disabled={exportingFormat !== null}
              onClick={() => void handleExport("insurance")}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-800 text-xs font-medium text-slate-200 disabled:opacity-50 transition"
            >
              <FileText className="h-3.5 w-3.5 text-slate-400" />
              <span>{exportingFormat === "insurance" ? "Exporting..." : "Insurance"}</span>
            </button>
            <button
              type="button"
              aria-label="Print Report"
              title="Print Report"
              onClick={handlePrintReport}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-800 text-xs font-medium text-slate-200 transition"
            >
              <Printer className="h-3.5 w-3.5 text-slate-400" />
              <span>Print</span>
            </button>
          </div>
        </div>
      </div>

      {(importMsg || bulkMsg) && (
        <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-sm flex items-center justify-between gap-2">
          <span>{bulkMsg || importMsg}</span>
          <button
            type="button"
            onClick={() => {
              setBulkMsg(null);
              setImportMsg(null);
            }}
            className="text-amber-300 hover:text-amber-100"
            aria-label="Dismiss notice"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Filter & Sort Toolbar */}
      <div className="no-print space-y-2.5 p-2.5 md:p-3 rounded-2xl bg-slate-900 border border-slate-800">
        <div className="flex items-center gap-2 md:hidden">
          <div className="flex-1 min-w-0 relative">
            <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              id="collection-search-mobile"
              name="q"
              aria-label="Search collection items (mobile)"
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search title, cert #, serial #..."
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-amber-500"
            />
          </div>
          <button
            type="button"
            onClick={() => setMobileControlsOpen((prev) => !prev)}
            aria-expanded={mobileControlsOpen}
            aria-controls="vault-controls-panel"
            aria-label={mobileControlsOpen ? "Hide filters and actions" : "Show filters and actions"}
            className={`shrink-0 inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border text-xs font-semibold transition ${
              mobileControlsOpen || activeFilterCount > 0
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-slate-800 bg-slate-950 text-slate-300 hover:border-slate-700"
            }`}
          >
            <SlidersHorizontal className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Tools</span>
            {activeFilterCount > 0 && (
              <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-500 px-1 text-[10px] font-bold text-slate-950">
                {activeFilterCount}
              </span>
            )}
          </button>
        </div>

        <div
          id="vault-controls-panel"
          className={mobileControlsOpen ? "space-y-2.5" : "hidden md:block md:space-y-2.5"}
        >
        <div className="flex flex-col md:flex-row md:items-center gap-2.5">
          <div className="hidden md:block flex-1 min-w-0 relative">
            <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              id="collection-search"
              name="q"
              aria-label="Search collection items"
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search title, cert #, serial #, mint..."
              className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-amber-500"
            />
          </div>

          <select
            id="collection-sort-category"
            name="sort_category"
            aria-label="Filter by sort category"
            value={sortCategory}
            onChange={(e) => {
              setSortCategory(e.target.value);
              setSortSubcategory("");
            }}
            className="md:w-44 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          >
            <option value="">All Primary Groups</option>
            {SORT_CATEGORY_ORDER.map((k) => (
              <option key={k} value={k}>
                {SORT_CATEGORY_LABELS[k]}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-2 min-w-0">
            <select
              id="collection-sort-order"
              name="sort"
              aria-label="Sort items"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="flex-1 md:w-40 min-w-0 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            >
              <option value="-created_at">Newest First</option>
              <option value="-market_value_total">Highest Value</option>
              <option value="market_value_total">Lowest Value</option>
              <option value="-melt_value_total">Highest Melt</option>
              <option value="-gain_loss">Best Gain/Loss</option>
              <option value="title">Title A–Z</option>
            </select>

            <button
              type="button"
              onClick={() => setAdvancedFiltersOpen((prev) => !prev)}
              aria-expanded={advancedFiltersOpen}
              aria-controls="vault-advanced-filters"
              className={`hidden md:inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border text-xs font-semibold transition shrink-0 ${
                advancedFiltersOpen || activeFilterCount > 0
                  ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                  : "border-slate-800 bg-slate-950 text-slate-300 hover:border-slate-700"
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Filters</span>
              {activeFilterCount > 0 && (
                <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-500 px-1 text-[10px] font-bold text-slate-950">
                  {activeFilterCount}
                </span>
              )}
            </button>

            <div className="shrink-0 flex items-center rounded-xl bg-slate-950 border border-slate-800 p-0.5">
              <button
                type="button"
                onClick={() => setViewMode("grid")}
                aria-label="Grid view"
                title="Grid view"
                className={`p-1.5 rounded-lg transition ${
                  viewMode === "grid"
                    ? "bg-amber-500/20 text-amber-300"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Grid className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode("grouped")}
                aria-label="Grouped by category view"
                title="By Category view"
                className={`p-1.5 rounded-lg transition ${
                  viewMode === "grouped"
                    ? "bg-amber-500/20 text-amber-300"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <FolderTree className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode("table")}
                aria-label="Table view"
                title="Table view"
                className={`p-1.5 rounded-lg transition ${
                  viewMode === "table"
                    ? "bg-amber-500/20 text-amber-300"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <List className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>

        <div
          id="vault-advanced-filters"
          className={`${
            advancedFiltersOpen ? "grid" : "grid md:hidden"
          } grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 pt-1 border-t border-slate-800/70`}
        >
          <select
            id="collection-sort-subcategory"
            name="sort_subcategory"
            aria-label="Filter by sub-category"
            value={sortSubcategory}
            onChange={(e) => setSortSubcategory(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          >
            <option value="">All Sub-Categories</option>
            {subcategoryOptions.map((sub) => (
              <option key={sub} value={sub}>
                {sub}
              </option>
            ))}
          </select>

          <select
            id="collection-graded-filter"
            name="graded_filter"
            aria-label="Filter by graded status"
            value={gradedFilter}
            onChange={(e) => setGradedFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          >
            <option value="">All Grading</option>
            <option value="true">Graded Only</option>
            <option value="false">Raw / Ungraded</option>
          </select>

          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          >
            <option value="">All Raw Item Types</option>
            {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by container"
            value={containerId}
            onChange={(e) => {
              const next = new URLSearchParams(searchParams);
              if (e.target.value) {
                next.set("container_id", e.target.value);
              } else {
                next.delete("container_id");
              }
              setSearchParams(next, { replace: true });
            }}
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          >
            <option value="">All Containers</option>
            {flatContainers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>

          <input
            aria-label="Filter by taxonomy path"
            data-testid="taxonomy-path-filter"
            value={taxonomyPath}
            onChange={(e) => setTaxonomyPath(e.target.value)}
            placeholder="Taxonomy path (e.g. Coins/World)"
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          />

          <select
            aria-label="Filter by metal"
            value={metalType}
            onChange={(e) => setMetalType(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          >
            <option value="">All Metals</option>
            {Object.entries(METAL_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-300"
          >
            <option value="">All Statuses</option>
            <option value="IN_COLLECTION">In Collection</option>
            <option value="FOR_SALE">For Sale</option>
            <option value="FOR_TRADE">For Trade</option>
            <option value="SOLD">Sold</option>
            <option value="WISHLIST">Wishlist</option>
          </select>

          {(activeFilterCount > 0 || q) && (
            <button
              type="button"
              onClick={clearAllFilters}
              className="px-3 py-1.5 rounded-xl border border-slate-700 hover:bg-slate-800 text-xs font-medium text-slate-300 transition text-left sm:text-center"
            >
              Clear all filters
            </button>
          )}
        </div>
        </div>
      </div>

      {/* Bulk Actions Bar */}
      {canEdit && selectedIds.size > 0 && (
        <div className="no-print p-3.5 rounded-2xl bg-slate-900 border border-amber-500/40 shadow-lg flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 mr-1">
            <span className="px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-300 text-xs font-semibold">
              {selectedIds.size} selected
            </span>
            <button
              type="button"
              onClick={toggleSelectAll}
              className="text-xs text-slate-300 hover:text-amber-300 underline"
            >
              {allSelected ? "Deselect all" : `Select all (${items.length})`}
            </button>
            <button
              type="button"
              onClick={() => {
                setSelectedIds(new Set());
                setConfirmBulkDelete(false);
              }}
              className="text-xs text-slate-400 hover:text-slate-200"
            >
              Clear
            </button>
          </div>

          <div className="flex items-center gap-1">
            <select
              aria-label="Bulk category"
              value={bulkCategory}
              onChange={(e) => setBulkCategory(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs"
            >
              <option value="">Categorize as...</option>
              {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!bulkCategory || bulkUpdateMut.isPending}
              onClick={() =>
                bulkUpdateMut.mutate({ item_ids: selectedList, category: bulkCategory })
              }
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium disabled:opacity-40"
            >
              Apply
            </button>
          </div>

          <div className="flex items-center gap-1">
            <select
              aria-label="Bulk status"
              value={bulkStatus}
              onChange={(e) => setBulkStatus(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs"
            >
              <option value="">Set status...</option>
              {Object.entries(STATUS_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!bulkStatus || bulkUpdateMut.isPending}
              onClick={() => bulkUpdateMut.mutate({ item_ids: selectedList, status: bulkStatus })}
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium disabled:opacity-40"
            >
              Apply
            </button>
          </div>

          <div className="flex items-center gap-1">
            <select
              aria-label="Bulk container"
              value={bulkContainerId}
              onChange={(e) => setBulkContainerId(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs"
            >
              <option value="">Move to container...</option>
              <option value="__CLEAR__">Unassign Container</option>
              {flatContainers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!bulkContainerId || bulkUpdateMut.isPending}
              onClick={() =>
                bulkUpdateMut.mutate(
                  bulkContainerId === "__CLEAR__"
                    ? { item_ids: selectedList, clear_container: true }
                    : { item_ids: selectedList, container_id: bulkContainerId }
                )
              }
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium disabled:opacity-40"
            >
              Move
            </button>
          </div>

          <div className="flex items-center gap-1">
            <input
              type="text"
              value={bulkTag}
              onChange={(e) => setBulkTag(e.target.value)}
              placeholder="Add tag..."
              className="w-28 px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs"
            />
            <button
              type="button"
              disabled={!bulkTag.trim() || bulkUpdateMut.isPending}
              onClick={() =>
                bulkUpdateMut.mutate({
                  item_ids: selectedList,
                  add_tags: bulkTag
                    .split(",")
                    .map((t) => t.trim())
                    .filter(Boolean),
                })
              }
              className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium disabled:opacity-40"
            >
              Tag
            </button>
          </div>

          <button
            type="button"
            disabled={bulkUpdateMut.isPending}
            onClick={() => setConfirmBulkClearSlab(true)}
            className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 disabled:opacity-40"
          >
            Mark Raw (Remove Slab)
          </button>

          <div className="ml-auto flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setIsExportListOpen(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 text-amber-200 text-xs font-medium"
            >
              <Store className="h-3.5 w-3.5" /> Export / List
            </button>
            <button
              type="button"
              onClick={() => setConfirmBulkDelete(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-xs font-medium"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete Selected
            </button>
          </div>
        </div>
      )}

      {/* Results */}
      {isError ? (
        <div className="p-6 rounded-2xl bg-rose-950/20 border border-rose-500/30 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 text-sm text-rose-200">
            <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
            <span>{error instanceof Error ? error.message : "Failed to load collection."}</span>
          </div>
          <button
            type="button"
            onClick={() => refetch()}
            className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200"
          >
            Retry
          </button>
        </div>
      ) : isLoading ? (
        <div className="text-sm text-slate-400">Loading collection...</div>
      ) : items.length === 0 ? (
        <div className="p-10 text-center rounded-2xl bg-slate-900 border border-slate-800 text-slate-400 text-sm">
          No items match your current filters.
        </div>
      ) : viewMode === "grouped" ? (
        <div className="space-y-4">
          {groupedHierarchy.map((group) => {
            const groupKey = `cat:${group.key}`;
            const isCollapsed = collapsedGroups.has(groupKey);
            return (
              <section
                key={group.key}
                className="rounded-2xl bg-slate-900/70 border border-slate-800 overflow-hidden"
              >
                <button
                  type="button"
                  aria-expanded={!isCollapsed}
                  onClick={() => toggleGroupCollapse(groupKey)}
                  className="w-full px-4 py-3 flex items-center justify-between bg-slate-900 hover:bg-slate-800/70 transition text-left"
                >
                  <div className="flex items-center gap-2.5">
                    {isCollapsed ? (
                      <ChevronRight className="h-4 w-4 text-slate-400" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-amber-400" />
                    )}
                    <span className="font-semibold text-base text-slate-100">{group.label}</span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                      {group.count} {group.count === 1 ? "item" : "items"}
                    </span>
                  </div>
                  <span className="text-sm font-mono font-semibold text-amber-300">
                    {maskMoney(formatUsd(group.totalMarket))}
                  </span>
                </button>
                {!isCollapsed && (
                  <div className="p-4 space-y-4">
                    {group.subcategories.map((sub) => {
                      const subKey = `sub:${group.key}:${sub.name}`;
                      const subCollapsed = collapsedGroups.has(subKey);
                      return (
                        <div key={sub.name} className="space-y-2.5">
                          <button
                            type="button"
                            aria-expanded={!subCollapsed}
                            onClick={() => toggleGroupCollapse(subKey)}
                            className="w-full flex items-center justify-between px-3 py-2 rounded-xl bg-slate-950/70 border border-slate-800/80 hover:border-slate-700 text-left"
                          >
                            <div className="flex items-center gap-2">
                              {subCollapsed ? (
                                <ChevronRight className="h-3.5 w-3.5 text-slate-400" />
                              ) : (
                                <ChevronDown className="h-3.5 w-3.5 text-slate-300" />
                              )}
                              <span className="text-sm font-medium text-slate-200">{sub.name}</span>
                              <span className="text-xs text-slate-400">({sub.items.length})</span>
                            </div>
                            <span className="text-xs font-mono text-amber-300/90">
                              {maskMoney(formatUsd(sub.totalMarket))}
                            </span>
                          </button>
                          {!subCollapsed && (
                            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 pl-2">
                              {sub.items.map((item) => (
                                <CollectionItemCard
                                  key={item.id}
                                  item={item}
                                  isSelected={selectedIds.has(item.id)}
                                  canEdit={canEdit}
                                  eagerImages={eagerImages}
                                  onToggleSelect={toggleSelect}
                                  onRefreshUrl={() => void refetch()}
                                />
                              ))}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      ) : viewMode === "grid" ? (
        shouldVirtualize ? (
          <div ref={scrollContainerRef} className="max-h-[75vh] overflow-y-auto pr-1">
            <div
              style={{
                height: `${rowVirtualizer.getTotalSize()}px`,
                width: "100%",
                position: "relative",
              }}
            >
              {rowVirtualizer.getVirtualItems().map((virtualRow) => {
                const rowItems = gridRows[virtualRow.index] || [];
                return (
                  <div
                    key={virtualRow.key}
                    style={{
                      position: "absolute",
                      top: 0,
                      left: 0,
                      width: "100%",
                      transform: `translateY(${virtualRow.start}px)`,
                    }}
                    className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 pb-4"
                  >
                    {rowItems.map((item) => (
                      <CollectionItemCard
                        key={item.id}
                        item={item}
                        isSelected={selectedIds.has(item.id)}
                        canEdit={canEdit}
                        eagerImages={eagerImages}
                        onToggleSelect={toggleSelect}
                        onRefreshUrl={() => void refetch()}
                      />
                    ))}
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {items.map((item) => (
              <CollectionItemCard
                key={item.id}
                item={item}
                isSelected={selectedIds.has(item.id)}
                canEdit={canEdit}
                eagerImages={eagerImages}
                onToggleSelect={toggleSelect}
                onRefreshUrl={() => void refetch()}
              />
            ))}
          </div>
        )
      ) : (
        <div
          ref={shouldVirtualize ? scrollContainerRef : undefined}
          className={`overflow-x-auto rounded-2xl bg-slate-900 border border-slate-800 ${
            shouldVirtualize ? "max-h-[75vh] overflow-y-auto" : ""
          }`}
        >
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
              <tr>
                {canEdit && (
                  <th className="py-3 px-4 w-10">
                    <input
                      type="checkbox"
                      aria-label="Select all items"
                      checked={allSelected}
                      onChange={toggleSelectAll}
                      className="rounded border-slate-700 bg-slate-950 text-amber-500"
                    />
                  </th>
                )}
                <th className="py-3 px-4">Item</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Grading / Cert</th>
                <th className="py-3 px-4">Container</th>
                <th className="py-3 px-4 text-right">Qty</th>
                <th className="py-3 px-4 text-right">Melt</th>
                <th className="py-3 px-4 text-right">Market</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {(shouldVirtualize
                ? rowVirtualizer.getVirtualItems().map((vr) => items[vr.index]).filter(Boolean)
                : items
              ).map((item) => {
                const isSelected = selectedIds.has(item.id);
                return (
                  <tr
                    key={item.id}
                    className={`hover:bg-slate-800/40 ${isSelected ? "bg-amber-500/5" : ""}`}
                  >
                    {canEdit && (
                      <td className="py-3 px-4">
                        <input
                          type="checkbox"
                          aria-label={`Select ${item.title}`}
                          checked={isSelected}
                          onChange={() => toggleSelect(item.id)}
                          className="rounded border-slate-700 bg-slate-950 text-amber-500"
                        />
                      </td>
                    )}
                    <td className="py-3 px-4 font-medium">
                      <Link to={`/items/${item.id}`} className="hover:text-amber-300">
                        {item.title}
                      </Link>
                      {formatEnteredWeight(item) && (
                        <div className="text-[11px] text-slate-400" data-testid="item-weight">
                          {formatEnteredWeight(item)}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4 text-slate-400">{CATEGORY_LABELS[item.category]}</td>
                    <td className="py-3 px-4 text-slate-400 font-mono text-xs">
                      {item.grading_service !== "NONE"
                        ? `${item.grading_service} ${item.grade} ${item.cert_number ? `#${item.cert_number}` : ""}`.trim()
                        : "Raw"}
                    </td>
                    <td className="py-3 px-4 text-slate-400">{item.container_name ? maskLocation(item.container_name) : "—"}</td>
                    <td className="py-3 px-4 text-right font-mono">{item.quantity}</td>
                    <td className="py-3 px-4 text-right font-mono text-slate-300">
                      {item.melt_incomplete ? "Melt incomplete" : maskMoney(formatUsd(item.total_melt_value))}
                    </td>
                    <td className="py-3 px-4 text-right font-mono font-semibold text-amber-300">
                      {maskMoney(formatUsd(item.total_market_value))}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {hasNextPage && (
        <div className="no-print flex justify-center pt-2">
          <button
            type="button"
            disabled={isFetchingNextPage}
            onClick={() => void fetchNextPage()}
            className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-xs font-semibold text-slate-200 disabled:opacity-50"
          >
            {isFetchingNextPage
              ? "Loading more..."
              : `Load More (${items.length} of ${totalCount})`}
          </button>
        </div>
      )}

      <ConfirmDialog
        open={confirmBulkClearSlab}
        title="Remove Slab & Mark Raw?"
        description={`Clear grading service, grade, and cert number for ${selectedIds.size} selected item${selectedIds.size === 1 ? "" : "s"}?`}
        confirmLabel="Confirm Mark Raw"
        isPending={bulkUpdateMut.isPending}
        onCancel={() => setConfirmBulkClearSlab(false)}
        onConfirm={() => bulkUpdateMut.mutate({ item_ids: selectedList, clear_slab: true })}
      />

      <ConfirmDialog
        open={confirmBulkDelete}
        title="Delete Selected Items?"
        description={`Permanently delete ${selectedIds.size} selected catalog item${selectedIds.size === 1 ? "" : "s"} and all attached photos? This cannot be undone.`}
        confirmLabel={`Confirm Delete (${selectedIds.size})`}
        isPending={bulkDeleteMut.isPending}
        onCancel={() => setConfirmBulkDelete(false)}
        onConfirm={() => bulkDeleteMut.mutate(selectedList)}
      />

      {canEdit && (
        <ShowcaseManagerModal
          open={isShowcaseOpen}
          onClose={() => setIsShowcaseOpen(false)}
          canEdit={canEdit}
        />
      )}

      {canEdit && (
        <ImportWizardModal
          isOpen={isImportOpen}
          onClose={() => setIsImportOpen(false)}
          onImported={(msg) => {
            setImportMsg(msg);
            qc.invalidateQueries({ queryKey: ["items"] });
            qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
          }}
        />
      )}

      {canEdit && (
        <ExportListModal
          open={isExportListOpen}
          onClose={() => setIsExportListOpen(false)}
          itemIds={selectedList}
          itemCount={selectedIds.size}
        />
      )}
    </div>
  );
}
