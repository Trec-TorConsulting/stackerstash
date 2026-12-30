import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Layout } from "../components/Layout";
import { ToastProvider } from "../components/ToastProvider";
import { ApiError, api, type AuthUser } from "../lib/api";
import * as emergencyApiMod from "../lib/emergencyApi";
import { EmergencyAccessPage } from "../pages/EmergencyAccessPage";
import { SettingsPage } from "../pages/SettingsPage";

const owner: AuthUser = {
  id: "u1",
  email: "owner@example.com",
  display_name: "Owner",
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: "ws-1",
    name: "Main Vault",
    slug: "main-vault",
    default_currency: "USD",
    role: "OWNER",
  },
  workspaces: [
    {
      id: "ws-1",
      name: "Main Vault",
      slug: "main-vault",
      default_currency: "USD",
      role: "OWNER",
    },
  ],
};

function renderWithProviders(ui: React.ReactNode, initialEntry = "/") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[initialEntry]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("Emergency Access in Settings & redesigned UX", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "listPendingInvites").mockResolvedValue([]);
    vi.spyOn(api, "getContainers").mockResolvedValue([] as never);
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([
      {
        id: "b1",
        name: "Pat",
        email: "pat@example.com",
        waiting_period_days: 14,
        is_active: true,
        invite_token: "tok-1234567890",
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([
      {
        id: "r1",
        beneficiary_id: "b1",
        beneficiary_name: "Pat",
        status: "CUSTOM_UNKNOWN",
        requested_at: "2026-01-01T00:00:00Z",
        expires_at: "2026-02-01T00:00:00Z",
        notes: "",
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "getVaultEncryption").mockResolvedValue({
      enabled: true,
      salt_b64: "",
      wrapped_dek_b64: "",
      decoy_wrapped_dek_b64: "",
      webauthn_credential_ids: [],
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("removes Emergency from the Tools sidebar in Layout", async () => {
    renderWithProviders(
      <Routes>
        <Route element={<Layout user={owner} onLogout={vi.fn()} onSwitchWorkspace={vi.fn()} />}>
          <Route path="/settings" element={<div>Settings stub</div>} />
        </Route>
      </Routes>,
      "/settings",
    );
    expect(await screen.findByText("Settings stub")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Emergency" })).not.toBeInTheDocument();
  });

  it("renders Emergency & Security tab inside SettingsPage", async () => {
    vi.spyOn(api, "me").mockResolvedValue(owner);
    vi.spyOn(api, "getBillingStatus").mockResolvedValue({
      plan: "FREE",
      status: "ACTIVE",
      limits: {},
    } as never);
    vi.spyOn(api, "getPlans").mockResolvedValue([] as never);
    vi.spyOn(api, "getWorkspaces").mockResolvedValue(owner.workspaces as never);
    vi.spyOn(api, "getWorkspaceSettings").mockResolvedValue({} as never);

    renderWithProviders(
      <SettingsPage currentUser={owner} onUserUpdated={vi.fn()} />,
      "/settings?tab=emergency",
    );

    const tab = await screen.findByRole("tab", { name: /Emergency & Security/i });
    expect(tab).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText(/Insurance & Estate Kit/i)).toBeInTheDocument();
    expect(await screen.findByText("Enabled")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: /Emergency Access/i })).toBeInTheDocument();
  });

  it("copies invite token and deletes beneficiary with error handling", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    const delSpy = vi
      .spyOn(emergencyApiMod.emergencyApi, "deleteBeneficiary")
      .mockResolvedValueOnce({ ok: true })
      .mockRejectedValueOnce(new ApiError("Cannot remove", { status: 400 }));

    renderWithProviders(<EmergencyAccessPage />);
    expect(await screen.findByText(/Pat <pat@example\.com>/)).toBeInTheDocument();
    expect(screen.getByText("Enabled")).toBeInTheDocument();
    expect(screen.getByText("CUSTOM_UNKNOWN")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Copy token/i }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("tok-1234567890"));
    expect(await screen.findByText("Invite token copied")).toBeInTheDocument();

    writeText.mockRejectedValueOnce(new Error("blocked"));
    fireEvent.click(screen.getByRole("button", { name: /Copy token/i }));
    expect(await screen.findByText("Could not copy token")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Remove Pat" }));
    await waitFor(() => expect(delSpy).toHaveBeenCalledWith("b1"));
    expect(await screen.findByText("Beneficiary removed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Remove Pat" }));
    expect(await screen.findByText("Cannot remove")).toBeInTheDocument();

    // Generic non-ApiError fallback messages
    delSpy.mockRejectedValueOnce(new Error("boom"));
    fireEvent.click(screen.getByRole("button", { name: "Remove Pat" }));
    expect(await screen.findByText("Remove failed")).toBeInTheDocument();

    vi.spyOn(emergencyApiMod.emergencyApi, "createBeneficiary").mockRejectedValueOnce(new Error("boom"));
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByText("Failed")).toBeInTheDocument();

    vi.spyOn(emergencyApiMod.emergencyApi, "requestAccessPublic").mockRejectedValueOnce(new Error("boom"));
    fireEvent.click(screen.getByRole("button", { name: "Beneficiary request portal" }));
    expect((await screen.findAllByText("Failed")).length).toBeGreaterThanOrEqual(1);
  });

  it("covers pending request non-ApiError deny and ApiError sticker PDF", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([
      {
        id: "r-pend",
        beneficiary_id: "b1",
        beneficiary_name: "Pat",
        status: "PENDING",
        requested_at: "2026-01-01T00:00:00Z",
        expires_at: "2026-02-01T00:00:00Z",
        notes: "",
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([
      {
        id: "t1",
        container_id: "c1",
        label: "Safe",
        deep_link: "stackerstash://container/t1",
        nfc_payload: "",
        offline_snapshot: {},
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "rejectAccessRequest").mockRejectedValueOnce(new Error("deny err"));
    vi.spyOn(emergencyApiMod.emergencyApi, "downloadStickerPdf").mockRejectedValueOnce(
      new ApiError("PDF unavailable", { status: 503 }),
    );

    renderWithProviders(<EmergencyAccessPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Deny" }));
    expect(await screen.findByText("Failed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "QR sticker PDF" }));
    expect(await screen.findByText("PDF unavailable")).toBeInTheDocument();
  });
});
