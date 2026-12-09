import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import fs from "node:fs";
import path from "node:path";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { Layout } from "../components/Layout";
import { PublicHeader } from "../components/PublicHeader";
import { SeoHead } from "../components/SeoHead";
import { SiteFooter } from "../components/SiteFooter";
import { HELP_ARTICLES, searchHelpArticles } from "../content/helpCatalog";
import * as apiModule from "../lib/api";
import { resolveSeoConfig } from "../lib/seo";
import { HelpCenterPage } from "../pages/HelpCenterPage";
import { PRERENDER_ROUTES, renderRouteHtml } from "../prerender";

const REQUIRED_TOPICS = [
  "Dashboard",
  "Vault",
  "Scan",
  "Containers",
  "Albums",
  "Want-List",
  "Alerts",
  "Deal Finder",
  "Submissions",
  "Group Grading",
  "Verify Lab",
  "Tax Center",
  "Insurance",
  "Emergency",
  "Dealer Desk",
  "POS",
  "Settings",
  "create a vault",
  "Guided Scan",
  "import",
  "appraisals",
  "sharing",
  "billing",
  "self-host",
  "API",
];

const FRONTEND_DIR = path.resolve(__dirname, "../..");

function renderHelp(route: string, shell: "public" | "app" = "public") {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <Routes>
        <Route path="/docs" element={<HelpCenterPage shell={shell} />} />
        <Route path="/docs/:slug" element={<HelpCenterPage shell={shell} />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("help center", () => {
  it("covers every required topic in the catalog", () => {
    const blob = HELP_ARTICLES.map((article) =>
      [article.title, article.summary, ...article.headings, ...article.steps].join("\n"),
    ).join("\n");
    for (const topic of REQUIRED_TOPICS) {
      expect(searchHelpArticles(topic).length, topic).toBeGreaterThan(0);
      expect(blob.toLowerCase()).toContain(topic.toLowerCase());
    }
    const iphone = HELP_ARTICLES.find((article) => article.slug === "iphone-scan");
    expect(iphone?.steps.join(" ")).toMatch(/front starts at 1x/i);
    expect(iphone?.steps.join(" ")).toMatch(/returns to 1x/i);
    expect(iphone?.steps.join(" ")).toMatch(/brackets turn green/i);
    expect(blob).toContain("Guided Scan");
    expect(searchHelpArticles("weight").some((article) => article.slug === "metal-weight")).toBe(true);
    expect(searchHelpArticles("sell").some((article) => article.slug === "vault-reports")).toBe(true);
    expect(blob).not.toMatch(/localhost/);
    expect(blob).not.toMatch(/Take Photo/);
  });

  it("renders the search box on /docs without a session", async () => {
    apiModule.setAuthToken(null);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={["/docs"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByLabelText("Search help")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Docs" }).length).toBeGreaterThanOrEqual(1);
  });

  it("filters import to the CSV article and shows an empty state for nonsense", () => {
    renderHelp("/docs");
    fireEvent.change(screen.getByLabelText("Search help"), { target: { value: "import" } });
    expect(screen.getByRole("link", { name: /Import a CSV/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Scan on iPhone/ })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search help"), { target: { value: "zzzz-no-such-guide" } });
    expect(screen.getByText(/Nothing matched/)).toBeInTheDocument();
  });

  it("keeps an unknown slug on a not-found page that links back to /docs", () => {
    renderHelp("/docs/not-a-real-guide");
    expect(screen.getByRole("heading", { name: "Article not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to help" })).toHaveAttribute("href", "/docs");
    expect(screen.queryByText(/Unlocking vault/i)).not.toBeInTheDocument();
  });

  it("links Docs from the public header, mobile drawer, and footer", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <PublicHeader />
        <SiteFooter />
      </MemoryRouter>,
    );
    expect(screen.getAllByRole("link", { name: "Docs" }).length).toBeGreaterThanOrEqual(2);
    fireEvent.click(screen.getByRole("button", { name: "Open navigation menu" }));
    const drawer = screen.getByRole("navigation", { name: "Mobile navigation" });
    expect(drawer).toHaveTextContent("Docs");
  });

  it("links Help from the signed-in shell", async () => {
    vi.spyOn(apiModule.api, "listPendingInvites").mockResolvedValue([]);
    const user: apiModule.AuthUser = {
      id: "u1",
      email: "owner@example.com",
      display_name: "Owner",
      is_staff: false,
      is_superuser: false,
      workspace: {
        id: "ws-1",
        name: "Shared Family",
        slug: "shared-family",
        default_currency: "USD",
        role: "EDITOR",
      },
      workspaces: [],
    };
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route element={<Layout user={user} onLogout={vi.fn()} onSwitchWorkspace={vi.fn()} />}>
              <Route path="/" element={<div>Home</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await waitFor(() => expect(screen.getByRole("link", { name: "Help" })).toHaveAttribute("href", "/docs"));
  });

  it("prerenders help home and an article, and indexes them", () => {
    expect(PRERENDER_ROUTES).toContain("/docs");
    expect(PRERENDER_ROUTES).toContain("/docs/import-csv");
    const home = renderRouteHtml("/docs");
    expect(home.appHtml).toContain("Search help");
    const article = renderRouteHtml("/docs/import-csv");
    expect(article.appHtml).toContain("Import a CSV");
    expect(article.headHtml).toContain("Import a CSV — Help — Stacker Stash");

    const robots = fs.readFileSync(path.join(FRONTEND_DIR, "public/robots.txt"), "utf8");
    expect(robots).not.toContain("Disallow: /docs");
    const sitemap = fs.readFileSync(path.join(FRONTEND_DIR, "public/sitemap.xml"), "utf8");
    expect(sitemap).toContain("<loc>https://stackerstash.com/docs</loc>");
    expect(sitemap).toContain("<loc>https://stackerstash.com/docs/import-csv</loc>");
    expect(sitemap).toContain("<lastmod>2026-12-09</lastmod>");

    render(
      <MemoryRouter initialEntries={["/docs/web-scan"]}>
        <SeoHead />
      </MemoryRouter>,
    );
    expect(document.title).toBe(resolveSeoConfig("/docs/web-scan").title);
    expect(document.title).toContain("Guided Scan");
  });
});
