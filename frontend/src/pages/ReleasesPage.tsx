import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarClock,
  Check,
  ExternalLink,
  Heart,
  Search,
  Sparkles,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useToast } from "../components/ToastProvider";
import {
  api,
  fetchReleaseHighlights,
  fetchReleaseProducers,
  fetchReleases,
  type UpcomingReleaseItem,
} from "../lib/api";
import { useWorkspacePermissions } from "../lib/workspaceContext";

const STATUS_TABS: Array<{ value: string; label: string }> = [
  { value: "", label: "All" },
  { value: "upcoming", label: "Upcoming" },
  { value: "released", label: "Recently Released" },
  { value: "announced", label: "Announced" },
];

const PRIORITY_PRODUCER_CHIPS: Array<{ slug: string; label: string }> = [
  { slug: "", label: "All Producers" },
  { slug: "us-mint", label: "U.S. Mint" },
  { slug: "geiger", label: "Geiger" },
  { slug: "goldback", label: "Goldbacks" },
  { slug: "royal-canadian-mint", label: "Royal Canadian Mint" },
  { slug: "royal-mint", label: "The Royal Mint" },
  { slug: "perth-mint", label: "Perth Mint" },
  { slug: "scottsdale-mint", label: "Scottsdale Mint" },
];

const CATEGORY_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "", label: "All Metals & Categories" },
  { value: "gold", label: "Gold" },
  { value: "silver", label: "Silver" },
  { value: "platinum", label: "Platinum" },
  { value: "palladium", label: "Palladium" },
  { value: "copper", label: "Copper" },
  { value: "currency", label: "Paper Currency / Goldbacks" },
  { value: "coin", label: "Coins" },
  { value: "bullion", label: "Bullion" },
];

