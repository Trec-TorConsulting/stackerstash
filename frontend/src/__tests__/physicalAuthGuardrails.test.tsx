import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import { VerificationLabPanel } from "../components/VerificationLabPanel";
import { NumismaticSpecsCard } from "../components/valuation/NumismaticSpecsCard";
import {
  buildProfileFromItem,
  checkDimensions,
  computeSpecificGravity,
  getCounterfeitDiagnosticForItem,
} from "../data/coinPingProfiles";
import type { CollectionItem } from "../lib/api";

vi.mock("../lib/verificationApi", () => ({
  verificationApi: {
    list: vi.fn().mockResolvedValue([]),
    create: vi.fn().mockResolvedValue({
      id: "log-1",
      item_id: "i1",
      method: "SPECIFIC_GRAVITY",
      passed: true,
      overall_status: "PASSED",
      created_at: new Date().toISOString(),
    }),
  },
}));

describe("physical authentication & dual SG math", () => {
  it("computes TARED_WATER_CUP and SUSPENDED_WEIGHT SG correctly", () => {
    expect(computeSpecificGravity(31.1, 2.96, "TARED_WATER_CUP")).toBeCloseTo(10.5068, 3);
    expect(computeSpecificGravity(31.1, 28.14, "SUSPENDED_WEIGHT")).toBeCloseTo(10.5068, 3);
    expect(computeSpecificGravity(31.1, 0, "TARED_WATER_CUP")).toBeNull();
    expect(computeSpecificGravity(31.1, 32, "SUSPENDED_WEIGHT")).toBeNull();
  });

  it("uses 30.00g for 2016+ Chinese Silver Pandas and flags magnetic fakes", () => {
    const pre = buildProfileFromItem({ title: "2015 Chinese Silver Panda", year: "2015" })!;
    const post = buildProfileFromItem({ title: "2020 Chinese Silver Panda", year: "2020" })!;
    expect(pre.weightG).toBe(31.103);
    expect(post.weightG).toBe(30.0);

    const failMag = checkDimensions(post, { magneticResponse: "STRONGLY_MAGNETIC" });
    expect(failMag.overallStatus).toBe("FAILED");
    expect(failMag.hint).toMatch(/magnetic/i);
  });

  it("renders inline counterfeit diagnostic card for 1893-S Morgan Dollar", () => {
    const card = getCounterfeitDiagnosticForItem({
      title: "1893-S Morgan Silver Dollar",
      year: "1893",
      mint_mark: "S",
    });
    expect(card?.risk_level).toBe("CRITICAL");

    render(
      <NumismaticSpecsCard
        item={
          {
            id: "m1",
            title: "1893-S Morgan Silver Dollar",
            year: "1893",
            mint_mark: "S",
            category: "COIN",
          } as CollectionItem
        }
      />
    );
    expect(screen.getByTestId("numismatic-counterfeit-card")).toBeInTheDocument();
  });

  it("renders VerificationLabPanel with SG rig toggle, magnetic selector, and counterfeit card", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <VerificationLabPanel
            itemId="i1"
            item={
              {
                id: "i1",
                title: "1893-S Morgan Silver Dollar",
                series: "Morgan Dollar",
                year: "1893",
                mint_mark: "S",
                category: "COIN",
              } as CollectionItem
            }
          />
        </ToastProvider>
      </QueryClientProvider>
    );
    expect(screen.getByTestId("counterfeit-diagnostic-card")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Suspended Under-Balance" }));
    expect(screen.getByText(/Submerged g/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Magnetic response"), {
      target: { value: "STRONGLY_MAGNETIC" },
    });
    expect(screen.getByText(/out of tolerance/i)).toBeInTheDocument();
  });
});
