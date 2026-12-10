import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProfileSecuritySection } from "../components/settings/ProfileSecuritySection";
import { ToastProvider } from "../components/ToastProvider";
import {
  api,
  apiFetch,
  authEvents,
  getAuthToken,
  refreshAccessToken,
  setAuthToken,
  TOKEN_KEY,
  type AuthUser,
} from "../lib/api";

const DEMO_USER: AuthUser = {
  id: "u1",
  email: "collector@example.com",
  display_name: "Collector",
  email_verified: true,
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: "ws1",
    name: "Main Vault",
    slug: "main-vault",
    description: "",
    default_currency: "USD",
    auto_sort_enabled: true,
    is_default: true,
    role: "OWNER",
  },
  workspaces: [],
};

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

describe("session hardening", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    setAuthToken(null);
  });

  it("keeps access token in memory only and never writes tokens to web storage", () => {
    setAuthToken("mem-token-123");
    expect(getAuthToken()).toBe("mem-token-123");
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(sessionStorage.getItem(TOKEN_KEY)).toBeNull();
    setAuthToken(null);
    expect(getAuthToken()).toBeNull();
  });

  it("retries once on 401 after cookie refresh and sends credentials + X-Stacker-Client", async () => {
    setAuthToken("expired-tok");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Expired" }), { status: 401 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ access_token: "fresh-tok" }), { status: 200 })
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    const res = await apiFetch<{ ok: boolean }>("/items");
    expect(res).toEqual({ ok: true });
    expect(getAuthToken()).toBe("fresh-tok");
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const firstInit = fetchMock.mock.calls[0][1] as RequestInit;
    expect(firstInit.credentials).toBe("include");
    expect(new Headers(firstInit.headers).get("X-Stacker-Client")).toBe("web");
  });

  it("deduplicates concurrent refreshAccessToken calls and handles network errors", async () => {
    const fetchMock = vi.fn().mockRejectedValueOnce(new Error("offline"));
    vi.stubGlobal("fetch", fetchMock);
    const [a, b] = await Promise.all([refreshAccessToken(), refreshAccessToken()]);
    expect(a).toBeNull();
    expect(b).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("lists active sessions, revokes another session, revokes current session, and signs out all devices", async () => {
    const getSessionsSpy = vi.spyOn(api, "getSessions").mockResolvedValue([
      {
        id: "s-cur",
        created_at: "2026-12-01T00:00:00Z",
        last_used_at: "2026-12-10T00:00:00Z",
        expires_at: "2027-01-01T00:00:00Z",
        user_agent: "Mozilla/5.0 Current",
        ip_address: "203.0.113.x",
        is_current: true,
      },
      {
        id: "s-other",
        created_at: "2026-12-02T00:00:00Z",
        last_used_at: null,
        expires_at: "2027-01-02T00:00:00Z",
        user_agent: "StackerStash-iOS",
        ip_address: "198.51.100.x",
        is_current: false,
      },
    ]);
    const revokeSpy = vi
      .spyOn(api, "revokeSession")
      .mockResolvedValueOnce({ detail: "Session revoked.", is_current: false })
      .mockResolvedValueOnce({ detail: "Session revoked.", is_current: true });
    const logoutAllSpy = vi
      .spyOn(api, "logoutAll")
      .mockResolvedValue({ detail: "All sessions revoked." });
    const onUnauthorized = vi.fn();
    const unsub = authEvents.subscribe((e) => {
      if (e === "unauthorized") onUnauthorized();
    });

    const onNotice = vi.fn();
    renderWithProviders(
      <ProfileSecuritySection resolvedUser={DEMO_USER} onNotice={onNotice} />
    );

    await waitFor(() => expect(screen.getByText("Mozilla/5.0 Current")).toBeInTheDocument());
    expect(screen.getByText("Current")).toBeInTheDocument();
    expect(screen.getByText("StackerStash-iOS")).toBeInTheDocument();
    expect(getSessionsSpy).toHaveBeenCalled();

    const revokeBtns = screen.getAllByRole("button", { name: /Revoke/i });
    fireEvent.click(revokeBtns[1]);
    await waitFor(() => expect(revokeSpy).toHaveBeenCalledWith("s-other"));
    expect(onNotice).toHaveBeenCalledWith("Session revoked.");

    fireEvent.click(revokeBtns[0]);
    await waitFor(() => expect(revokeSpy).toHaveBeenCalledWith("s-cur"));
    expect(onUnauthorized).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Sign out all devices/i }));
    await waitFor(() => expect(logoutAllSpy).toHaveBeenCalled());
    expect(onUnauthorized).toHaveBeenCalledTimes(2);
    unsub();
  });
});
