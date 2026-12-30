import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { AdminPortalPage } from "../pages/AdminPortalPage";

const SUPERUSER: apiModule.AuthUser = {
  id: "su-1",
  email: "owner@stackerstash.com",
  display_name: "Owner",
  is_staff: true,
  is_superuser: true,
  workspace: { id: "ws-1", name: "Owner Vault", slug: "owner", default_currency: "USD", role: "OWNER" },
  workspaces: [],
};

const STAFF_ONLY: apiModule.AuthUser = {
  ...SUPERUSER,
  id: "st-1",
  email: "staff@stackerstash.com",
  is_superuser: false,
};

function makePayload(overrides?: Partial<apiModule.AdminBillingSettingsResponse>): apiModule.AdminBillingSettingsResponse {
  return {
    can_edit: true,
    readiness: {
      stripe_live_mode: false,
      stripe_monthly_tiers_ready: ["PLUS"],
      stripe_annual_tiers_ready: [],
      stripe_checkout_ready: true,
      stripe_webhook_ready: false,
      apple_iap_ready: false,
      google_play_ready: false,
      enforce_tiers: true,
      app_base_url: "https://stackerstash.com",
      webhook_urls: {
        stripe: "https://stackerstash.com/api/v1/billing/webhook",
        apple_asn: "https://stackerstash.com/api/v1/billing/iap/apple-notifications",
        google_rtdn: "https://stackerstash.com/api/v1/billing/iap/google-rtdn",
      },
    },
    settings: [
      {
        key: "BILLING_ENFORCE_TIERS",
        label: "Enforce Plan Tiers & Quotas",
        group: "general",
        input_type: "boolean",
        is_secret: false,
        description: "Enforce limits.",
        placeholder: "true",
        default_value: "true",
        is_configured: true,
        source: "environment",
        value: "true",
        masked_hint: "true",
        updated_at: null,
        updated_by_email: null,
      },
      {
        key: "STRIPE_SECRET_KEY",
        label: "Stripe Secret Key",
        group: "stripe",
        input_type: "secret",
        is_secret: true,
        description: "Stripe API key.",
        placeholder: "sk_live_...",
        default_value: "",
        is_configured: true,
        source: "database",
        value: "",
        masked_hint: "••••9876",
        updated_at: "2026-12-29T12:00:00Z",
        updated_by_email: "owner@stackerstash.com",
      },
      {
        key: "STRIPE_PRICE_PLUS",
        label: "Stripe Price ID — Plus (Monthly)",
        group: "stripe",
        input_type: "text",
        is_secret: false,
        description: "Plus monthly price.",
        placeholder: "price_...",
        default_value: "",
        is_configured: false,
        source: "unset",
        value: "",
        masked_hint: "",
        updated_at: null,
        updated_by_email: null,
      },
      {
        key: "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON",
        label: "Google Play Service Account JSON",
        group: "google_play",
        input_type: "json_secret",
        is_secret: true,
        description: "Service account JSON.",
        placeholder: '{"type":"service_account"}',
        default_value: "",
        is_configured: false,
        source: "unset",
        value: "",
        masked_hint: "",
        updated_at: null,
        updated_by_email: null,
      },
    ],
    ...overrides,
  };
}

function renderAdmin(user: apiModule.AuthUser) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter>
          <AdminPortalPage currentUser={user} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

