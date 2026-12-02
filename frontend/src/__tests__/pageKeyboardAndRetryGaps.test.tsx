import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { AdminPortalPage } from "../pages/AdminPortalPage";
import { InviteAcceptPage } from "../pages/InviteAcceptPage";
import { SpecificationsPage } from "../pages/SpecificationsPage";

afterEach(() => vi.restoreAllMocks());

function shell(ui: React.ReactNode, path = "/") {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("SpecificationsPage tab keyboard navigation", () => {
  it("supports arrows, Home, End and ignores other keys", () => {
    shell(<SpecificationsPage />);
    const tabs = screen.getAllByRole("tab");
    const first = tabs[0];
    first.focus();
    fireEvent.keyDown(first, { key: "ArrowRight" });
    expect(screen.getAllByRole("tab")[1]).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(screen.getAllByRole("tab")[1]);
    fireEvent.keyDown(screen.getAllByRole("tab")[1], { key: "ArrowLeft" });
    expect(screen.getAllByRole("tab")[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getAllByRole("tab")[0], { key: "End" });
    const last = screen.getAllByRole("tab").at(-1)!;
    expect(last).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(last, { key: "Home" });
    expect(screen.getAllByRole("tab")[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getAllByRole("tab")[0], { key: "x" });
    expect(screen.getAllByRole("tab")[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getAllByRole("tab")[2]);
    expect(screen.getAllByRole("tab")[2]).toHaveAttribute("aria-selected", "true");
  });
});

const STAFF: apiModule.AuthUser = {
  id: "a",
  email: "admin@example.com",
  display_name: "Admin",
  is_staff: true,
  is_superuser: false,
  workspace: { id: "w", name: "Admin", slug: "admin", default_currency: "USD", role: "OWNER" },
  workspaces: [],
};

describe("AdminPortalPage keyboard tabs and dedicated URL validation", () => {
  it("moves between tabs with arrow keys and rejects non-http dedicated URLs", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminWorkspaces").mockResolvedValue([]);
    const update = vi.spyOn(apiModule.api, "adminUpdateDedicatedInstance").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminListDedicatedInstances").mockResolvedValue([
      {
        id: "i1",
        user_id: "u",
        user_email: "c@example.com",
        user_display_name: "C",
        status: "REQUESTED",
        requested_subdomain: "c",
        dedicated_url: "",
        admin_notes: "",
        provisioned_at: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
    shell(<AdminPortalPage currentUser={STAFF} />);
    const tablist = await screen.findByRole("tablist", { name: "Admin sections" });
    const tabs = screen.getAllByRole("tab");

    fireEvent.keyDown(tablist, { key: "ArrowRight" }); // focus is not on a tab -> ignored
    fireEvent.keyDown(tablist, { key: "Enter" });
    tabs[0].focus();
    fireEvent.keyDown(tablist, { key: "ArrowRight" });
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(tablist, { key: "ArrowLeft" });
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(tablist, { key: "ArrowLeft" }); // wraps to last tab
    expect(tabs.at(-1)).toHaveAttribute("aria-selected", "true");

    const urlInput = await screen.findByLabelText("Dedicated URL for c@example.com");
    fireEvent.change(urlInput, { target: { value: "ftp://files.example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Instance" }));
    expect(await screen.findByText("Dedicated URL must be a valid http(s) URL.")).toBeInTheDocument();
    expect(update).not.toHaveBeenCalled();
  });
});

describe("InviteAcceptPage load failure retry", () => {
  it("offers Retry for server errors", async () => {
    const preview = vi
      .spyOn(apiModule.api, "previewInvite")
      .mockRejectedValueOnce(new apiModule.ApiError("Server exploded", { status: 500 }))
      .mockResolvedValue({
        id: "i",
        workspace_id: "w",
        workspace_name: "Recovered Vault",
        owner_email: "o@e.com",
        invited_by_email: "o@e.com",
        email: "me@e.com",
        role: "VIEWER",
        status: "PENDING",
        expires_at: new Date(Date.now() + 86_400_000).toISOString(),
        is_expired: false,
      });
    shell(
      <Routes>
        <Route path="/invite/:token" element={<InviteAcceptPage currentUser={null} />} />
      </Routes>,
      "/invite/tok",
    );
    expect(await screen.findByText("Server exploded")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Recovered Vault")).toBeInTheDocument();
    await waitFor(() => expect(preview).toHaveBeenCalledTimes(2));
  });
});
