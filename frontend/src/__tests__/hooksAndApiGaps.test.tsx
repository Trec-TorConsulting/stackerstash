import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { type ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import { VaultSwitcher } from "../components/VaultSwitcher";
import { useAppraisalJob } from "../hooks/useAppraisalJob";
import { ApiError, api, apiFetch, type AppraisalJob, type AuthUser } from "../lib/api";

const job = (over: Partial<AppraisalJob> = {}): AppraisalJob =>
  ({ id: "j1", item_id: "i1", status: "RUNNING", ...over }) as AppraisalJob;

function hookWrapper(initial = "/items/i1?job=j1") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initial]}>{children}</MemoryRouter>
    </QueryClientProvider>
  );
  return { Wrapper, client };
}

beforeEach(() => vi.restoreAllMocks());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("useAppraisalJob", () => {
  it("drops jobs belonging to another item", async () => {
    vi.spyOn(api, "getAppraisalJob").mockResolvedValue(job({ item_id: "other" }));
    const { Wrapper } = hookWrapper();
    const { result } = renderHook(() => useAppraisalJob({ itemId: "i1", initialJobId: "j1" }), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.isPolling).toBe(false));
    expect(result.current.activeJob).toBeNull();
  });

  it.each([401, 403, 404])("clears the job on HTTP %i", async (status) => {
    vi.spyOn(api, "getAppraisalJob").mockRejectedValue(new ApiError("nope", { status }));
    const { Wrapper } = hookWrapper();
    const { result } = renderHook(() => useAppraisalJob({ itemId: "i1", initialJobId: "j1" }), { wrapper: Wrapper });
    await waitFor(() => expect(api.getAppraisalJob).toHaveBeenCalled());
    await waitFor(() => expect(result.current.isPolling).toBe(false));
  });

  it("gives up after repeated transient errors", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const spy = vi.spyOn(api, "getAppraisalJob").mockRejectedValue(new ApiError("boom", { status: 500 }));
    const { Wrapper } = hookWrapper();
    const { result } = renderHook(() => useAppraisalJob({ itemId: "i1", initialJobId: "j1" }), { wrapper: Wrapper });
    for (let i = 0; i < 5; i += 1) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(6000);
      });
    }
    expect(spy.mock.calls.length).toBeGreaterThanOrEqual(3);
    await waitFor(() => expect(result.current.isPolling).toBe(false));
  });

  it("stops polling after the max duration and marks the job as timed out", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.spyOn(api, "getAppraisalJob").mockResolvedValue(job());
    const { Wrapper } = hookWrapper();
    const { result } = renderHook(() => useAppraisalJob({ itemId: "i1", initialJobId: "j1" }), { wrapper: Wrapper });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1600);
    });
    expect(result.current.activeJob?.status).toBe("RUNNING");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3 * 60 * 1000 + 6000);
    });
    await waitFor(() => expect(result.current.timedOut).toBe(true));
  });

  it("backs off, completes on FAILED, and supports dismissJob / startJob", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const spy = vi
      .spyOn(api, "getAppraisalJob")
      .mockResolvedValueOnce(job())
      .mockResolvedValueOnce(job())
      .mockResolvedValueOnce(job())
      .mockResolvedValueOnce(job())
      .mockResolvedValue(job({ status: "FAILED" }));
    const { Wrapper } = hookWrapper();
    const { result } = renderHook(() => useAppraisalJob({ itemId: "i1", initialJobId: "j1" }), { wrapper: Wrapper });
    for (let i = 0; i < 6; i += 1) {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(3100);
      });
    }
    await waitFor(() => expect(result.current.activeJob?.status).toBe("FAILED"));
    expect(spy.mock.calls.length).toBeGreaterThanOrEqual(5);

    act(() => result.current.dismissJob());
    expect(result.current.activeJob).toBeNull();
    act(() => result.current.startJob(job({ id: "j2", status: "COMPLETED" })));
    expect(result.current.activeJob?.id).toBe("j2");
  });
});

describe("apiFetch edge cases", () => {
  it("combines caller and timeout signals, or falls back to the caller signal", async () => {
    const seen: Array<AbortSignal | undefined | null> = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init: RequestInit) => {
        seen.push(init.signal);
        return new Response(JSON.stringify({ ok: 1 }), { status: 200 });
      }),
    );
    const ctrl = new AbortController();
    await apiFetch("/x", { signal: ctrl.signal });
    expect(seen[0]).not.toBe(ctrl.signal);

    const original = AbortSignal.any;
    // @ts-expect-error simulate older runtimes without AbortSignal.any
    AbortSignal.any = undefined;
    try {
      await apiFetch("/x", { signal: ctrl.signal });
      expect(seen[1]).toBe(ctrl.signal);
    } finally {
      AbortSignal.any = original;
    }
  });

  it("handles empty and malformed bodies", async () => {
    const bodies = ["   ", "{not json"];
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(bodies.shift(), { status: 200 })),
    );
    expect(await apiFetch("/blank")).toBeUndefined();
    await expect(apiFetch("/bad")).rejects.toThrow("Invalid JSON response from server");
  });

  it("requests paginated catalog pages, skipping empty filters", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ items: [], total_count: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await api.getItemsPage({ q: "silver", category: "" });
    const url = (fetchMock.mock.calls[0] as unknown as [string])[0];
    expect(url).toContain("paginated=true");
    expect(url).toContain("q=silver");
    expect(url).not.toContain("category");
  });
});

describe("VaultSwitcher keyboard edge cases", () => {
  const USER: AuthUser = {
    id: "u",
    email: "u@e.com",
    display_name: "U",
    is_staff: false,
    is_superuser: false,
    workspace: { id: "w1", name: "One", slug: "one", default_currency: "USD", role: "OWNER" },
    workspaces: [{ id: "w1", name: "One", slug: "one", default_currency: "USD", role: "OWNER" }],
  };

  it("leaves arrow keys alone while typing in the new-vault form", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <ToastProvider>
            <VaultSwitcher user={USER} />
          </ToastProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Switch active vault" }));
    fireEvent.click(screen.getByRole("button", { name: "New Vault" }));
    const input = screen.getByRole("textbox");
    input.focus();
    const ev = new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true, cancelable: true });
    input.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(false);
  });
});
