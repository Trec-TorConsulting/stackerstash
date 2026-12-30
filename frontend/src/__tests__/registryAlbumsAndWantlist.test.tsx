import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { ApiError } from "../lib/api";
import {
  downloadTextFile,
  formatSigned,
  gradeBadgeText,
  groupTemplatesBySection,
  groupTemplatesBySubcategory,
  parseCustomSlots,
  templateSectionKey,
  templateSubcategoryKey,
} from "../lib/registryView";
import { AlbumsPage } from "../pages/AlbumsPage";
import { WantListPage } from "../pages/WantListPage";

const OWNER = { id: "ws-1", name: "Vault", slug: "vault", default_currency: "USD", role: "OWNER" } as never;
const VIEWER = { id: "ws-1", name: "Vault", slug: "vault", default_currency: "USD", role: "VIEWER" } as never;

function renderPage(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const summary: apiModule.RegistrySummary = {
  total_slots: 3,
  owned_slots: 2,
  missing_slots: 1,
  completion_pct: 66.67,
  average_grade: 55.5,
  total_score: 120.25,
  grading_services: { PCGS: 1, NONE: 1 },
};

const slotOwnedSlab: apiModule.RegistrySlot = {
  position: 1,
  label: "1881-S Morgan Dollar",
  weight: 1,
  is_key_date: false,
  status: "OWNED",
  manual_override: true,
  item: {
    id: "i1",
    title: "1881-S Morgan",
    year: "1881",
    mint_mark: "S",
    grading_service: "PCGS",
    grade: "MS65",
    is_slab: true,
    is_raw: false,
    badges: ["CAC"],
    thumbnail_url: "https://img/1.jpg",
  },
  grade_points: 65,
  bonus: 1,
  slot_score: 66,
  score_label: "PCGS",
  has_grade: true,
  market_value: "100.00",
};
const slotOwnedRaw: apiModule.RegistrySlot = {
  ...slotOwnedSlab,
  position: 2,
  label: "1893-S Morgan Dollar",
  is_key_date: true,
  manual_override: false,
  item: { ...(slotOwnedSlab.item as apiModule.RegistrySlotItem), id: "i2", grading_service: "NONE", grade: "", is_slab: false, is_raw: true, badges: ["RAW"], thumbnail_url: null },
  score_label: "Raw Est.",
};
const slotMissing: apiModule.RegistrySlot = {
  position: 3,
  label: "1895-O Morgan Dollar",
  weight: 1.5,
  is_key_date: false,
  status: "MISSING",
  manual_override: false,
  item: null,
  grade_points: 0,
  bonus: 0,
  slot_score: 0,
  score_label: "",
  has_grade: false,
  market_value: null,
};

const album: apiModule.RegistryAlbum = {
  id: "a1",
  name: "Morgans",
  template_id: "t1",
  template_slug: "morgan-dollars",
  category: "COIN",
  is_custom: false,
  summary,
  created_at: "2026-01-01T00:00:00Z",
};
const detail: apiModule.RegistryAlbumDetail = { ...album, slots: [slotOwnedSlab, slotOwnedRaw, slotMissing] };

const template: apiModule.RegistryTemplate = {
  id: "t1",
  slug: "morgan-dollars",
  name: "Morgan Dollars",
  category: "COIN",
  subcategory: "US_DOLLARS",
  description: "Complete Morgan silver dollar date and mint-mark set.",
  is_official: true,
  slot_count: 96,
  key_date_count: 15,
};
const templatePaper: apiModule.RegistryTemplate = {
  id: "t2",
  slug: "us-type-notes",
  name: "US Small-Size Type Notes",
  category: "PAPER",
  description: "Silver certs and FRNs.",
  is_official: true,
  slot_count: 20,
};
const templateCard: apiModule.RegistryTemplate = {
  id: "t3",
  slug: "pokemon-base-set",
  name: "Pokémon Base Set",
  category: "CARD",
  description: "",
  is_official: true,
  slot_count: 102,
};
const templateFallbackCoin: apiModule.RegistryTemplate = {
  id: "t4",
  slug: "legacy-type",
  name: "Legacy Type Set",
  category: "COIN",
  description: "",
  is_official: true,
  slot_count: 10,
};

function whatIfResult(overrides: Partial<apiModule.WhatIfResult> = {}): apiModule.WhatIfResult {
  return {
    slot_position: 3,
    slot_label: "1895-O Morgan Dollar",
    replaces_item_id: null,
    is_upgrade: false,
    is_new_slot: true,
    improves_set: true,
    current: summary,
    projected: { ...summary, total_score: 190.25, average_grade: 60, completion_pct: 100 },
    score_delta: 70,
    completion_delta: 33.33,
    average_grade_delta: 4.5,
    grade_gain: 65,
    candidate_score_label: "PCGS",
    cost: "1800.00",
    credit: "0.00",
    net_cost_delta: "1800.00",
    persisted: false,
    ...overrides,
  };
}

describe("registryView helpers", () => {
  it("parses custom slot CSV lines with validation", () => {
    const { slots, errors } = parseCustomSlots(
      [
        "label,year,mint,denomination,keywords,weight",
        "",
        "1893-S Morgan, 1893, s, Dollar, Morgan; silver , 1.5",
        "Just a label",
        ", 1900",
        "Bad year, abc",
        "Bad weight, 1900, , , , 99",
        "Year range, 99999",
      ].join("\n"),
    );
    expect(slots).toEqual([
      {
        label: "1893-S Morgan",
        match_criteria: { year: 1893, mint_mark: "S", denomination: "dollar", keywords_any: ["morgan", "silver"] },
        weight: 1.5,
      },
      { label: "Just a label", match_criteria: {}, weight: 1 },
    ]);
    expect(errors).toEqual([
      "Line 5: label is required.",
      'Line 6: invalid year "abc".',
      "Line 7: weight must be between 0 and 10.",
      'Line 8: invalid year "99999".',
    ]);
  });

  it("formats badges, deltas and downloads", () => {
    expect(gradeBadgeText({ grading_service: "PCGS", grade: "MS65", is_raw: false })).toBe("PCGS MS65");
    expect(gradeBadgeText({ grading_service: "NONE", grade: "", is_raw: true })).toBe("Raw");
    expect(gradeBadgeText({ grading_service: "NONE", grade: "AU", is_raw: true })).toBe("Raw AU");
    expect(formatSigned(2.5)).toBe("+2.50");
    expect(formatSigned(-1)).toBe("-1.00");
    expect(formatSigned(0, 1)).toBe("0.0");

    const create = vi.fn(() => "blob:x");
    const revoke = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: create, revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    downloadTextFile("a.csv", "x", "text/csv");
    expect(create).toHaveBeenCalled();
    expect(click).toHaveBeenCalled();
    expect(revoke).toHaveBeenCalledWith("blob:x");
    vi.unstubAllGlobals();
    click.mockRestore();
  });
});

describe("registry/want-list api client", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation(async () => new Response("{}", { status: 200 })));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("calls every registry and want-list endpoint", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const a = apiModule.api;
    await a.listRegistryTemplates();
    await a.listAlbums();
    await a.getAlbum("a/1");
    await a.createAlbum({ template_id: "t" });
    await a.deleteAlbum("a1");
    await a.autoMatchAlbum("a1");
    await a.assignAlbumSlot("a1", 3, null);
    await a.listSlotCandidates("a1", 3);
    await a.whatIfAlbum("a1", { grade: "MS65" });
    await a.listWantItems();
    await a.listWantItems({ q: "morgan", alerts_only: "" });
    await a.createWantItem({ title_query: "x" });
    await a.updateWantItem("w1", { auto_alert: true });
    await a.deleteWantItem("w1");
    await a.addMissingSlotsToWantList("a1");
    await a.getTradeList();
    await a.exportTradeList("csv");
    const urls = fetchMock.mock.calls.map((c) => c[0]);
    expect(urls).toEqual([
      "/api/v1/registry/templates",
      "/api/v1/registry/sets/",
      "/api/v1/registry/sets/a%2F1",
      "/api/v1/registry/sets/",
      "/api/v1/registry/sets/a1",
      "/api/v1/registry/sets/a1/auto-match",
      "/api/v1/registry/sets/a1/slots/3",
      "/api/v1/registry/sets/a1/slots/3/candidates",
      "/api/v1/registry/sets/a1/what-if",
      "/api/v1/wantlist/",
      "/api/v1/wantlist/?q=morgan",
      "/api/v1/wantlist/",
      "/api/v1/wantlist/w1",
      "/api/v1/wantlist/w1",
      "/api/v1/wantlist/add-missing-slots",
      "/api/v1/wantlist/trade-list",
      "/api/v1/wantlist/trade-list/export?format=csv",
    ]);
  });
});

