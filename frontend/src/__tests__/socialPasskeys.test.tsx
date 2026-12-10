import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProfileSecuritySection } from "../components/settings/ProfileSecuritySection";
import { ToastProvider } from "../components/ToastProvider";
import { SUBPROCESSORS } from "../data/marketingCatalog";
import { api } from "../lib/api";
import { AuthPage } from "../pages/AuthPage";
import { MarketingPage } from "../pages/MarketingPage";

vi.mock("@simplewebauthn/browser", () => ({
  startRegistration: vi.fn().mockResolvedValue({ id: "cred-1", rawId: "cred-1", response: {} }),
  startAuthentication: vi.fn().mockResolvedValue({ id: "cred-1", rawId: "cred-1", response: {} }),
}));

describe("Passkeys, Social Sign-In, and Privacy Subprocessor disclosures", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("starts passkey registration from Settings and renders the new passkey label", async () => {
    let passkeys: {
      id: string;
      label: string;
      sign_count: number;
      created_at: string;
      last_used_at: string | null;
    }[] = [];

    vi.spyOn(api, "getSessions").mockResolvedValue([]);
    vi.spyOn(api, "listPasskeys").mockImplementation(async () => passkeys);
    const optSpy = vi
      .spyOn(api, "passkeyRegisterOptions")
      .mockResolvedValue({ challenge_id: "ch-1", options: { challenge: "abc" } });
    const verSpy = vi.spyOn(api, "passkeyRegisterVerify").mockImplementation(async ({ label }) => {
      const created = {
        id: "pk-1",
        label,
        sign_count: 0,
        created_at: "2026-12-10T12:00:00Z",
        last_used_at: null,
      };
      passkeys = [created];
      return created;
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <ProfileSecuritySection
            resolvedUser={{
              id: "u1",
              email: "collector@example.com",
              display_name: "Collector",
              email_verified: true,
              is_staff: false,
              is_superuser: false,
              workspaces: [],
            } as any}
            onNotice={vi.fn()}
          />
        </ToastProvider>
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText(/Passkey label/i), {
      target: { value: "MacBook Touch ID" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Add Passkey/i }));

    await waitFor(() => expect(optSpy).toHaveBeenCalledWith("MacBook Touch ID"));
    await waitFor(() => expect(verSpy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByText("MacBook Touch ID")).toBeInTheDocument());
  });

  it("hides Google and Apple buttons when provider client IDs are empty and shows privacy subprocessor row", async () => {
    vi.spyOn(api, "getAuthProviders").mockResolvedValue({
      google_client_id: "",
      apple_client_id: "",
      passkeys_enabled: true,
    });

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AuthPage onAuth={vi.fn()} />
      </MemoryRouter>,
    );

    await waitFor(() => expect(api.getAuthProviders).toHaveBeenCalled());
    expect(screen.queryByTestId("google-signin-btn")).not.toBeInTheDocument();
    expect(screen.queryByTestId("apple-signin-btn")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign in with Passkey/i })).toBeInTheDocument();

    // Privacy page lists optional Google & Apple sign-in subprocessor
    expect(SUBPROCESSORS.some((s) => /Google Sign-In/i.test(s.name) && s.optional)).toBe(true);
    render(
      <MemoryRouter initialEntries={["/privacy"]}>
        <MarketingPage section="privacy" />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Google Sign-In & Sign in with Apple/i)).toBeInTheDocument();
  });
});
