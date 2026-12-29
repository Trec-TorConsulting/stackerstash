import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CandidatePicker } from "../components/scan/CandidatePicker";

describe("CandidatePicker", () => {
  it("lets user select an alternate candidate and shows not-in-catalog badge", () => {
    const onSelect = vi.fn();
    render(
      <CandidatePicker
        candidates={[
          { issue_id: "c1", title: "1893-S Morgan Dollar", distinguishing_features: "$1, 1893, S" },
          { issue_id: "c2", title: "1893-O Morgan Dollar", distinguishing_features: "$1, 1893, O" },
        ]}
        selectedIssueId="c1"
        onSelect={onSelect}
      />
    );
    fireEvent.click(screen.getByText("1893-O Morgan Dollar"));
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ issue_id: "c2" }));
  });

  it("renders not-in-catalog marker when no candidates match", () => {
    render(<CandidatePicker candidates={[]} notInCatalog onSelect={vi.fn()} />);
    expect(screen.getByTestId("not-in-catalog-badge")).toBeInTheDocument();
  });
});
