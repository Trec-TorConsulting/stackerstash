import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import * as apiModule from "../lib/api";
import * as emergencyApiMod from "../lib/emergencyApi";
import * as gradingApiMod from "../lib/gradingApi";
import * as groupGradingApiMod from "../lib/groupGradingApi";
import * as liquidityApiMod from "../lib/liquidityApi";
import * as reportsApiMod from "../lib/reportsApi";
import * as dealerApiMod from "../lib/dealerApi";
import * as posApiMod from "../lib/posApi";
import { stubContainerTagsIndexedDB } from "./testIdb";

vi.mock("../lib/offlineCache", () => ({
  clearOfflineCache: vi.fn().mockResolvedValue(undefined),
  setActiveOfflineUserId: vi.fn(),
}));

const USER: apiModule.AuthUser = {
  id: "u1",
  email: "u@example.com",
  display_name: "U",
  is_staff: false,
  is_superuser: false,
  workspace: { id: "ws-1", name: "Primary", slug: "primary", default_currency: "USD", role: "OWNER" },
  workspaces: [{ id: "ws-1", name: "Primary", slug: "primary", default_currency: "USD", role: "OWNER" }],
  plan: {
    tier: "DEALER_PRO",
    name: "Dealer Pro",
    max_vaults: null,
    max_items: null,
    owned_vault_count: 1,
    active_item_count: 0,
    enforce_tiers: true,
    dedicated_server: false,
    dealer_suite: true,
  },
};

function mount(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  stubContainerTagsIndexedDB();
  localStorage.clear();
  apiModule.setAuthToken("tok");
  vi.spyOn(apiModule.api, "me").mockResolvedValue(USER);
  vi.spyOn(apiModule.api, "listPendingInvites").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "getItems").mockResolvedValue([] as never);
  vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([] as never);
  vi.spyOn(liquidityApiMod.liquidityApi, "listSkus").mockResolvedValue([]);
  vi.spyOn(liquidityApiMod.liquidityApi, "listDeals").mockResolvedValue([]);
  vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([]);
  vi.spyOn(groupGradingApiMod.groupGradingApi, "listBatches").mockResolvedValue([]);
  vi.spyOn(reportsApiMod.reportsApi, "getInsuranceProfile").mockResolvedValue({
    carrier_preset: "CHUBB",
    policy_limit: "0",
    itemization_threshold: "0",
    policy_number: "",
    carrier_name: "",
    notes: "",
    acquisition_alert_days: 30,
    scheduled_items: [],
    scheduled_total: "0",
    coverage_gap: "0",
    acquisition_flags: [],
  });
  vi.spyOn(reportsApiMod.reportsApi, "getEstateContacts").mockResolvedValue({
    spouse_name: "",
    spouse_phone: "",
    spouse_email: "",
    executor_name: "",
    executor_phone: "",
    executor_email: "",
    attorney_name: "",
    attorney_phone: "",
    attorney_email: "",
    cpa_name: "",
    cpa_phone: "",
    cpa_email: "",
    trusted_lcs_name: "",
    trusted_lcs_phone: "",
    trusted_lcs_notes: "",
    bullion_floor_pct_of_spot: "95",
    additional_instructions: "",
  });
  vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([]);
  vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([]);
  vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "listAlertRules").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "listAlbums").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "listWantItems").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "listTaxLots").mockResolvedValue([]);
  vi.spyOn(dealerApiMod.dealerApi, "getSettings").mockResolvedValue({
    payout_pcts: {},
    default_payout_pcts: {},
    default_hold_days: 14,
    id_retention_days: 90,
    line_kinds: [],
  } as never);
  vi.spyOn(dealerApiMod.dealerApi, "listBuyTickets").mockResolvedValue([]);
  vi.spyOn(posApiMod.posApi, "getSettings").mockResolvedValue({
    cost_cipher: "X",
    default_state_code: "TX",
    local_tax_rate: "0",
    card_surcharge_pct: "0",
    receipt_footer: "",
    shop_name: "Shop",
    tax_rule_overrides: {},
  } as never);
  vi.spyOn(posApiMod.posApi, "listTaxRules").mockResolvedValue([]);
  vi.spyOn(posApiMod.posApi, "catalog").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "getTaxSummary").mockResolvedValue({
    year: 2025,
    realized_gain: "0",
    realized_loss: "0",
    net_gain: "0",
    short_term_gain: "0",
    long_term_gain: "0",
    collectible_gain: "0",
    estimated_tax: "0",
  } as never);
});

describe("App lazy imports for new workspace pages", () => {
  it.each([
    ["/deals", /Deal Finder/],
    ["/submissions", /Grading Submissions/],
    ["/group-grading", /Group Grading Hub/],
    ["/insurance", /Insurance & Estate/],
    ["/emergency", /Emergency Access/],
    ["/verification", /Verification Lab/],
    ["/alerts", /Price Alerts/],
    ["/albums", /Albums & Registry/],
    ["/wantlist", /Want-List & Trade-List/],
    ["/tax", /Tax Center/i],
    ["/dealer", /Dealer Desk/i],
    ["/pos", /Point of Sale/i],
  ])("loads %s", async (path, heading) => {
    mount(path);
    await waitFor(() => expect(screen.queryByText(/Unlocking vault/i)).not.toBeInTheDocument());
    expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
  });

  it("lazy-loads password reset and verify-email without a session", async () => {
    apiModule.setAuthToken(null);
    vi.spyOn(apiModule.api, "me").mockRejectedValue(new Error("no session"));
    vi.spyOn(apiModule.api, "resetPassword").mockResolvedValue({ detail: "ok" });
    vi.spyOn(apiModule.api, "verifyEmail").mockResolvedValue({ detail: "ok", email_verified: true });
    mount("/reset-password?token=rst-1");
    expect(await screen.findByText(/Choose a new password/i)).toBeInTheDocument();
    mount("/verify-email?token=verify-1");
    expect(await screen.findByText(/Email verification/i)).toBeInTheDocument();
  });

  it("lazy-loads the container tag redirect route", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockRejectedValue(new Error("offline"));
    mount("/container/tag-1");
    await waitFor(() => expect(screen.queryByText(/Unlocking vault/i)).not.toBeInTheDocument());
    expect(await screen.findByText(/Container tag not found/i)).toBeInTheDocument();
  });
});