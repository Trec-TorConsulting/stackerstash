import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AllocationPlannerDrawer } from "../components/valuation/AllocationPlannerDrawer";
import { PortfolioHistoryChart } from "../components/valuation/PortfolioHistoryChart";
import { WeightedAvgCostCard } from "../components/valuation/WeightedAvgCostCard";
import * as apiModule from "../lib/api";
import { ApiError, type AllocationPlan, type PortfolioHistory } from "../lib/api";
import {
  areaPath,
  buildSeries,
  computeGeometry,
  isHistoryRangeLocked,
  isPlannerLocked,
  linePath,
  nearestIndex,
  pctDiff,
  formatChartDate,
  formatCompactMoney,
  sumTargets,
  targetsAreValid,
} from "../lib/portfolioChart";

function renderWith(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

function point(date: string, market: string | null, melt: string | null, cost: string, premium: string | null, baseline = false) {
  return {
    date,
    total_market_value: market,
    total_melt_value: melt,
    total_cost_basis: cost,
    numismatic_premium_value: premium,
    gsr: null,
    is_baseline: baseline,
  };
}

function history(overrides: Partial<PortfolioHistory> = {}): PortfolioHistory {
  return {
    range: "1M",
    points: [
      point("2026-11-01", "1000.00", "900.00", "800.00", "100.00"),
      point("2026-11-15", "1200.00", "950.00", "850.00", "250.00"),
      point("2026-12-01", "1100.00", "1000.00", "900.00", "100.00"),
    ],
    point_count: 3,
    raw_point_count: 3,
    tracking_started: "2026-11-01",
    has_baseline: false,
    weighted_avg_cost: [
      {
        metal_type: "SILVER",
        fine_troy_oz: "30.0000",
        costed_fine_troy_oz: "20.0000",
        cost_basis: "400.00",
        avg_cost_per_troy_oz: "20.00",
        coverage_pct: "66.67",
        partial_coverage: true,
        uncosted_items: 1,
      },
      {
        metal_type: "GOLD",
        fine_troy_oz: "1.0000",
        costed_fine_troy_oz: "1.0000",
        cost_basis: "2000.00",
        avg_cost_per_troy_oz: "2000.00",
        coverage_pct: "100.00",
        partial_coverage: false,
        uncosted_items: 0,
      },
    ],
    ...overrides,
  };
}

afterEach(() => vi.restoreAllMocks());

describe("portfolioChart helpers", () => {
  it("locks 1Y/ALL only for enforced FREE tier", () => {
    expect(isHistoryRangeLocked("1M", { tier: "FREE", enforce_tiers: true })).toBe(false);
    expect(isHistoryRangeLocked("1Y", { tier: "FREE", enforce_tiers: true })).toBe(true);
    expect(isHistoryRangeLocked("ALL", { tier: "PLUS", enforce_tiers: true })).toBe(false);
    expect(isHistoryRangeLocked("ALL", { tier: "FREE", enforce_tiers: false })).toBe(false);
    expect(isHistoryRangeLocked("1Y", null)).toBe(false);
    expect(isPlannerLocked({ tier: "FREE", enforce_tiers: true })).toBe(true);
    expect(isPlannerLocked({ tier: "UNLIMITED", enforce_tiers: true })).toBe(false);
  });

  it("builds value-vs-cost and stacked melt-vs-premium series with fx conversion", () => {
    const pts = history().points;
    const vc = buildSeries(pts, "VALUE_VS_COST", 2);
    expect(vc.map((s) => s.key)).toEqual(["market", "cost", "melt"]);
    expect(vc[0].values).toEqual([2000, 2400, 2200]);
    const mp = buildSeries(pts, "MELT_VS_PREMIUM", 1);
    expect(mp[0].values).toEqual([1000, 1200, 1100]); // melt + premium
    expect(mp[1].values).toEqual([900, 950, 1000]);
  });

  it("breaks line paths on null gaps and maps hover to the nearest point", () => {
    const xs = [10, 20, 30, 40];
    expect(linePath(xs, [1, null, 3, 4], (v) => v)).toBe("M10.0 1.0 M30.0 3.0 L40.0 4.0");
    expect(areaPath(xs, [null, null, null, null], null, (v) => v, 0)).toBe("");
    expect(nearestIndex(xs, 26)).toBe(2);
    expect(nearestIndex([], 5)).toBe(-1);
  });

  it("computes monotonic geometry and validates allocation targets", () => {
    const pts = history().points;
    const geo = computeGeometry(pts, buildSeries(pts, "VALUE_VS_COST"), {
      width: 100, height: 100, padLeft: 0, padRight: 0, padTop: 0, padBottom: 0,
    });
    expect(geo.xs[0]).toBe(0);
    expect(geo.xs[2]).toBe(100);
    expect(geo.yFor(geo.max)).toBeLessThan(geo.yFor(geo.min));
    expect(sumTargets({ GOLD: "60", SILVER: "40", PLATINUM: "" })).toBe(100);
    expect(targetsAreValid({ GOLD: "60", SILVER: "40" })).toBe(true);
    expect(targetsAreValid({ GOLD: "60", SILVER: "30" })).toBe(false);
    expect(targetsAreValid({ GOLD: "150", SILVER: "-50" })).toBe(false);
    expect(pctDiff(22, 20)).toBeCloseTo(10);
    expect(pctDiff(1, 0)).toBeNull();
    expect(formatChartDate("not-a-date")).toBe("not-a-date");
    expect(formatCompactMoney(1200, "INVALID_CURRENCY_XYZ")).toMatch(/1200/);
  });
});

describe("PortfolioHistoryChart", () => {
  it("renders the equity curve, legend, tooltip on hover, and toggles Melt vs. Premium", async () => {
    const spy = vi.spyOn(apiModule.api, "getValuationHistory").mockResolvedValue(history());
    renderWith(<PortfolioHistoryChart workspaceId="w1" currency="USD" fxRate={1} billing={{ tier: "PLUS", enforce_tiers: true }} />);

    const chart = await screen.findByRole("img", { name: /Value vs. DCA Cost chart for 1M/ });
    expect(spy).toHaveBeenCalledWith("1M");
    const legend = screen.getByRole("list", { name: "Chart legend" });
    expect(within(legend).getByText("Total Value")).toBeInTheDocument();
    expect(within(legend).getByText("DCA Cost Basis")).toBeInTheDocument();
    expect(within(legend).getByText("Melt Value")).toBeInTheDocument();

    fireEvent.mouseMove(chart, { clientX: 640 });
    expect(await screen.findByTestId("history-tooltip")).toHaveTextContent("Dec 1, 2026");
    fireEvent.mouseLeave(chart);
    fireEvent.touchMove(chart, { touches: [{ clientX: 320 }] });
    fireEvent.touchMove(chart, { touches: [] });
    fireEvent.touchStart(chart, { touches: [] });
    const tip = screen.getByTestId("history-tooltip");
    expect(tip).toHaveTextContent("Nov 15, 2026");
    expect(tip).toHaveTextContent("$1,200.00");
    expect(tip).toHaveTextContent("$950.00");

    fireEvent.click(screen.getByRole("button", { name: "Melt vs. Premium" }));
    expect(await screen.findByRole("img", { name: /Melt vs. Premium chart/ })).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Chart legend" })).getByText("Collector Premium")).toBeInTheDocument();
  });

  it("requests a new range when a pill is selected and converts to display currency", async () => {
    const spy = vi.spyOn(apiModule.api, "getValuationHistory").mockResolvedValue(history());
    renderWith(<PortfolioHistoryChart workspaceId="w1" currency="EUR" fxRate={0.5} billing={{ tier: "PLUS", enforce_tiers: true }} />);
    const chart = await screen.findByRole("img", { name: /chart for 1M/ });
    fireEvent.click(screen.getByRole("button", { name: "1Y" }));
    await waitFor(() => expect(spy).toHaveBeenCalledWith("1Y"));
    fireEvent.mouseMove(await screen.findByRole("img", { name: /chart for 1Y/ }), { clientX: 640 });
    expect(await screen.findByTestId("history-tooltip")).toHaveTextContent("€550.00");
    expect(chart).toBeDefined();
  });

  it("shows a lock + upsell for Free users on 1Y/ALL without calling the API", async () => {
    const spy = vi.spyOn(apiModule.api, "getValuationHistory").mockResolvedValue(history());
    renderWith(<PortfolioHistoryChart workspaceId="w1" currency="USD" fxRate={1} billing={{ tier: "FREE", enforce_tiers: true }} />);
    await screen.findByRole("img", { name: /chart for 1M/ });
    fireEvent.click(screen.getByRole("button", { name: "1Y (Plus required)" }));
    expect(await screen.findByTestId("history-paywall")).toHaveTextContent("Plus plan");
    expect(spy).not.toHaveBeenCalledWith("1Y");
    expect(screen.getByRole("link", { name: /Upgrade/ })).toHaveAttribute("href", "/settings?tab=billing");
  });

  it("falls back to the paywall when the API answers 402 for an unknown tier", async () => {
    vi.spyOn(apiModule.api, "getValuationHistory").mockImplementation(async (range) => {
      if (range === "ALL") throw new ApiError("Upgrade", { status: 402, code: "PLAN_LIMIT_REACHED" });
      return history();
    });
    renderWith(<PortfolioHistoryChart workspaceId="w1" currency="USD" fxRate={1} billing={null} />);
    await screen.findByRole("img", { name: /chart for 1M/ });
    fireEvent.click(screen.getByRole("button", { name: "ALL" }));
    expect(await screen.findByTestId("history-paywall")).toBeInTheDocument();
  });

  it("shows an empty state, baseline note, and error state", async () => {
    const spy = vi.spyOn(apiModule.api, "getValuationHistory");
    spy.mockResolvedValueOnce(history({ points: [point("2026-12-01", null, null, "100.00", null, true)], has_baseline: true }));
    const { unmount } = renderWith(<PortfolioHistoryChart workspaceId="w1" currency="USD" fxRate={1} />);
    expect(await screen.findByTestId("history-empty")).toBeInTheDocument();
    unmount();

    spy.mockResolvedValueOnce(
      history({
        has_baseline: true,
        points: [
          point("2026-10-01", null, null, "500.00", null, true),
          point("2026-11-01", "1000.00", "900.00", "800.00", "100.00"),
        ],
      }),
    );
    const second = renderWith(<PortfolioHistoryChart workspaceId="w2" currency="USD" fxRate={1} />);
    expect(await screen.findByTestId("baseline-note")).toHaveTextContent("before vault tracking began");
    second.unmount();

    spy.mockRejectedValueOnce(new Error("boom"));
    renderWith(<PortfolioHistoryChart workspaceId="w3" currency="USD" fxRate={1} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Unable to load portfolio history");
  });
});

describe("WeightedAvgCostCard", () => {
  it("shows avg cost per ozt vs spot and flags partial coverage", async () => {
    vi.spyOn(apiModule.api, "getValuationHistory").mockResolvedValue(history());
    renderWith(
      <WeightedAvgCostCard workspaceId="w1" currency="USD" fxRate={1} spotPrices={{ SILVER: "25", GOLD: "2500" }} />,
    );
    const silver = await screen.findByTestId("avg-cost-SILVER");
    expect(silver).toHaveTextContent("$20.00/ozt");
    expect(silver).toHaveTextContent("Spot $25.00");
    expect(silver).toHaveTextContent("-20.0% vs spot");
    expect(silver).toHaveTextContent("Based on 67% of ounces (1 item without cost)");
    const gold = screen.getByTestId("avg-cost-GOLD");
    expect(gold).toHaveTextContent("$2,000.00/ozt");
    expect(gold).not.toHaveTextContent("Based on");
  });

  it("handles empty and failed loads", async () => {
    const spy = vi.spyOn(apiModule.api, "getValuationHistory");
    spy.mockResolvedValueOnce(history({ weighted_avg_cost: [] }));
    const { unmount } = renderWith(<WeightedAvgCostCard workspaceId="a" currency="USD" fxRate={1} spotPrices={{}} />);
    expect(await screen.findByText("No bullion items cataloged yet.")).toBeInTheDocument();
    unmount();
    spy.mockRejectedValueOnce(new Error("x"));
    renderWith(<WeightedAvgCostCard workspaceId="b" currency="USD" fxRate={1} spotPrices={{}} />);
    expect(await screen.findByText(/unavailable/)).toBeInTheDocument();
  });
});

function plan(overrides: Partial<AllocationPlan> = {}): AllocationPlan {
  const row = (bucket: AllocationPlan["rows"][number]["bucket"], over: Partial<AllocationPlan["rows"][number]>) => ({
    bucket,
    current_value: "0.00",
    current_pct: "0.00",
    current_fine_troy_oz: null,
    target_pct: "0.00",
    target_value: "0.00",
    drift_pct: "0.00",
    drift_value: "0.00",
    drift_fine_troy_oz: null,
    action: "HOLD" as const,
    ...over,
  });
  return {
    total_value: "10000.00",
    has_targets: true,
    buckets: ["GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER", "NUMISMATIC"],
    targets: { GOLD: "50.00", SILVER: "40.00", PLATINUM: "0", PALLADIUM: "0", COPPER: "0", NUMISMATIC: "10.00" },
    rows: [
      row("GOLD", { current_value: "2500.00", current_pct: "25.00", target_pct: "50.00", drift_pct: "-25.00", drift_value: "-2500.00", drift_fine_troy_oz: "-1.0417", action: "ADD" }),
      row("SILVER", { current_value: "6000.00", current_pct: "60.00", target_pct: "40.00", drift_pct: "20.00", drift_value: "2000.00", drift_fine_troy_oz: "66.6667", action: "REDUCE" }),
      row("PLATINUM", {}),
      row("PALLADIUM", {}),
      row("COPPER", {}),
      row("NUMISMATIC", { current_value: "1500.00", current_pct: "15.00", target_pct: "10.00", drift_pct: "5.00", drift_value: "500.00", action: "REDUCE" }),
    ],
    ...overrides,
  };
}

describe("AllocationPlannerDrawer", () => {
  const baseProps = {
    open: true,
    onClose: vi.fn(),
    workspaceId: "w1",
    currency: "USD",
    fxRate: 1,
    canEdit: true,
    billing: { tier: "PLUS", enforce_tiers: true },
  };

  it("renders drift in dollars and ounces and validates the 100% total before saving", async () => {
    vi.spyOn(apiModule.api, "getAllocationPlan").mockResolvedValue(plan());
    const saveSpy = vi.spyOn(apiModule.api, "saveAllocationTargets").mockResolvedValue(plan());
    renderWith(<AllocationPlannerDrawer {...baseProps} />);

    const silver = await screen.findByTestId("drift-SILVER");
    expect(silver).toHaveTextContent("REDUCE");
    expect(silver).toHaveTextContent("Over by $2,000.00 (66.6667 ozt)");
    expect(screen.getByTestId("drift-GOLD")).toHaveTextContent("Under by $2,500.00 (1.0417 ozt)");
    expect(screen.getByTestId("drift-PLATINUM")).toHaveTextContent("HOLD");
    expect(screen.getByTestId("target-total")).toHaveTextContent("Total 100.00%");

    const save = screen.getByRole("button", { name: "Save targets" });
    expect(save).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Gold %"), { target: { value: "45" } });
    expect(screen.getByTestId("target-total")).toHaveTextContent("must equal 100%");
    expect(save).toBeDisabled();

    fireEvent.change(screen.getByLabelText("Platinum %"), { target: { value: "5" } });
    expect(save).toBeEnabled();
    fireEvent.click(save);
    await waitFor(() =>
      expect(saveSpy).toHaveBeenCalledWith({ GOLD: "45", SILVER: "40", PLATINUM: "5", NUMISMATIC: "10" }),
    );
  });

  it("simulates a silver-to-gold swap and shows net ounces and breakeven GSR", async () => {
    vi.spyOn(apiModule.api, "getAllocationPlan").mockResolvedValue(plan());
    const sim = vi.spyOn(apiModule.api, "simulateGsrSwap").mockResolvedValue({
      from_metal: "SILVER",
      to_metal: "GOLD",
      oz_to_swap: "500.0000",
      from_spot: "30",
      to_spot: "2400",
      current_gsr: "80.00",
      proceeds_usd: "14550.00",
      ideal_to_oz: "6.2500",
      net_to_oz: "5.8859",
      spread_loss_to_oz: "0.3641",
      spread_loss_usd: "873.84",
      breakeven_price_ratio: "90.20",
      breakeven_gsr: "90.20",
      breakeven_gsr_direction: "AT_OR_ABOVE",
      held_fine_troy_oz: "100.0000",
      exceeds_holdings: true,
    });
    renderWith(<AllocationPlannerDrawer {...baseProps} />);
    await screen.findByTestId("drift-GOLD");

    fireEvent.change(screen.getByLabelText("Dealer buy spread %"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Dealer sell spread %"), { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText("Swap from"), { target: { value: "GOLD" } });
    fireEvent.change(screen.getByLabelText("Swap from"), { target: { value: "SILVER" } });
    fireEvent.change(screen.getByLabelText("Ounces to swap (ozt)"), { target: { value: "500" } });
    fireEvent.click(screen.getByRole("button", { name: "Simulate swap" }));
    await waitFor(() =>
      expect(sim).toHaveBeenCalledWith({
        from_metal: "SILVER",
        to_metal: "GOLD",
        oz_to_swap: "500",
        dealer_buy_spread_pct: "4",
        dealer_sell_spread_pct: "5",
      }),
    );
    expect(await screen.findByTestId("swap-net-oz")).toHaveTextContent("5.8859 ozt");
    expect(screen.getByTestId("swap-breakeven")).toHaveTextContent("≥ 90.20:1");
    expect(screen.getByTestId("swap-result")).toHaveTextContent("You hold only 100 ozt of SILVER");

    fireEvent.change(screen.getByLabelText("Swap to"), { target: { value: "SILVER" } });
    expect(screen.getByRole("button", { name: "Simulate swap" })).toBeDisabled();
  });

  it("is read-only for viewers and paywalled for Free users", async () => {
    vi.spyOn(apiModule.api, "getAllocationPlan").mockResolvedValue(plan());
    const { unmount } = renderWith(<AllocationPlannerDrawer {...baseProps} canEdit={false} />);
    await screen.findByTestId("drift-GOLD");
    expect(screen.queryByRole("button", { name: "Save targets" })).toBeNull();
    expect(screen.getByLabelText("Gold %")).toBeDisabled();
    unmount();

    const planSpy = vi.spyOn(apiModule.api, "getAllocationPlan").mockClear();
    renderWith(<AllocationPlannerDrawer {...baseProps} billing={{ tier: "FREE", enforce_tiers: true }} />);
    expect(await screen.findByTestId("planner-paywall")).toBeInTheDocument();
    expect(planSpy).not.toHaveBeenCalled();
  });

  it("falls back to the paywall on a 402 response and closes via the close button", async () => {
    vi.spyOn(apiModule.api, "getAllocationPlan").mockRejectedValue(
      new ApiError("Upgrade", { status: 402, code: "PLAN_LIMIT_REACHED" }),
    );
    const onClose = vi.fn();
    renderWith(<AllocationPlannerDrawer {...baseProps} billing={null} onClose={onClose} />);
    expect(await screen.findByTestId("planner-paywall")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close allocation planner" }));
    expect(onClose).toHaveBeenCalled();
  });
});