function formatCountdownBadge(item: UpcomingReleaseItem): { text: string; tone: string } {
  if (item.release_date) {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const target = new Date(`${item.release_date}T00:00:00`);
    const diffDays = Math.round((target.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
    if (diffDays === 0) {
      return { text: "Drops Today", tone: "bg-amber-500/20 text-amber-300 border-amber-500/40" };
    }
    if (diffDays > 0) {
      return {
        text: diffDays === 1 ? "In 1 day" : `In ${diffDays} days · ${item.release_date}`,
        tone: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
      };
    }
    return {
      text: `Released · ${item.release_date}`,
      tone: "bg-slate-700/60 text-slate-300 border-slate-600",
    };
  }
  if (item.release_date_label) {
    return {
      text: item.release_date_label,
      tone: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    };
  }
  return {
    text: "Announced",
    tone: "bg-slate-700/60 text-slate-300 border-slate-600",
  };
}

export function ReleasesPage() {
  const { canEdit } = useWorkspacePermissions();
  const { pushToast } = useToast();
  const queryClient = useQueryClient();

  const [producer, setProducer] = useState("");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [addedIds, setAddedIds] = useState<Record<string, boolean>>({});

  const releasesQuery = useQuery({
    queryKey: ["releases", { producer, status, category, search, page }],
    queryFn: () =>
      fetchReleases({
        producer: producer || undefined,
        status: status || undefined,
        category: category || undefined,
        search: search.trim() || undefined,
        page,
        page_size: 24,
      }),
  });

  const producersQuery = useQuery({
    queryKey: ["releases-producers"],
    queryFn: fetchReleaseProducers,
  });

  const highlightsQuery = useQuery({
    queryKey: ["releases-highlights"],
    queryFn: fetchReleaseHighlights,
  });

  const wantListMutation = useMutation({
    mutationFn: (release: UpcomingReleaseItem) =>
      api.createWantItem({
        title_query: release.title,
        notes: [
          `Producer: ${release.producer_name}`,
          release.metal ? `Metal: ${release.metal}` : `Category: ${release.category}`,
          release.release_date_label ? `Release: ${release.release_date_label}` : "",
          `Source: ${release.source_url}`,
        ]
          .filter(Boolean)
          .join(" | "),
      }),
    onSuccess: (_data, release) => {
      setAddedIds((prev) => ({ ...prev, [release.id]: true }));
      void queryClient.invalidateQueries({ queryKey: ["wantlist"] });
      pushToast(`Added "${release.title}" to Want-List.`, "success");
    },
    onError: (err: Error) => {
      pushToast(err.message || "Could not add release to Want-List.", "error");
    },
  });

  const producerChips = useMemo(() => {
    const seen = new Set(PRIORITY_PRODUCER_CHIPS.map((p) => p.slug));
    const extras = (producersQuery.data ?? [])
      .filter((p) => !seen.has(p.producer_slug))
      .slice(0, 6)
      .map((p) => ({ slug: p.producer_slug, label: p.producer_name }));
    return [...PRIORITY_PRODUCER_CHIPS, ...extras];
  }, [producersQuery.data]);

  const items = releasesQuery.data?.items ?? [];
  const totalPages = releasesQuery.data?.total_pages ?? 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
            <CalendarClock className="h-6 w-6 text-amber-400" />
            Upcoming &amp; New Releases
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Nightly release radar across the U.S. Mint, Geiger Edelmetalle, Goldbacks, and top global mints.
          </p>
        </div>
        {highlightsQuery.data?.last_synced_at && (
          <span className="text-xs text-slate-400">
            Last synced: {new Date(highlightsQuery.data.last_synced_at).toLocaleDateString()}
          </span>
        )}
      </div>

      {highlightsQuery.data && highlightsQuery.data.upcoming.length > 0 && (
        <section className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4">
          <h2 className="text-sm font-semibold text-amber-300 flex items-center gap-1.5 mb-3">
            <Sparkles className="h-4 w-4" />
            Imminent Drops
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {highlightsQuery.data.upcoming.slice(0, 3).map((rel) => {
              const badge = formatCountdownBadge(rel);
              return (
                <div
                  key={rel.id}
                  className="rounded-lg border border-slate-800 bg-slate-900/80 p-3 flex flex-col justify-between gap-2"
                >
                  <div>
                    <span className="text-xs font-medium text-amber-400">{rel.producer_name}</span>
                    <p className="text-sm font-semibold text-slate-100 line-clamp-2 mt-0.5">{rel.title}</p>
                  </div>
                  <span className={`inline-flex self-start rounded-full border px-2 py-0.5 text-xs ${badge.tone}`}>
                    {badge.text}
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      )}

      <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
        <div className="flex flex-wrap items-center gap-2">
          {STATUS_TABS.map((tab) => {
            const active = status === tab.value;
            return (
              <button
                key={tab.label}
                type="button"
                onClick={() => {
                  setStatus(tab.value);
                  setPage(1);
                }}
                className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  active
                    ? "bg-amber-500 text-slate-950"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search coin, mint, or series..."
              aria-label="Search releases"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-amber-500 focus:outline-none"
            />
          </div>
          <select
            value={category}
            aria-label="Filter by metal or category"
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-amber-500 focus:outline-none"
          >
            {CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.label} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap gap-2">
          {producerChips.map((chip) => {
            const active = producer === chip.slug;
            return (
              <button
                key={chip.slug || "all"}
                type="button"
                onClick={() => {
                  setProducer(chip.slug);
                  setPage(1);
                }}
                className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                  active
                    ? "border-amber-400 bg-amber-500/20 text-amber-300"
                    : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
                }`}
              >
                {chip.label}
              </button>
            );
          })}
        </div>
      </div>

      {releasesQuery.isLoading ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
          Loading upcoming releases...
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400">
          No releases match your current filters.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((rel) => {
            const badge = formatCountdownBadge(rel);
            const isAdded = Boolean(addedIds[rel.id]);
            return (
              <article
                key={rel.id}
                className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-4 gap-3"
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <span className="inline-flex rounded-md bg-slate-800 px-2 py-0.5 text-xs font-medium text-amber-300">
                      {rel.producer_name}
                    </span>
                    <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs ${badge.tone}`}>
                      {badge.text}
                    </span>
                  </div>

                  <h3 className="text-base font-semibold text-slate-100 leading-snug">{rel.title}</h3>

                  {rel.summary && (
                    <p className="text-xs text-slate-400 line-clamp-3">{rel.summary}</p>
                  )}

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {rel.metal && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] uppercase tracking-wide text-slate-300">
                        {rel.metal}
                      </span>
                    )}
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] uppercase tracking-wide text-slate-300">
                      {rel.category}
                    </span>
                    {rel.mintage_limit && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                        Mintage: {rel.mintage_limit}
                      </span>
                    )}
                    {rel.issue_price && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                        {rel.issue_price}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-slate-800 pt-3">
                  <a
                    href={rel.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:text-sky-300"
                  >
                    Official Source
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>

                  <button
                    type="button"
                    disabled={!canEdit || isAdded || wantListMutation.isPending}
                    onClick={() => wantListMutation.mutate(rel)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                      isAdded
                        ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30"
                        : "bg-amber-500 text-slate-950 hover:bg-amber-400 disabled:opacity-50"
                    }`}
                  >
                    {isAdded ? (
                      <>
                        <Check className="h-3.5 w-3.5" />
                        Added to Want-List
                      </>
                    ) : (
                      <>
                        <Heart className="h-3.5 w-3.5" />
                        Add to Want-List
                      </>
                    )}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between border-t border-slate-800 pt-4 text-sm text-slate-300">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-700 px-3 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="rounded-lg border border-slate-700 px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
