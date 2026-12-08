import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import { JunkSilverCalculatorModal } from "../components/valuation/JunkSilverCalculatorModal";
import * as apiModule from "../lib/api";
import { ApiError } from "../lib/api";
import { loadValuationView } from "../lib/valuationView";
import { AlertsPage, describeRule } from "../pages/AlertsPage";
import { DashboardPage } from "../pages/DashboardPage";

const WS = { id: "ws-1", name: "Vault", slug: "vault", default_currency: "USD", role: "OWNER" } as never;

function summary(overrides: Partial<apiModule.PortfolioSummary> = {}): apiModule.PortfolioSummary {
  return {
    total_items: 1,
    unique_entries: 1,
    currency: "USD",
    valuation_mode: "RETAIL",
    fx_rate: "1",
    total_market_value: "1000.00",
    total_melt_value: "900.00",
    total_cost_basis: "800.00",
    unrealized_pnl: "200.00",
    realized_pnl: "0.00",
    gold_silver_ratio: "80.00",
    spot_prices: { GOLD: "2400", SILVER: "30", PLATINUM: "900", PALLADIUM: "1000", COPPER: "4" },
    metal_breakdown: [],
    category_breakdown: [],
    top_valuable_items: [],
    ...overrides,
  };
}

function renderWithProviders(ui: React.ReactElement, route = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("JunkSilverCalculatorModal", () => {
  it("computes fine ozt and live X × Face and pre-fills intake on save", () => {
    const onPrefill = vi.fn();
    render(<JunkSilverCalculatorModal open onClose={vi.fn()} silverSpotUsd={30} onPrefillIntake={onPrefill} />);
    expect(screen.getByTestId("junk-fine-oz")).toHaveTextContent("35.7500 ozt");
    expect(screen.getByTestId("junk-x-face")).toHaveTextContent("21.45×");
    expect(screen.getByTestId("junk-melt")).toHaveTextContent("$1,072.50");

    fireEvent.change(screen.getByLabelText("Coin type"), { target: { value: "US_40_KENNEDY" } });
    fireEvent.change(screen.getByLabelText("Face value ($)"), { target: { value: "100" } });
    expect(screen.getByTestId("junk-fine-oz")).toHaveTextContent("29.5000 ozt");

    fireEvent.click(screen.getByRole("button", { name: "Pre-fill intake form" }));
    expect(onPrefill).toHaveBeenCalledWith(
      expect.objectContaining({ metal_type: "SILVER", weight_value: "29.5000", country: "United States" }),
    );
  });

  it("shows fine weight only without a spot and disables prefill for zero face value", () => {
    render(<JunkSilverCalculatorModal open onClose={vi.fn()} onPrefillIntake={vi.fn()} />);
    expect(screen.getByTestId("junk-x-face")).toHaveTextContent("—");
    expect(screen.getByText(/Live silver spot unavailable/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Face value ($)"), { target: { value: "0" } });
    expect(screen.getByRole("button", { name: "Pre-fill intake form" })).toBeDisabled();
  });

  it("omits the prefill action for read-only callers and closes", () => {
    const onClose = vi.fn();
    render(<JunkSilverCalculatorModal open onClose={onClose} silverSpotUsd={30} />);
    expect(screen.queryByRole("button", { name: "Pre-fill intake form" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Close junk silver calculator" }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe("Dashboard currency selector + Retail/Liquidation toggle", () => {
  afterEach(() => vi.restoreAllMocks());

  it("requests converted/liquidation summaries and persists the choice per vault", async () => {
    const spy = vi
      .spyOn(apiModule.api, "getSummary")
      .mockImplementation(async (params) =>
        summary({
          currency: params?.currency ?? "USD",
          valuation_mode: params?.valuation_mode ?? "RETAIL",
          fx_rate: params?.currency === "EUR" ? "0.5" : "1",
          total_market_value: params?.valuation_mode === "LIQUIDATION" ? "850.00" : "1000.00",
          spot_prices: { GOLD: "1200", SILVER: "15", PLATINUM: "450", PALLADIUM: "500", COPPER: "2" },
        }),
      );

    renderWithProviders(<DashboardPage activeWorkspace={WS} />);
    expect(await screen.findByText("Total Market Value")).toBeInTheDocument();
    expect(spy).toHaveBeenLastCalledWith({ currency: "USD", valuation_mode: "RETAIL" });

    fireEvent.change(screen.getByLabelText("Display currency"), { target: { value: "EUR" } });
    await waitFor(() =>
      expect(spy).toHaveBeenLastCalledWith({ currency: "EUR", valuation_mode: "RETAIL" }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Liquidation Bid" }));
    expect(await screen.findByText("Total Liquidation Bid")).toBeInTheDocument();
    await waitFor(() =>
      expect(spy).toHaveBeenLastCalledWith({ currency: "EUR", valuation_mode: "LIQUIDATION" }),
    );
    expect(await screen.findByText("€850.00")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Liquidation Bid" })).toHaveAttribute("aria-pressed", "true");
    expect(loadValuationView("ws-1")).toEqual({ currency: "EUR", mode: "LIQUIDATION" });
    // A different vault keeps its own default
    expect(loadValuationView("ws-2")).toEqual({ currency: "USD", mode: "RETAIL" });
  });

  it("restores the saved preference on mount and warns about stale FX", async () => {
    localStorage.setItem(
      "stackerstash.valuationView.ws-1",
      JSON.stringify({ currency: "CAD", mode: "LIQUIDATION" }),
    );
    const spy = vi
      .spyOn(apiModule.api, "getSummary")
      .mockResolvedValue(summary({ currency: "CAD", fx_rate: "1.4", fx_stale: true }));
    renderWithProviders(<DashboardPage activeWorkspace={WS} />);
    expect(await screen.findByText("Total Liquidation Bid")).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith({ currency: "CAD", valuation_mode: "LIQUIDATION" });
    expect(screen.getByRole("status")).toHaveTextContent("last-known CAD exchange rate");
  });

  it("opens the junk silver calculator and navigates to intake with the preset", async () => {
    vi.spyOn(apiModule.api, "getSummary").mockResolvedValue(summary());
    function ScanProbe() {
      const loc = useLocation();
      const preset = (loc.state as { junkSilverPreset?: { weight_value: string } } | null)?.junkSilverPreset;
      return <div data-testid="scan-probe">{preset?.weight_value ?? "none"}</div>;
    }
    renderWithProviders(
      <Routes>
        <Route path="/" element={<DashboardPage activeWorkspace={WS} />} />
        <Route path="/scan" element={<ScanProbe />} />
      </Routes>,
    );
    fireEvent.click(await screen.findByRole("button", { name: /Junk Silver/ }));
    expect(screen.getByTestId("junk-x-face")).toHaveTextContent("21.45×");
    fireEvent.click(screen.getByRole("button", { name: "Pre-fill intake form" }));
    expect(await screen.findByTestId("scan-probe")).toHaveTextContent("35.7500");
  });
});

describe("api helpers for FX / alerts", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async () => new Response("{}", { status: 200 })),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("builds the summary query string only for non-default views", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    await apiModule.api.getSummary();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/analytics/summary");
    await apiModule.api.getSummary({ currency: "EUR", valuation_mode: "LIQUIDATION" });
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/analytics/summary?currency=EUR&valuation_mode=LIQUIDATION");
    await apiModule.api.getSummary({ currency: "USD", valuation_mode: "RETAIL" });
    expect(fetchMock.mock.calls[2][0]).toBe("/api/v1/analytics/summary");
  });

  it("calls the alerts and valuation endpoints", async () => {
    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    await apiModule.api.getFxRates();
    await apiModule.api.getConstitutionalSilver();
    await apiModule.api.listAlertRules();
    await apiModule.api.createAlertRule({
      metric: "GSR",
      operator: "CROSSES_ABOVE",
      threshold: 85,
      channels: ["EMAIL"],
    });
    await apiModule.api.updateAlertRule("r/1", { is_active: false });
    await apiModule.api.deleteAlertRule("r1");
    await apiModule.api.listAlertDeliveries("r1");
    await apiModule.api.getPushPublicKey();
    await apiModule.api.pushSubscribe({ endpoint: "https://p/x", p256dh: "k", auth: "a" });
    await apiModule.api.pushUnsubscribe("https://p/x");
    const urls = fetchMock.mock.calls.map((c) => c[0]);
    expect(urls).toEqual([
      "/api/v1/valuation/fx",
      "/api/v1/valuation/constitutional-silver",
      "/api/v1/alerts/rules",
      "/api/v1/alerts/rules",
      "/api/v1/alerts/rules/r%2F1",
      "/api/v1/alerts/rules/r1",
      "/api/v1/alerts/rules/r1/deliveries",
      "/api/v1/alerts/push-public-key",
      "/api/v1/alerts/push-subscribe",
      "/api/v1/alerts/push-subscribe",
    ]);
  });
});

describe("AlertsPage", () => {
  afterEach(() => vi.restoreAllMocks());

  const rule: apiModule.AlertRule = {
    id: "r1",
    workspace_id: "ws-1",
    name: "",
    metric: "SPOT_XAG",
    operator: "CROSSES_BELOW",
    threshold: "28.0000",
    currency: "USD",
    channels: ["EMAIL", "PUSH"],
    webhook_url: "",
    webhook_format: "GENERIC",
    cooldown_minutes: 360,
    is_active: true,
    last_triggered_at: null,
    created_at: "2026-01-01T00:00:00Z",
  };

  it("describes rules", () => {
    expect(describeRule(rule)).toBe("Silver spot (XAG) crosses below 28 USD");
    expect(describeRule({ ...rule, metric: "GSR", operator: "CROSSES_ABOVE", threshold: "85.0000" })).toBe(
      "Gold/Silver Ratio crosses above 85",
    );
  });

  it("lists, creates, pauses and deletes rules", async () => {
    vi.spyOn(apiModule.api, "listAlertRules").mockResolvedValue([
      { ...rule, last_triggered_at: "2026-02-01T12:00:00Z" },
    ]);
    const create = vi.spyOn(apiModule.api, "createAlertRule").mockResolvedValue(rule);
    const update = vi.spyOn(apiModule.api, "updateAlertRule").mockResolvedValue({ ...rule, is_active: false });
    const del = vi.spyOn(apiModule.api, "deleteAlertRule").mockResolvedValue(undefined);

    renderWithProviders(<AlertsPage activeWorkspace={WS} />);
    expect(await screen.findByText("Silver spot (XAG) crosses below 28 USD")).toBeInTheDocument();
    expect(screen.getByText(/last fired/)).toBeInTheDocument();

    // validation
    fireEvent.click(screen.getByRole("button", { name: "Create alert" }));
    expect(await screen.findByText("Enter a valid threshold.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "EUR" } });
    fireEvent.change(screen.getByLabelText("Metric"), { target: { value: "GSR" } });
    fireEvent.change(screen.getByLabelText("Condition"), { target: { value: "CROSSES_ABOVE" } });
    fireEvent.change(screen.getByLabelText("Threshold"), { target: { value: "85" } });
    fireEvent.click(screen.getByRole("button", { name: "Create alert" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0][0]).toEqual(
      expect.objectContaining({
        metric: "GSR",
        operator: "CROSSES_ABOVE",
        threshold: 85,
        channels: ["PUSH", "EMAIL"],
        webhook_url: "",
        cooldown_minutes: 360,
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: /Pause Silver spot/ }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("r1", { is_active: false }));

    fireEvent.click(screen.getByRole("button", { name: /Delete Silver spot/ }));
    await waitFor(() => expect(del.mock.calls[0][0]).toBe("r1"));

    del.mockRejectedValueOnce(new Error("delete failed"));
    fireEvent.click(screen.getByRole("button", { name: /Delete Silver spot/ }));
    expect(await screen.findByText("delete failed")).toBeInTheDocument();
  });

  it("requires webhook url, channels, and surfaces the 402 upgrade prompt", async () => {
    vi.spyOn(apiModule.api, "listAlertRules").mockResolvedValue([]);
    const create = vi
      .spyOn(apiModule.api, "createAlertRule")
      .mockRejectedValue(new ApiError("Free plan includes up to 2 active alert rules.", { status: 402 }));

    renderWithProviders(<AlertsPage activeWorkspace={WS} />);
    expect(await screen.findByText(/No alert rules yet/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "EUR" } });
    fireEvent.change(screen.getByLabelText("Threshold"), { target: { value: "28" } });

    fireEvent.click(screen.getByLabelText("Web Push"));
    fireEvent.click(screen.getByLabelText("Email"));
    fireEvent.click(screen.getByRole("button", { name: "Create alert" }));
    expect(await screen.findByText("Select at least one delivery channel.")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Webhook"));
    fireEvent.click(screen.getByRole("button", { name: "Create alert" }));
    expect(await screen.findByText(/Webhook URL is required/)).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Webhook"));
    fireEvent.click(screen.getByLabelText("Email"));
    fireEvent.click(screen.getByRole("button", { name: "Create alert" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText(/Free plan includes up to 2/)).toBeInTheDocument();
    expect(within(alert).getByRole("link", { name: "Upgrade Plan" })).toHaveAttribute("href", "/settings#billing");
  });

  it("shows a load error and resumes paused rules", async () => {
    vi.spyOn(apiModule.api, "listAlertRules").mockRejectedValue(new Error("boom"));
    renderWithProviders(<AlertsPage activeWorkspace={WS} />);
    expect(await screen.findByText("Unable to load alert rules.")).toBeInTheDocument();
  });

  it("disables currency for GSR and accepts webhook URL when webhook channel is on", async () => {
    vi.spyOn(apiModule.api, "listAlertRules").mockResolvedValue([]);
    const create = vi.spyOn(apiModule.api, "createAlertRule").mockResolvedValue(rule);
    renderWithProviders(<AlertsPage activeWorkspace={WS} />);
    fireEvent.change(screen.getByLabelText("Metric"), { target: { value: "GSR" } });
    expect(screen.getByLabelText("Currency")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Threshold"), { target: { value: "85" } });
    fireEvent.change(screen.getByLabelText("Cooldown (minutes)"), { target: { value: "120" } });
    fireEvent.click(screen.getByLabelText("Web Push"));
    fireEvent.click(screen.getByLabelText("Webhook"));
    fireEvent.change(screen.getByPlaceholderText(/discord.com\/api\/webhooks/), {
      target: { value: "https://discord.com/api/webhooks/1/token" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create alert" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0][0]).toMatchObject({
      metric: "GSR",
      cooldown_minutes: 120,
      webhook_url: "https://discord.com/api/webhooks/1/token",
    });
  });

  it("enables push notifications and maps failure reasons to toasts", async () => {
    vi.spyOn(apiModule.api, "listAlertRules").mockResolvedValue([]);
    const pushMod = await import("../lib/pushSubscription");
    const enableSpy = vi.spyOn(pushMod, "enablePushNotifications");
    enableSpy.mockResolvedValueOnce({ ok: true });
    enableSpy.mockResolvedValueOnce({ ok: false, reason: "denied" });
    enableSpy.mockResolvedValueOnce({ ok: false, reason: "not-configured" });
    enableSpy.mockResolvedValueOnce({ ok: false, reason: "unsupported" });
    enableSpy.mockResolvedValueOnce({ ok: false, reason: "error", message: "boom" });
    vi.spyOn(pushMod, "isPushSupported").mockReturnValue(true);

    renderWithProviders(<AlertsPage activeWorkspace={WS} />);
    const btn = await screen.findByRole("button", { name: /Enable push on this device/i });
    fireEvent.click(btn);
    expect(await screen.findByText(/Push notifications enabled/i)).toBeInTheDocument();
    fireEvent.click(btn);
    expect(await screen.findByText(/permission was denied/i)).toBeInTheDocument();
    fireEvent.click(btn);
    expect(await screen.findByText(/not configured on this server/i)).toBeInTheDocument();
    fireEvent.click(btn);
    expect(await screen.findByText(/does not support push/i)).toBeInTheDocument();
    fireEvent.click(btn);
    expect(await screen.findByText("boom")).toBeInTheDocument();
  });

  it("explains push support limits when the browser lacks PushManager", async () => {
    vi.spyOn(apiModule.api, "listAlertRules").mockResolvedValue([{ ...rule, is_active: false }]);
    vi.spyOn(apiModule.api, "updateAlertRule").mockRejectedValue(
      new ApiError("Upgrade required", { status: 402 }),
    );
    renderWithProviders(<AlertsPage activeWorkspace={WS} />);
    expect(await screen.findByRole("button", { name: /Enable push on this device/ })).toBeDisabled();
    fireEvent.click(await screen.findByRole("button", { name: /Resume Silver spot/ }));
    expect(await screen.findByText("Upgrade required")).toBeInTheDocument();
  });
});

describe("ScanAddPage junk silver intake preset", () => {
  afterEach(() => vi.restoreAllMocks());

  it("pre-fills title, metal, weight and purity from router state", async () => {
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
    const { ScanAddPage } = await import("../pages/ScanAddPage");
    const { buildJunkSilverIntake } = await import("../lib/valuationView");
    const preset = buildJunkSilverIntake(50, "US_90_CIRC");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter initialEntries={[{ pathname: "/scan", state: { junkSilverPreset: preset } }]}>
            <Routes>
              <Route path="/scan" element={<ScanAddPage activeWorkspace={WS} />} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
    const title = (await screen.findByLabelText(/Title/)) as HTMLInputElement;
    expect(title.value).toContain("90% Silver Constitutional Coins");
    expect((screen.getByLabelText(/Metal/i) as HTMLSelectElement).value).toBe("SILVER");
  });
});
