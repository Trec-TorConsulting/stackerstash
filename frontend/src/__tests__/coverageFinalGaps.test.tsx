import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { AuthPage } from "../pages/AuthPage";
import { DashboardPage } from "../pages/DashboardPage";
import { ResetPasswordPage } from "../pages/ResetPasswordPage";
import { VerifyEmailPage } from "../pages/VerifyEmailPage";
import { stubContainerTagsIndexedDB } from "./testIdb";

function shell(ui: React.ReactNode, path = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("coverage final gaps", () => {
  beforeEach(() => {
    stubContainerTagsIndexedDB();
  });

  it("AuthPage returns from forgot-password mode to sign in", async () => {
    vi.spyOn(apiModule.api, "forgotPassword").mockResolvedValue({ detail: "sent" });
    shell(
      <Routes>
        <Route path="/" element={<AuthPage onAuth={vi.fn()} />} />
      </Routes>,
    );
    fireEvent.click(screen.getByRole("button", { name: /Forgot password/i }));
    fireEvent.click(screen.getByRole("button", { name: /Back to sign in/i }));
    expect(screen.getByRole("button", { name: /Forgot password/i })).toBeInTheDocument();
  });

  it("ResetPasswordPage blocks submit when the token query param is missing", () => {
    shell(
      <Routes>
        <Route path="/reset-password" element={<ResetPasswordPage />} />
      </Routes>,
      "/reset-password",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/Missing password reset token/i);
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "Password123!" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "Password123!" } });
    const form = screen.getByRole("button", { name: /Update password/i }).closest("form")!;
    fireEvent.submit(form);
    expect(screen.getByRole("alert")).toHaveTextContent(/Missing password reset token/i);
  });

  it("ResetPasswordPage surfaces API errors when reset fails", async () => {
    vi.spyOn(apiModule.api, "resetPassword").mockRejectedValue(new Error("reset failed"));
    shell(
      <Routes>
        <Route path="/reset-password" element={<ResetPasswordPage />} />
      </Routes>,
      "/reset-password?token=abc",
    );
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "Password123!" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "Password123!" } });
    fireEvent.click(screen.getByRole("button", { name: /Update password/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("reset failed");
  });

  it("ResetPasswordPage redirects after a successful update", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(apiModule.api, "resetPassword").mockResolvedValue({ detail: "ok" });
    shell(
      <Routes>
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/login" element={<div>Login reached</div>} />
      </Routes>,
      "/reset-password?token=abc",
    );
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "Password123!" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "Password123!" } });
    fireEvent.click(screen.getByRole("button", { name: /Update password/i }));
    expect(await screen.findByText(/Redirecting to sign in/i)).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(1300);
    expect(await screen.findByText("Login reached")).toBeInTheDocument();
  });

  it("VerifyEmailPage ignores stale responses after unmount", async () => {
    let resolve!: (v: { detail: string }) => void;
    vi.spyOn(apiModule.api, "verifyEmail").mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const { unmount } = shell(
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
      </Routes>,
      "/verify-email?token=slow",
    );
    unmount();
    resolve({ detail: "ok" });
    await new Promise((r) => setTimeout(r, 10));
  });

  it("VerifyEmailPage ignores verify errors after unmount", async () => {
    let reject!: (e: Error) => void;
    vi.spyOn(apiModule.api, "verifyEmail").mockReturnValue(
      new Promise((_, r) => {
        reject = r;
      }),
    );
    const { unmount } = shell(
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
      </Routes>,
      "/verify-email?token=bad",
    );
    unmount();
    reject(new Error("verify failed"));
    await new Promise((r) => setTimeout(r, 10));
  });

  it("DashboardPage opens and closes planner and junk modals", async () => {
    vi.spyOn(apiModule.api, "getSummary").mockResolvedValue({
      total_items: 1,
      unique_entries: 1,
      total_melt_value: "30.00",
      total_market_value: "40.00",
      total_cost_basis: "25.00",
      unrealized_pnl: "15.00",
      roi_pct: 60,
      fine_oz_by_metal: { GOLD: "0", SILVER: "1", PLATINUM: "0", PALLADIUM: "0" },
      metal_breakdown: [],
      category_breakdown: [],
      allocation_by_category: [],
      top_valuable_items: [],
      spot_prices: { GOLD: "2000", SILVER: "30", PLATINUM: "900", PALLADIUM: "1000", COPPER: "4" },
      recent_valuations: [],
    } as never);
    vi.spyOn(apiModule.api, "getAllocationPlan").mockResolvedValue({
      total_value: "10000.00",
      has_targets: true,
      buckets: ["GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER", "NUMISMATIC"],
      targets: { GOLD: "50.00", SILVER: "40.00", PLATINUM: "0", PALLADIUM: "0", COPPER: "0", NUMISMATIC: "10.00" },
      rows: [
        {
          bucket: "GOLD",
          current_value: "2500.00",
          current_pct: "25.00",
          current_fine_troy_oz: null,
          target_pct: "50.00",
          target_value: "5000.00",
          drift_pct: "-25.00",
          drift_value: "-2500.00",
          drift_fine_troy_oz: null,
          action: "ADD",
        },
        {
          bucket: "SILVER",
          current_value: "6000.00",
          current_pct: "60.00",
          current_fine_troy_oz: null,
          target_pct: "40.00",
          target_value: "4000.00",
          drift_pct: "20.00",
          drift_value: "2000.00",
          drift_fine_troy_oz: null,
          action: "REDUCE",
        },
      ],
    } as never);
    shell(
      <DashboardPage
        activeWorkspace={{
          id: "ws-1",
          name: "Main",
          slug: "main",
          default_currency: "USD",
          role: "OWNER",
        }}
      />,
    );
    fireEvent.click(await screen.findByRole("button", { name: /Rebalance/i }));
    fireEvent.click(await screen.findByRole("button", { name: "Close allocation planner" }));
    fireEvent.click(screen.getByRole("button", { name: /Junk Silver/i }));
    fireEvent.click(await screen.findByRole("button", { name: "Close junk silver calculator" }));
  });
});