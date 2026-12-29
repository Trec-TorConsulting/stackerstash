import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { KnowledgeBrowserPanel } from "../components/knowledge/KnowledgeBrowserPanel";

describe("KnowledgeBrowserPanel", () => {
  it("searches, selects issue, shows offline badge, and submits report", () => {
    const onSearch = vi.fn();
    const onSelect = vi.fn();
    const onReport = vi.fn();
    render(
      <KnowledgeBrowserPanel
        items={[{ issue_id: "i1", title: "1909-S Lincoln Cent", asset_class: "COIN" }]}
        offline
        onSearch={onSearch}
        onSelectIssue={onSelect}
        onReportError={onReport}
      />
    );
    expect(screen.getByTestId("kb-offline-badge")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search knowledge base"), { target: { value: "Lincoln" } });
    fireEvent.click(screen.getByText("Search"));
    expect(onSearch).toHaveBeenCalledWith("Lincoln");
    fireEvent.click(screen.getByText("1909-S Lincoln Cent"));
    expect(onSelect).toHaveBeenCalledWith("i1");
    fireEvent.change(screen.getByLabelText("Report correction"), { target: { value: "Wrong mintage" } });
    fireEvent.click(screen.getByText("Report"));
    expect(onReport).toHaveBeenCalledWith("i1", "Wrong mintage");
  });
});
