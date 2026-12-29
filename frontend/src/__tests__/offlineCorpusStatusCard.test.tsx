import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { OfflineCorpusStatusCard } from "../components/settings/OfflineCorpusStatusCard";

describe("OfflineCorpusStatusCard", () => {
  it("shows version, error retry, and pack install/remove actions", () => {
    const onRetry = vi.fn();
    const onTogglePack = vi.fn();
    render(
      <OfflineCorpusStatusCard
        version="2026.12.29"
        lastSyncedAt="2026-12-29"
        errorMessage="Network timeout"
        packs={[
          {
            pack_id: "cards_ocr",
            title: "Cards OCR Pack",
            category: "CARD",
            version: "2026.12.29",
            bytes: 4096,
            installed: false,
          },
        ]}
        onRetry={onRetry}
        onTogglePack={onTogglePack}
      />
    );
    expect(screen.getByTestId("corpus-sync-error")).toHaveTextContent("Network timeout");
    fireEvent.click(screen.getByText("Sync now"));
    expect(onRetry).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText("Install"));
    expect(onTogglePack).toHaveBeenCalledWith("cards_ocr", true);
  });
});