describe("AlbumsPage", () => {
  afterEach(() => vi.restoreAllMocks());

  function mockAlbums(albums = [album]) {
    vi.spyOn(apiModule.api, "listAlbums").mockResolvedValue(albums);
    vi.spyOn(apiModule.api, "listRegistryTemplates").mockResolvedValue([template]);
    vi.spyOn(apiModule.api, "getAlbum").mockResolvedValue(detail);
  }

  it("renders the visual slot grid with owned/missing slots, completion and score", async () => {
    mockAlbums();
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    expect(await screen.findByTestId("stat-completion")).toHaveTextContent("66.7%");
    expect(screen.getByTestId("stat-owned")).toHaveTextContent("2 / 1");
    expect(screen.getByTestId("stat-average")).toHaveTextContent("55.50");
    expect(screen.getByTestId("stat-score")).toHaveTextContent("120.25");
    expect(screen.getByTestId("stat-graders")).toHaveTextContent("PCGS 1 · Raw 1");

    const slab = screen.getByTestId("slot-1");
    expect(slab).toHaveAttribute("data-status", "OWNED");
    expect(within(slab).getByText("PCGS MS65")).toBeInTheDocument();
    expect(within(slab).getByText("Slab")).toBeInTheDocument();
    expect(within(slab).getByText("CAC")).toBeInTheDocument();
    expect(within(slab).getByText("pinned")).toBeInTheDocument();

    const raw = screen.getByTestId("slot-2");
    expect(within(raw).getAllByText("Raw").length).toBe(2);
    expect(within(raw).getAllByText("Raw Est.").length).toBe(1);
    expect(within(raw).getByTitle("Key date")).toBeInTheDocument();

    const missing = screen.getByTestId("slot-3");
    expect(missing).toHaveAttribute("data-status", "MISSING");
    expect(within(missing).getByText("Not owned")).toBeInTheDocument();
  });

  it("creates albums from a template and shows the plan-limit upgrade prompt", async () => {
    mockAlbums([]);
    const create = vi
      .spyOn(apiModule.api, "createAlbum")
      .mockRejectedValueOnce(new ApiError("Your Free plan includes 1 starter album.", { status: 402, code: "PLAN_LIMIT_REACHED" }))
      .mockResolvedValueOnce(detail);
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    expect(await screen.findByText(/No albums yet/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    expect(await screen.findByText("Choose a template.")).toBeInTheDocument();

    await screen.findByRole("option", { name: "Morgan Dollars (96 slots)" });
    fireEvent.change(screen.getByLabelText("Template"), { target: { value: "t1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    expect(await screen.findByText(/Free plan includes 1 starter album/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upgrade Plan" })).toHaveAttribute("href", "/settings#billing");

    fireEvent.change(screen.getByLabelText("Album name"), { target: { value: " Mine " } });
    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    expect(create.mock.calls[1][0]).toEqual({ template_id: "t1", name: "Mine" });
    expect(await screen.findByText("Album \"Morgans\" created.")).toBeInTheDocument();
  });

  it("builds a custom set with validation", async () => {
    mockAlbums([]);
    const create = vi.spyOn(apiModule.api, "createAlbum").mockResolvedValue(detail);
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    await screen.findByText(/No albums yet/);
    fireEvent.click(screen.getByRole("button", { name: "Custom Set Builder" }));
    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    expect(await screen.findByText("Give your custom set a name.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Album name"), { target: { value: "My Eagles" } });
    fireEvent.change(screen.getByLabelText("Custom slots"), { target: { value: "x, nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    expect(await screen.findByText(/invalid year/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Custom slots"), { target: { value: "\n" } });
    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    expect(await screen.findByText("Add at least one slot.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Custom slots"), { target: { value: "2019 ASE, 2019, , dollar, eagle" } });
    fireEvent.click(screen.getByRole("button", { name: "Create album" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0][0]).toEqual({
      name: "My Eagles",
      custom_slots: [
        { label: "2019 ASE", match_criteria: { year: 2019, denomination: "dollar", keywords_any: ["eagle"] }, weight: 1 },
      ],
    });
    fireEvent.click(screen.getByRole("button", { name: "From template" }));
    expect(screen.getByLabelText("Template")).toBeInTheDocument();
  });

  it("filters templates by high-level section, denomination drill-down, search, and previews selected template", async () => {
    vi.spyOn(apiModule.api, "listAlbums").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "listRegistryTemplates").mockResolvedValue([
      template,
      templatePaper,
      templateCard,
      templateFallbackCoin,
    ]);
    expect(templateSubcategoryKey(templatePaper)).toBe("CURRENCY");
    expect(templateSubcategoryKey(templateCard)).toBe("CARDS");
    expect(templateSubcategoryKey(templateFallbackCoin)).toBe("US_TYPE");
    expect(templateSectionKey(template)).toBe("US_COINS");
    expect(templateSectionKey(templatePaper)).toBe("US_PAPER");
    expect(templateSectionKey(templateCard)).toBe("CARDS");
    expect(
      groupTemplatesBySubcategory([template, templatePaper, templateCard]).map((g) => g.key),
    ).toEqual(["US_DOLLARS", "CURRENCY", "CARDS"]);
    expect(
      groupTemplatesBySection([template, templatePaper, templateCard, templateFallbackCoin]).map((g) => g.label),
    ).toEqual(["U.S. Coins", "U.S. Paper & Goldbacks", "Trading Cards"]);

    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    expect(await screen.findByRole("button", { name: "All (4)" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const select = screen.getByLabelText("Template");
    // Top-level sections appear as <optgroup> headers on "All"
    const topGroupLabels = Array.from(select.querySelectorAll("optgroup")).map((g) => g.label);
    expect(topGroupLabels).toEqual(["U.S. Coins", "U.S. Paper & Goldbacks", "Trading Cards"]);

    // Selecting a template displays its preview card with section · denomination and key dates
    fireEvent.change(select, { target: { value: "t1" } });
    const preview = await screen.findByTestId("selected-template-preview");
    expect(within(preview).getByText(/Complete Morgan silver dollar/)).toBeInTheDocument();
    expect(within(preview).getByText("U.S. Coins · U.S. Dollars")).toBeInTheDocument();
    expect(within(preview).getByText("15 key dates")).toBeInTheDocument();

    // Selecting "U.S. Coins" shows denomination sub-filters and denomination <optgroup>s
    fireEvent.click(screen.getByRole("button", { name: "U.S. Coins (2)" }));
    expect(screen.getByRole("button", { name: "All U.S. Coins" })).toBeInTheDocument();
    expect(Array.from(select.querySelectorAll("optgroup")).map((g) => g.label)).toEqual([
      "U.S. Type Sets",
      "U.S. Dollars",
    ]);

    // Drilling down to a single denomination shows flat options (no optgroup)
    fireEvent.click(screen.getByRole("button", { name: "U.S. Dollars (1)" }));
    expect(select.querySelectorAll("optgroup").length).toBe(0);
    expect(screen.getByRole("option", { name: "Morgan Dollars (96 slots)" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Legacy Type Set (10 slots)" })).not.toBeInTheDocument();

    // Single-subcategory section ("U.S. Paper & Goldbacks") hides denomination sub-filter and renders flat options
    fireEvent.click(screen.getByRole("button", { name: "U.S. Paper & Goldbacks (1)" }));
    expect(screen.queryByRole("group", { name: "Template denomination filter" })).not.toBeInTheDocument();
    expect(select.querySelectorAll("optgroup").length).toBe(0);
    expect(screen.getByRole("option", { name: "US Small-Size Type Notes (20 slots)" })).toBeInTheDocument();

    // Reset to All and search
    fireEvent.click(screen.getByRole("button", { name: "All (4)" }));
    fireEvent.change(screen.getByLabelText("Search templates"), { target: { value: "morgan" } });
    expect(screen.getByRole("option", { name: "Morgan Dollars (96 slots)" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Pokémon Base Set (102 slots)" })).not.toBeInTheDocument();

    // Clearing search restores all high-level section groups
    fireEvent.change(screen.getByLabelText("Search templates"), { target: { value: "" } });
    expect(Array.from(select.querySelectorAll("optgroup")).map((g) => g.label)).toEqual([
      "U.S. Coins",
      "U.S. Paper & Goldbacks",
      "Trading Cards",
    ]);
  });

  it("auto-matches, adds missing slots to the want-list, switches albums and deletes", async () => {
    const second = { ...album, id: "a2", name: "Cents" };
    mockAlbums([album, second]);
    const auto = vi.spyOn(apiModule.api, "autoMatchAlbum").mockResolvedValue(detail);
    const addMissing = vi
      .spyOn(apiModule.api, "addMissingSlotsToWantList")
      .mockResolvedValueOnce({ created: 1, skipped: 0, items: [] })
      .mockResolvedValueOnce({ created: 0, skipped: 1, items: [] });
    const del = vi.spyOn(apiModule.api, "deleteAlbum").mockResolvedValue(undefined);
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);

    await screen.findByTestId("stat-completion");
    fireEvent.click(screen.getByRole("button", { name: /Auto-match vault/ }));
    await waitFor(() => expect(auto).toHaveBeenCalledWith("a1"));
    expect(await screen.findByText("Auto-match complete.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Add Missing Slots to Want-List/ }));
    expect(await screen.findByText("Added 1 missing slot to your Want-List.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add Missing Slots to Want-List/ }));
    expect(await screen.findByText("Every missing slot is already on your Want-List.")).toBeInTheDocument();
    expect(addMissing).toHaveBeenCalledWith("a1");

    fireEvent.click(screen.getByRole("tab", { name: /Cents/ }));
    await waitFor(() => expect(apiModule.api.getAlbum).toHaveBeenCalledWith("a2"));

    fireEvent.click(await screen.findByRole("button", { name: /Delete album/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: /Delete album/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete album" }));
    await waitFor(() => expect(del).toHaveBeenCalled());
    expect(await screen.findByText("Album deleted.")).toBeInTheDocument();
  });

  it("surfaces auto-match, add-missing and delete errors", async () => {
    mockAlbums();
    vi.spyOn(apiModule.api, "autoMatchAlbum").mockRejectedValue(new Error(""));
    vi.spyOn(apiModule.api, "addMissingSlotsToWantList").mockRejectedValue(new Error(""));
    vi.spyOn(apiModule.api, "deleteAlbum").mockRejectedValue(new Error("nope"));
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    await screen.findByTestId("stat-completion");
    fireEvent.click(screen.getByRole("button", { name: /Auto-match vault/ }));
    expect(await screen.findByText("Auto-match failed.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add Missing Slots to Want-List/ }));
    expect(await screen.findByText("Failed to add missing slots.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Delete album/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete album" }));
    expect(await screen.findByText("nope")).toBeInTheDocument();
  });

  it("assigns and clears slots through the picker", async () => {
    mockAlbums();
    const candidates = vi
      .spyOn(apiModule.api, "listSlotCandidates")
      .mockResolvedValueOnce([{ item: { ...(slotOwnedSlab.item as apiModule.RegistrySlotItem), id: "i9" }, specificity: 3, grade_points: 65 }])
      .mockResolvedValueOnce([])
      .mockResolvedValue([]);
    const assign = vi.spyOn(apiModule.api, "assignAlbumSlot").mockResolvedValue(detail);
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    await screen.findByTestId("stat-completion");

    fireEvent.click(screen.getByRole("button", { name: "Assign slot 1895-O Morgan Dollar" }));
    expect(await screen.findByText("1881-S Morgan")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Use this" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("a1", 3, "i9"));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Use this" })).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "Change slot 1881-S Morgan Dollar" }));
    expect(await screen.findByText("No matching vault items for this slot.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear slot" }));
    await waitFor(() => expect(assign).toHaveBeenLastCalledWith("a1", 1, null));

    fireEvent.click(screen.getByRole("button", { name: "Change slot 1893-S Morgan Dollar" }));
    await screen.findByText("No matching vault items for this slot.");
    fireEvent.click(screen.getByRole("button", { name: "Close slot picker" }));
    expect(candidates).toHaveBeenCalled();
  });

  it("reports slot assignment failures", async () => {
    mockAlbums();
    vi.spyOn(apiModule.api, "listSlotCandidates").mockResolvedValue([
      { item: slotOwnedSlab.item as apiModule.RegistrySlotItem, specificity: 1, grade_points: 65 },
    ]);
    vi.spyOn(apiModule.api, "assignAlbumSlot").mockRejectedValue(new Error(""));
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    await screen.findByTestId("stat-completion");
    fireEvent.click(screen.getByRole("button", { name: "Assign slot 1895-O Morgan Dollar" }));
    fireEvent.click(await screen.findByRole("button", { name: "Use this" }));
    expect(await screen.findByText("Failed to update slot.")).toBeInTheDocument();
  });

  it("is read-only for viewers but still offers the What If simulator", async () => {
    mockAlbums();
    renderPage(<AlbumsPage activeWorkspace={VIEWER} />);
    await screen.findByTestId("stat-completion");
    expect(screen.queryByRole("form", { name: "Create album" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Auto-match vault/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Delete album/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /Assign slot/ })).toBeNull();
    expect(screen.getByRole("button", { name: /What If\?/ })).toBeInTheDocument();
  });

  it("shows load errors", async () => {
    vi.spyOn(apiModule.api, "listAlbums").mockRejectedValue(new Error("boom"));
    vi.spyOn(apiModule.api, "listRegistryTemplates").mockResolvedValue([]);
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    expect(await screen.findByText("Unable to load albums.")).toBeInTheDocument();
  });

  it("shows detail load errors and the loading state", async () => {
    vi.spyOn(apiModule.api, "listAlbums").mockResolvedValue([album]);
    vi.spyOn(apiModule.api, "listRegistryTemplates").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getAlbum").mockRejectedValue(new Error("boom"));
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    expect(await screen.findByText("Loading albums…")).toBeInTheDocument();
    expect(await screen.findByText("Unable to load this album.")).toBeInTheDocument();
  });

  it("runs the What If? simulator and shows projected deltas without saving", async () => {
    mockAlbums();
    const whatIf = vi
      .spyOn(apiModule.api, "whatIfAlbum")
      .mockResolvedValueOnce(whatIfResult())
      .mockResolvedValueOnce(
        whatIfResult({ is_new_slot: false, is_upgrade: true, credit: "900.00", net_cost_delta: "900.00", score_delta: 3 }),
      )
      .mockResolvedValueOnce(whatIfResult({ is_new_slot: false, improves_set: false, score_delta: 0 }))
      .mockRejectedValueOnce(new ApiError('The "What If?" upgrade simulator requires a Plus or Unlimited plan.', { status: 402 }))
      .mockRejectedValueOnce(new Error(""));
    renderPage(<AlbumsPage activeWorkspace={OWNER} />);
    await screen.findByTestId("stat-completion");
    fireEvent.click(screen.getByRole("button", { name: /What If\?/ }));

    const dialog = await screen.findByRole("dialog", { name: "What If? upgrade simulator" });
    const run = within(dialog).getByRole("button", { name: "Run simulation" });
    fireEvent.click(run);
    expect(await within(dialog).findByText("Enter the candidate's grade (e.g. MS65).")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Candidate grade"), { target: { value: "MS65" } });
    fireEvent.change(within(dialog).getByLabelText("Candidate price"), { target: { value: "-5" } });
    fireEvent.click(run);
    expect(await within(dialog).findByText("Cost must be a positive number.")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Candidate price"), { target: { value: "1800" } });
    fireEvent.change(within(dialog).getByLabelText("Target slot"), { target: { value: "3" } });
    fireEvent.change(within(dialog).getByLabelText("Candidate title"), { target: { value: "1895-O Morgan" } });
    fireEvent.change(within(dialog).getByLabelText("Candidate year"), { target: { value: "1895" } });
    fireEvent.change(within(dialog).getByLabelText("Candidate mint mark"), { target: { value: "O" } });
    fireEvent.change(within(dialog).getByLabelText("Candidate denomination"), { target: { value: "Dollar" } });
    fireEvent.change(within(dialog).getByLabelText("Candidate grader"), { target: { value: "NGC" } });
    fireEvent.click(within(dialog).getByLabelText("CAC sticker"));
    fireEvent.click(within(dialog).getByLabelText("EPQ / PPQ"));
    fireEvent.click(within(dialog).getByLabelText("Sell replaced coin"));
    fireEvent.click(run);

    await waitFor(() => expect(whatIf).toHaveBeenCalledTimes(1));
    expect(whatIf.mock.calls[0]).toEqual([
      "a1",
      expect.objectContaining({
        slot_position: 3,
        title: "1895-O Morgan",
        year: "1895",
        mint_mark: "O",
        denomination: "Dollar",
        grading_service: "NGC",
        grade: "MS65",
        cac: true,
        epq: true,
        cost: "1800",
        sell_replaced: false,
      }),
    ]);
    const result = await within(dialog).findByRole("region", { name: "Simulation result" });
    expect(within(result).getByText(/new slot filled/)).toBeInTheDocument();
    expect(within(result).getByText("190.25")).toBeInTheDocument();
    expect(within(result).getByText("+70.00")).toBeInTheDocument();
    expect(within(result).getByText("+33.33 pts")).toBeInTheDocument();
    expect(within(result).getByTestId("what-if-cost")).toHaveTextContent("Net $1800.00");
    expect(within(result).getByText(/no vault or album data was changed/)).toBeInTheDocument();

    fireEvent.click(run);
    expect(await within(dialog).findByText(/— upgrade/)).toBeInTheDocument();
    expect(within(dialog).getByTestId("what-if-cost")).toHaveTextContent("credit for replaced coin $900.00");

    fireEvent.click(run);
    expect(await within(dialog).findByText(/no improvement/)).toBeInTheDocument();

    fireEvent.click(run);
    expect(await within(dialog).findByText(/requires a Plus or Unlimited plan/)).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Upgrade Plan" })).toBeInTheDocument();
    expect(within(dialog).queryByRole("region", { name: "Simulation result" })).toBeNull();

    fireEvent.click(run);
    expect(await within(dialog).findByText("Simulation failed.")).toBeInTheDocument();
    expect(within(dialog).queryByRole("link", { name: "Upgrade Plan" })).toBeNull();

    fireEvent.click(within(dialog).getByRole("button", { name: "Close What If simulator" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "What If? upgrade simulator" })).toBeNull());
  });
});

describe("WantListPage", () => {
  afterEach(() => vi.restoreAllMocks());

  const want: apiModule.WantListItem = {
    id: "w1",
    title_query: "1893-S Morgan Dollar",
    max_price: "4000.00",
    min_grade: "VF30",
    grading_service: "PCGS",
    auto_alert: true,
    source_album_id: null,
    source_position: null,
    notes: "",
    is_fulfilled: false,
    last_checked_at: null,
    last_alert_at: "2026-02-01T00:00:00Z",
    last_match_title: "1893-S PCGS VF30",
    last_match_price: "3900.00",
    last_match_url: "https://www.ebay.com/itm/1",
    created_at: "2026-01-01T00:00:00Z",
  };
  const plain: apiModule.WantListItem = {
    ...want,
    id: "w2",
    title_query: "Any Buffalo Nickel",
    max_price: null,
    min_grade: "",
    grading_service: "",
    auto_alert: false,
    last_alert_at: null,
    last_match_price: null,
    last_match_url: "",
  };

  it("lists items, shows the latest hit and toggles alerts / acquired / delete", async () => {
    const list = vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([want, plain, { ...want, id: "w3", title_query: "Unsafe", last_match_url: "javascript:alert(1)", is_fulfilled: true }]);
    const update = vi.spyOn(apiModule.api, "updateWantItem").mockResolvedValue(want);
    const del = vi.spyOn(apiModule.api, "deleteWantItem").mockResolvedValue(undefined);
    renderPage(<WantListPage activeWorkspace={OWNER} />);

    expect(await screen.findByText("1893-S Morgan Dollar")).toBeInTheDocument();
    expect(screen.getAllByText(/Max \$4000.00 • min VF30 • PCGS • alerts on/).length).toBe(2);
    expect(screen.getByText("No target price")).toBeInTheDocument();
    const hits = screen.getAllByTestId("want-hit");
    expect(within(hits[0]).getByRole("link", { name: /View/ })).toHaveAttribute("href", "https://www.ebay.com/itm/1");
    expect(within(hits[1]).queryByRole("link")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Turn off alerts for 1893-S Morgan Dollar" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("w1", { auto_alert: false }));
    fireEvent.click(screen.getByRole("button", { name: "Turn on alerts for Any Buffalo Nickel" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("w2", { auto_alert: true }));
    fireEvent.click(screen.getByRole("button", { name: "Mark acquired Any Buffalo Nickel" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("w2", { is_fulfilled: true }));
    fireEvent.click(screen.getByRole("button", { name: "Reopen Unsafe" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("w3", { is_fulfilled: false }));

    fireEvent.click(screen.getByRole("button", { name: "Delete Any Buffalo Nickel" }));
    await waitFor(() => expect(del).toHaveBeenCalled());
    expect(del.mock.calls[0][0]).toBe("w2");
    expect(await screen.findByText("Removed from Want-List.")).toBeInTheDocument();

    // server-side filters feed the query
    fireEvent.change(screen.getByLabelText("Search want-list"), { target: { value: "morgan" } });
    fireEvent.change(screen.getByLabelText("Filter by grader"), { target: { value: "PCGS" } });
    fireEvent.click(screen.getByLabelText("Alerts on"));
    fireEvent.click(screen.getByLabelText("Show acquired"));
    await waitFor(() =>
      expect(list).toHaveBeenLastCalledWith({
        q: "morgan",
        grading_service: "PCGS",
        alerts_only: "true",
        include_fulfilled: "true",
      }),
    );
  });

  it("filters by target price and minimum grade client-side", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([want, plain]);
    renderPage(<WantListPage activeWorkspace={OWNER} />);
    await screen.findByText("1893-S Morgan Dollar");
    fireEvent.change(screen.getByLabelText("Filter max price"), { target: { value: "1000" } });
    expect(await screen.findByText(/Nothing here yet/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filter max price"), { target: { value: "5000" } });
    expect(await screen.findByText("1893-S Morgan Dollar")).toBeInTheDocument();
    expect(screen.queryByText("Any Buffalo Nickel")).toBeNull();
    fireEvent.change(screen.getByLabelText("Filter max price"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Filter min grade"), { target: { value: "vf" } });
    expect(await screen.findByText("1893-S Morgan Dollar")).toBeInTheDocument();
    expect(screen.queryByText("Any Buffalo Nickel")).toBeNull();
    fireEvent.change(screen.getByLabelText("Filter min grade"), { target: { value: "ms" } });
    expect(await screen.findByText(/Nothing here yet/)).toBeInTheDocument();
  });

  it("adds items with validation and plan-limit prompts", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([]);
    const create = vi
      .spyOn(apiModule.api, "createWantItem")
      .mockRejectedValueOnce(new ApiError("Automated want-list price alerts require a Plus or Unlimited plan.", { status: 402 }))
      .mockRejectedValueOnce(new Error(""))
      .mockResolvedValueOnce(want);
    renderPage(<WantListPage activeWorkspace={OWNER} />);
    await screen.findByText(/Nothing here yet/);

    fireEvent.click(screen.getByRole("button", { name: "Add to Want-List" }));
    expect(await screen.findByText(/Describe what you want/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Want title"), { target: { value: "1893-S Morgan Dollar" } });
    fireEvent.change(screen.getByLabelText("Max price"), { target: { value: "-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Add to Want-List" }));
    expect(await screen.findByText("Enter a valid target price.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Max price"), { target: { value: "" } });
    fireEvent.click(screen.getByLabelText(/Alert me when/));
    fireEvent.click(screen.getByRole("button", { name: "Add to Want-List" }));
    expect(await screen.findByText("Set a target price to enable alerts.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Max price"), { target: { value: "4000" } });
    fireEvent.change(screen.getByLabelText("Min grade"), { target: { value: "VF30" } });
    fireEvent.change(screen.getByLabelText("Grader"), { target: { value: "PCGS" } });
    fireEvent.click(screen.getByRole("button", { name: "Add to Want-List" }));
    expect(await screen.findByText(/require a Plus or Unlimited plan/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upgrade Plan" })).toBeInTheDocument();
    expect(create.mock.calls[0][0]).toEqual({
      title_query: "1893-S Morgan Dollar",
      max_price: 4000,
      min_grade: "VF30",
      grading_service: "PCGS",
      auto_alert: true,
    });

    fireEvent.click(screen.getByRole("button", { name: "Add to Want-List" }));
    expect(await screen.findByText("Failed to add item.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Upgrade Plan" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Add to Want-List" }));
    expect(await screen.findByText("Added to your Want-List.")).toBeInTheDocument();
    expect(screen.getByLabelText("Want title")).toHaveValue("");
  });

  it("shows update and delete errors and load errors", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([want]);
    vi.spyOn(apiModule.api, "updateWantItem").mockRejectedValue(new Error(""));
    vi.spyOn(apiModule.api, "deleteWantItem").mockRejectedValue(new Error(""));
    renderPage(<WantListPage activeWorkspace={OWNER} />);
    await screen.findByText("1893-S Morgan Dollar");
    fireEvent.click(screen.getByRole("button", { name: /Turn off alerts/ }));
    expect(await screen.findByText("Failed to update item.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Delete 1893-S/ }));
    expect(await screen.findByText("Failed to remove item.")).toBeInTheDocument();
  });

  it("shows a load error and is read-only for viewers", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockRejectedValue(new Error("boom"));
    renderPage(<WantListPage activeWorkspace={VIEWER} />);
    expect(await screen.findByText("Unable to load want-list.")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Add want-list item" })).toBeNull();
  });

  it("hides editing controls for viewers", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([want]);
    renderPage(<WantListPage activeWorkspace={VIEWER} />);
    await screen.findByText("1893-S Morgan Dollar");
    expect(screen.queryByRole("button", { name: /Turn off alerts/ })).toBeNull();
  });

  const trade: apiModule.TradeListItem[] = [
    { id: "t1", title: "1881-S Morgan", year: "1881", mint_mark: "S", grading_service: "PCGS", grade: "MS65", status: "FOR_TRADE", quantity: 2, estimated_value: "120.00" },
    { id: "t2", title: "Keeper cent", year: "1909", mint_mark: "", grading_service: "Raw", grade: "", status: "FOR_SALE", quantity: 1, estimated_value: null },
  ];

  it("shows the Trade-List and exports CSV / copies text", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getTradeList").mockResolvedValue(trade);
    const exp = vi
      .spyOn(apiModule.api, "exportTradeList")
      .mockResolvedValue({ format: "csv", filename: "trade-list.csv", content_type: "text/csv", content: "a,b" });
    const create = vi.fn(() => "blob:x");
    vi.stubGlobal("URL", { createObjectURL: create, revokeObjectURL: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    renderPage(<WantListPage activeWorkspace={OWNER} />);
    fireEvent.click(screen.getByRole("tab", { name: "Trade-List" }));
    expect(await screen.findByText("1881-S Morgan")).toBeInTheDocument();
    const tradeList = screen.getByRole("list");
    expect(within(tradeList).getByText("For Trade")).toBeInTheDocument();
    expect(within(tradeList).getByText("For Sale")).toBeInTheDocument();
    expect(screen.getByText("~$120.00")).toBeInTheDocument();
    expect(screen.getByText(/x2/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Export CSV/ }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(exp).toHaveBeenCalledWith("csv");

    exp.mockResolvedValueOnce({ format: "text", filename: "t.txt", content_type: "text/plain", content: "TEXT" });
    fireEvent.click(screen.getByRole("button", { name: /Copy text/ }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("TEXT"));
    expect(await screen.findByText("Trade-List copied to clipboard.")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("handles empty/error trade-list states and export failures", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([]);
    const getTrade = vi.spyOn(apiModule.api, "getTradeList").mockResolvedValue([]);
    renderPage(<WantListPage activeWorkspace={OWNER} />);
    fireEvent.click(screen.getByRole("tab", { name: "Trade-List" }));
    expect(await screen.findByText("No items are marked For Sale or For Trade.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export CSV/ })).toBeDisabled();

    getTrade.mockRejectedValue(new Error("boom"));
    fireEvent.click(screen.getByRole("tab", { name: "Want-List" }));
    fireEvent.click(screen.getByRole("tab", { name: "Trade-List" }));
  });

  it("surfaces trade-list load, export and copy errors", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getTradeList").mockResolvedValue(trade);
    vi.spyOn(apiModule.api, "exportTradeList").mockRejectedValue(new Error(""));
    renderPage(<WantListPage activeWorkspace={OWNER} />);
    fireEvent.click(screen.getByRole("tab", { name: "Trade-List" }));
    await screen.findByText("1881-S Morgan");
    fireEvent.click(screen.getByRole("button", { name: /Export CSV/ }));
    expect(await screen.findByText("Export failed.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Copy text/ }));
    expect(await screen.findByText("Copy failed.")).toBeInTheDocument();
  });

  it("shows a trade-list load error", async () => {
    vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getTradeList").mockRejectedValue(new Error("boom"));
    renderPage(<WantListPage activeWorkspace={OWNER} />);
    fireEvent.click(screen.getByRole("tab", { name: "Trade-List" }));
    expect(await screen.findByText("Unable to load trade-list.")).toBeInTheDocument();
  });
});
