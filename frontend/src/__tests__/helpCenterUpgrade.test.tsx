import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { findHelpArticle, searchHelpArticles } from "../content/helpCatalog";
import { HelpCenterPage } from "../pages/HelpCenterPage";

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

describe("Help Center upgraded UX & accuracy", () => {
  it("reflects current product locations and capabilities", () => {
    const emergency = findHelpArticle("emergency");
    expect(emergency?.whereToFind).toBe("Settings → Emergency & Security");
    expect(emergency?.openPath).toBe("/settings?tab=emergency");

    expect(searchHelpArticles("59 official").some((a) => a.slug === "albums")).toBe(true);
    expect(searchHelpArticles("Cancel batch").some((a) => a.slug === "submissions")).toBe(true);
    expect(searchHelpArticles("consignor").some((a) => a.slug === "dealer-desk")).toBe(true);
    expect(searchHelpArticles("Change due").some((a) => a.slug === "pos")).toBe(true);
    expect(searchHelpArticles("resale").some((a) => a.slug === "pos")).toBe(true);
    expect(searchHelpArticles("Export CSV").some((a) => a.slug === "vault-reports")).toBe(true);
    expect(searchHelpArticles("Settings → Emergency & Security").some((a) => a.slug === "emergency")).toBe(true);
  });

  it("supports group filter pills, quick start cards, and clearing search", () => {
    renderHelp("/docs");
    expect(screen.getByText("Quick Start")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "Dealer" }));
    expect(screen.queryByText("Quick Start")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Work the Dealer Desk/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Build Albums/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "All" }));
    const search = screen.getByLabelText("Search help");
    fireEvent.change(search, { target: { value: "consignor" } });
    expect(screen.queryByText("Quick Start")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Clear/i }));
    expect(search).toHaveValue("");
    expect(screen.getByText("Quick Start")).toBeInTheDocument();
  });

  it("shows Open in app link inside app shell, tips box, and related guides", () => {
    const { unmount } = renderHelp("/docs/submissions", "app");
    expect(screen.getByRole("link", { name: /Open in app/i })).toHaveAttribute("href", "/submissions");
    expect(screen.getByText("Good to know")).toBeInTheDocument();
    expect(screen.getByText("Related guides")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Split a Group Grading batch/i })).toBeInTheDocument();
    unmount();

    // Public shell hides Open in app button
    renderHelp("/docs/submissions", "public");
    expect(screen.queryByRole("link", { name: /Open in app/i })).not.toBeInTheDocument();
  });
});
