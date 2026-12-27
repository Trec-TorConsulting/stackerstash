import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { VerificationLabPanel } from "../components/VerificationLabPanel";
import { ToastProvider } from "../components/ToastProvider";
import * as verificationApiMod from "../lib/verificationApi";

vi.mock("../lib/acousticPing", () => ({
  FFT_SIZE: 16384,
  calibrateAmbientNoise: vi.fn().mockResolvedValue(0.1),
  extractPeaksFromFrequencyData: vi.fn().mockReturnValue([{ hz: 4120, magnitude: 0.9 }]),
  matchBestProfile: vi.fn().mockReturnValue({
    profile: { label: "American Silver Eagle", code: "ASE" },
    matched: true,
    nearestHz: 4120,
    deltaHz: 5,
  }),
}));

const connectMock = vi.fn().mockResolvedValue(undefined);
vi.mock("../hooks/useBleScale", () => ({
  useBleScale: () => ({
    supported: true,
    weightG: 31.1,
    error: null,
    connect: connectMock,
  }),
}));

function renderPanel(props: { itemId: string; physicallyVerified?: boolean } = { itemId: "i1" }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <VerificationLabPanel {...props} />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("VerificationLabPanel coverage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    connectMock.mockClear();
    vi.spyOn(verificationApiMod.verificationApi, "list").mockResolvedValue([]);
    vi.spyOn(verificationApiMod.verificationApi, "create").mockResolvedValue({
      id: "v-auto",
      item_id: "i1",
      method: "ACOUSTIC_PING",
      passed: true,
      notes: "",
      measured_weight_g: null,
      measured_diameter_mm: null,
      measured_thickness_mm: null,
      measured_sg: null,
      resonance_hz: "4120",
      sigma_reading: "",
      xrf_composition: {},
      evidence_photo_id: null,
      created_at: "2026-01-01T00:00:00Z",
    });
  });

  it("auto-saves matched acoustic pings and renders SG / BLE paths", async () => {
    const stop = vi.fn();
    vi.stubGlobal("navigator", {
      userAgent: navigator.userAgent,
      mediaDevices: {
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }),
      },
    });
    class FakeAnalyser {
      fftSize = 16384;
      frequencyBinCount = 64;
      getByteFrequencyData(arr: Uint8Array) {
        arr.fill(180);
      }
    }
    class FakeAudioContext {
      sampleRate = 44100;
      createMediaStreamSource() {
        return { connect: vi.fn() };
      }
      createAnalyser() {
        return new FakeAnalyser();
      }
      async close() {}
    }
    vi.stubGlobal("AudioContext", FakeAudioContext);
    vi.useFakeTimers({ shouldAdvanceTime: true });

    renderPanel();
    fireEvent.click(screen.getByRole("button", { name: /Acoustic ping/i }));
    await vi.advanceTimersByTimeAsync(1100);
    vi.useRealTimers();
    await waitFor(() =>
      expect(verificationApiMod.verificationApi.create).toHaveBeenCalledWith(
        "i1",
        expect.objectContaining({ method: "ACOUSTIC_PING", passed: true }),
      ),
    );
    expect(await screen.findByText(/Peaks:/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /BLE scale/i }));
    expect(connectMock).toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Weight g"), { target: { value: "31.1" } });
    fireEvent.change(screen.getByLabelText("Dry g (SG)"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("Displaced water g"), { target: { value: "1.0" } });
    fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "MORGAN" } });
    fireEvent.click(screen.getByRole("button", { name: "Save hardware / SG log" }));
    expect(await screen.findByText(/Verification logged/i)).toBeInTheDocument();
  });

  it("surfaces save errors from the verification API", async () => {
    const { ApiError } = await import("../lib/api");
    vi.spyOn(verificationApiMod.verificationApi, "create").mockRejectedValue(
      new ApiError("save boom", { status: 400 }),
    );
    renderPanel();
    fireEvent.change(screen.getByLabelText("Weight g"), { target: { value: "31.1" } });
    fireEvent.click(screen.getByRole("button", { name: "Save hardware / SG log" }));
    expect(await screen.findByText("save boom")).toBeInTheDocument();
  });
});