describe("Admin Billing & Payments tab", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders readiness strip, webhook copy URLs, saves & resets settings, and handles errors/retry", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({
      total_users: 1,
      active_users: 1,
      admin_users: 1,
      recent_signups_7d: 0,
      total_workspaces: 1,
      total_items: 0,
      total_containers: 0,
      total_market_value: "0.00",
      total_melt_value: "0.00",
      last_spot_sync: null,
    });
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings")
      .mockRejectedValueOnce(new Error("Billing settings failed"))
      .mockResolvedValueOnce(makePayload());

    const upsertSpy = vi
      .spyOn(apiModule.api, "adminUpsertBillingSetting")
      .mockRejectedValueOnce(new Error("Invalid prefix"))
      .mockResolvedValueOnce(
        makePayload({
          readiness: {
            ...makePayload().readiness,
            stripe_webhook_ready: true,
          },
        })
      )
      .mockResolvedValue(makePayload());
    const deleteSpy = vi
      .spyOn(apiModule.api, "adminDeleteBillingSetting")
      .mockResolvedValueOnce(makePayload({ settings: makePayload().settings.map((s) => (s.key === "STRIPE_SECRET_KEY" ? { ...s, source: "unset", is_configured: false, masked_hint: "" } : s)) }));

    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    renderAdmin(SUPERUSER);
    fireEvent.click(screen.getByRole("tab", { name: "Billing & Payments" }));

    // Error + Retry
    expect(await screen.findByText("Billing settings failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    // Readiness + masked secret + webhook copy
    expect(await screen.findByText("Stripe Checkout: Ready (Test)")).toBeInTheDocument();
    expect(screen.getByText("Stripe Webhooks: Missing Secret")).toBeInTheDocument();
    expect(screen.getByText("••••9876")).toBeInTheDocument();
    expect(screen.getByText("Updated by owner@stackerstash.com")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Copy Stripe Webhook URL" }));
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith("https://stackerstash.com/api/v1/billing/webhook")
    );

    // Save error then save success
    const priceInput = screen.getByLabelText("Stripe Price ID — Plus (Monthly)");
    fireEvent.change(priceInput, { target: { value: "bad_price" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Stripe Price ID — Plus (Monthly)" }));
    expect(await screen.findByText("Invalid prefix")).toBeInTheDocument();

    fireEvent.change(priceInput, { target: { value: "price_plus_123" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Stripe Price ID — Plus (Monthly)" }));
    await waitFor(() => expect(upsertSpy).toHaveBeenLastCalledWith("STRIPE_PRICE_PLUS", "price_plus_123"));
    expect(await screen.findByText("Stripe Webhooks: Ready")).toBeInTheDocument();

    // Reset DB override
    fireEvent.click(screen.getByRole("button", { name: "Reset Stripe Secret Key" }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith("STRIPE_SECRET_KEY"));
    expect(await screen.findByText("Reset STRIPE_SECRET_KEY to environment default.")).toBeInTheDocument();

    // Boolean select change & save
    const enforceSelect = screen.getByLabelText("Enforce Plan Tiers & Quotas");
    fireEvent.change(enforceSelect, { target: { value: "false" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Enforce Plan Tiers & Quotas" }));
    await waitFor(() =>
      expect(upsertSpy).toHaveBeenLastCalledWith("BILLING_ENFORCE_TIERS", "false")
    );

    // JSON secret textarea change & save
    const saTextarea = screen.getByLabelText("Google Play Service Account JSON");
    fireEvent.change(saTextarea, { target: { value: '{"type":"service_account"}' } });
    fireEvent.click(
      screen.getByRole("button", { name: "Save Google Play Service Account JSON" })
    );
    await waitFor(() =>
      expect(upsertSpy).toHaveBeenLastCalledWith(
        "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON",
        '{"type":"service_account"}'
      )
    );

    // Clipboard failure shows error toast
    writeText.mockRejectedValueOnce(new Error("Denied"));
    fireEvent.click(screen.getByRole("button", { name: "Copy Stripe Webhook URL" }));
    expect(await screen.findByText("Unable to copy URL to clipboard.")).toBeInTheDocument();
  });

  it("shows live mode, not configured fallback, and delete error toast", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValueOnce(
      makePayload({
        readiness: {
          ...makePayload().readiness,
          stripe_live_mode: true,
          stripe_checkout_ready: true,
        },
      })
    );
    vi.spyOn(apiModule.api, "adminDeleteBillingSetting").mockRejectedValueOnce(
      new Error("Reset boom")
    );

    renderAdmin(SUPERUSER);
    fireEvent.click(screen.getByRole("tab", { name: "Billing & Payments" }));

    expect(await screen.findByText("Stripe Checkout: Ready (Live)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reset Stripe Secret Key" }));
    expect(await screen.findByText("Reset boom")).toBeInTheDocument();
  });

  it("shows not configured when stripe secret and tiers are unset", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValueOnce(
      makePayload({
        readiness: {
          ...makePayload().readiness,
          stripe_live_mode: null,
          stripe_checkout_ready: false,
          stripe_monthly_tiers_ready: [],
          apple_iap_ready: true,
          google_play_ready: true,
          enforce_tiers: false,
        },
        settings: makePayload().settings.map((s) =>
          s.key === "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON"
            ? { ...s, is_configured: true, masked_hint: "JSON (••••.com)" }
            : s
        ),
      })
    );

    renderAdmin(SUPERUSER);
    fireEvent.click(screen.getByRole("tab", { name: "Billing & Payments" }));
    expect(await screen.findByText("Stripe Checkout: Not Configured")).toBeInTheDocument();
    expect(screen.getByText("Apple IAP: Ready")).toBeInTheDocument();
    expect(screen.getByText("Google Play IAP: Ready")).toBeInTheDocument();
    expect(screen.getByText("Tier Enforcement: Unmetered")).toBeInTheDocument();
  });

  it("shows generic Ready when stripe_live_mode is null but checkout is ready", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValueOnce(
      makePayload({
        readiness: {
          ...makePayload().readiness,
          stripe_live_mode: null,
          stripe_checkout_ready: true,
        },
      })
    );

    renderAdmin(SUPERUSER);
    fireEvent.click(screen.getByRole("tab", { name: "Billing & Payments" }));
    expect(await screen.findByText("Stripe Checkout: Ready")).toBeInTheDocument();
  });

  it("shows read-only view for non-superuser staff", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValue(
      makePayload({ can_edit: false })
    );

    renderAdmin(STAFF_ONLY);
    fireEvent.click(screen.getByRole("tab", { name: "Billing & Payments" }));

    expect(await screen.findByText(/Read-only view/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save Stripe Secret Key/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reset Stripe Secret Key/i })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Stripe Secret Key")).toBeDisabled();
  });

  it("renders Platform Settings tab with global PaaS readiness, group pills, and search", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValue(
      makePayload({
        readiness: {
          ...makePayload().readiness,
          email_ready: true,
          platform_ai_ready: true,
          grading_apis_ready: ["PCGS", "PSA"],
          syndication_ready: ["EBAY"],
          push_ready: true,
          mfa_enabled: false,
        },
        settings: [
          ...makePayload().settings,
          {
            key: "RESEND_API_KEY",
            label: "Resend API Key",
            group: "email",
            input_type: "secret",
            is_secret: true,
            description: "Resend transactional email key.",
            placeholder: "re_...",
            default_value: "",
            is_configured: true,
            source: "database",
            value: "",
            masked_hint: "••••1234",
            updated_at: null,
            updated_by_email: null,
          },
          {
            key: "MFA_ENABLED",
            label: "Enable MFA Challenges",
            group: "auth_security",
            input_type: "boolean",
            is_secret: false,
            description: "Master MFA switch.",
            placeholder: "true",
            default_value: "true",
            is_configured: true,
            source: "environment",
            value: "false",
            masked_hint: "false",
            updated_at: null,
            updated_by_email: null,
          },
          {
            key: "DEALER_ID_RETENTION_DAYS",
            label: "Dealer Seller ID Retention (Days)",
            group: "dealer_compliance",
            input_type: "integer",
            is_secret: false,
            description: "Days before purging seller IDs.",
            placeholder: "730",
            default_value: "730",
            is_configured: true,
            source: "environment",
            value: "730",
            masked_hint: "730",
            updated_at: null,
            updated_by_email: null,
          },
        ],
      })
    );

    renderAdmin(SUPERUSER);
    fireEvent.click(screen.getByRole("tab", { name: "Platform Settings" }));

    expect(await screen.findByText("Global PaaS Service Readiness")).toBeInTheDocument();
    expect(screen.getByText("Email (Resend): Ready")).toBeInTheDocument();
    expect(screen.getByText("Platform AI Vision: Ready")).toBeInTheDocument();
    expect(screen.getByText("Grading APIs: PCGS, PSA")).toBeInTheDocument();
    expect(screen.getByText("Syndication: EBAY")).toBeInTheDocument();
    expect(screen.getByText("Web Push (VAPID): Ready")).toBeInTheDocument();
    expect(screen.getByText("MFA Enforcement: Disabled")).toBeInTheDocument();

    // Filter by group pill
    fireEvent.click(screen.getByRole("button", { name: "Email" }));
    expect(screen.getByLabelText("Resend API Key")).toBeInTheDocument();
    expect(screen.queryByLabelText("Enable MFA Challenges")).not.toBeInTheDocument();

    // Reset to All and search
    fireEvent.click(screen.getByRole("button", { name: "All" }));
    fireEvent.change(screen.getByLabelText("Filter platform settings"), {
      target: { value: "RETENTION" },
    });
    expect(screen.getByLabelText("Dealer Seller ID Retention (Days)")).toBeInTheDocument();
    expect(screen.queryByLabelText("Resend API Key")).not.toBeInTheDocument();
  });

  it("shows Not Configured / None fallbacks on Platform Settings readiness strip", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValue(makePayload());

    renderAdmin(SUPERUSER);
    fireEvent.click(screen.getByRole("tab", { name: "Platform Settings" }));

    expect(await screen.findByText("Email (Resend): Not Configured")).toBeInTheDocument();
    expect(screen.getByText("Platform AI Vision: Not Configured")).toBeInTheDocument();
    expect(screen.getByText("Grading APIs: None")).toBeInTheDocument();
    expect(screen.getByText("Syndication: None")).toBeInTheDocument();
    expect(screen.getByText("Web Push (VAPID): Not Configured")).toBeInTheDocument();
    expect(screen.getByText("MFA Enforcement: Enabled")).toBeInTheDocument();
  });
});
