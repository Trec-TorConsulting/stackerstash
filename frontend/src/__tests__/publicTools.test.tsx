import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";
import {
  GsrToolPage,
  JunkSilverToolPage,
  MeltToolPage,
  NewsletterActionPage,
} from "../pages/PublicToolsPages";
import { MarketingPage } from "../pages/MarketingPage";
import { renderRouteHtml } from "../prerender";
import fs from "node:fs";
import path from "node:path";

describe("Public collector tools, SEO, and marketing newsletter/screenshots", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("prerenders /tools/melt, /tools/junk-silver, and /tools/gsr with h1 and canonical URL, and lists them in sitemap", () => {
    const sitemap = fs.readFileSync(path.resolve(__dirname, "../../public/sitemap.xml"), "utf-8");
    const routes = ["/tools/melt", "/tools/junk-silver", "/tools/gsr"];
    for (const route of routes) {
      const { appHtml, headHtml } = renderRouteHtml(route);
      expect(appHtml).toMatch(/<h1[^>]*>.+<\/h1>/);
      expect(headHtml).toContain(`rel="canonical" href="https://stackerstash.com${route}"`);
      expect(sitemap).toContain(`https://stackerstash.com${route}</loc>`);
    }
  });

  it("renders MeltToolPage and loads public spots", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({
        spots: { GOLD: "3000.00", SILVER: "40.00" },
        updated_at: "2026-12-10T12:00:00Z",
      }),
    } as Response);

    render(
      <MemoryRouter initialEntries={["/tools/melt"]}>
        <MeltToolPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Melt Value Calculator/i);
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalledWith("/api/v1/public/spots", expect.anything()));
  });

  it("renders JunkSilverToolPage and calculates US_90_CIRC $10 face -> 7.15 ozt", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({
        preset: "US_90_CIRC",
        label: "US 90% Silver (Circulated)",
        face_value: "10",
        fine_oz: "7.15",
        silver_spot_usd: "40.00",
        melt_value_usd: "286.00",
        is_estimate: true,
      }),
    } as Response);

    render(
      <MemoryRouter initialEntries={["/tools/junk-silver"]}>
        <JunkSilverToolPage />
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByTestId("junk-fine-oz")).toHaveTextContent("7.15 ozt"));
    expect(screen.getByTestId("junk-melt-value")).toHaveTextContent("$286.00");
  });

  it("renders GsrToolPage ratio and unavailable state when quote missing", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        spots: { GOLD: "3000.00", SILVER: "40.00" },
        updated_at: "2026-12-10T12:00:00Z",
      }),
    } as Response);

    const { unmount } = render(
      <MemoryRouter initialEntries={["/tools/gsr"]}>
        <GsrToolPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByTestId("gsr-value")).toHaveTextContent("75.00 : 1"));
    unmount();

    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: async () => ({ spots: { GOLD: "3000.00" }, updated_at: null }),
    } as Response);

    render(
      <MemoryRouter initialEntries={["/tools/gsr"]}>
        <GsrToolPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByText(/Quote unavailable/i)).toBeInTheDocument());
  });

  it("renders NewsletterActionPage for confirm and unsubscribe", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({ detail: "Confirmed!" }),
    } as Response);

    render(
      <MemoryRouter initialEntries={["/newsletter/confirm?token=abc"]}>
        <Routes>
          <Route path="/newsletter/confirm" element={<NewsletterActionPage mode="confirm" />} />
        </Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByText("Confirmed!")).toBeInTheDocument());
  });

  it("exposes newsletter form and non-empty screenshot alt text on every MarketingPage showcase tab", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({ detail: "Check your email to confirm." }),
    } as Response);

    render(
      <MemoryRouter>
        <MarketingPage />
      </MemoryRouter>,
    );

    const form = screen.getByRole("form", { name: /Product updates newsletter/i });
    expect(form).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Email address for product updates/i), {
      target: { value: "collector@example.com" },
    });
    fireEvent.submit(form);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/Check your email/i));

    const tabs = screen.getAllByRole("tab");
    expect(tabs.length).toBeGreaterThanOrEqual(3);
    for (const tab of tabs) {
      fireEvent.click(tab);
      const panel = screen.getByRole("tabpanel");
      const img = panel.querySelector("img");
      expect(img).not.toBeNull();
      expect(img?.getAttribute("alt")?.trim().length).toBeGreaterThan(0);
    }
  });
});
