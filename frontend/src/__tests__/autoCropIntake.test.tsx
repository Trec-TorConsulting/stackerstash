import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ScanAddPage, gradedSlabUploadOptions } from "../pages/ScanAddPage";
import { api } from "../lib/api";

vi.mock("../components/ToastProvider", () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }),
}));
vi.mock("../lib/workspaceContext", () => ({
  useWorkspacePermissions: () => ({
    workspace: { id: "ws-1", name: "Vault", role: "OWNER" },
    canEdit: true,
    isOwner: true,
  }),
}));
vi.mock("../lib/imageUtils", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/imageUtils")>();
  return {
    ...actual,
    normalizeImageFileForUpload: vi.fn(async (f: File) => f),
  };
});
vi.mock("../lib/cameraMetrics", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/cameraMetrics")>();
  return {
    ...actual,
    evaluateImageFileGlare: vi.fn(async () => ({ hasGlare: false, glareRatio: 0 })),
  };
});

function renderScan() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ScanAddPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("API-first server-only intake image pipeline", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:full-frame");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    vi.spyOn(api, "getContainers").mockResolvedValue([]);
    vi.spyOn(api, "getBillingStatus").mockResolvedValue({} as never);
    vi.spyOn(api, "getCredentials").mockResolvedValue([]);
    vi.spyOn(api, "identifyImages").mockResolvedValue({
      job_id: "j1",
      provider_used: "mock",
      warning: null,
      recommended_shape_hint: "coin",
      required_fields: [],
      validation_warnings: [],
      duplicate_match: null,
      candidate: {
        title: "1921 Morgan Silver Dollar",
        category: "COIN",
        grading_service: "NONE",
      } as never,
    });
  });

  it("returns universal cleanCutout + shapeHint for every category and disables on manual crop", () => {
    expect(gradedSlabUploadOptions("COIN", "NONE", "OBVERSE", true)).toEqual({
      autoCrop: true,
      removeBackground: true,
      cleanCutout: true,
      shapeHint: "coin",
    });
    expect(gradedSlabUploadOptions("BAR", "NONE", "REVERSE", true)).toEqual({
      autoCrop: true,
      removeBackground: true,
      cleanCutout: true,
      shapeHint: "bar",
    });
    expect(gradedSlabUploadOptions("COIN", "PCGS", "OBVERSE", true)).toEqual({
      autoCrop: true,
      removeBackground: true,
      cleanCutout: true,
      shapeHint: "coin",
    });
    expect(gradedSlabUploadOptions("SLAB", "NGC", "OBVERSE", true, { grade: "PF69" })).toEqual({
      autoCrop: true,
      removeBackground: true,
      cleanCutout: true,
      shapeHint: "slab",
    });
    expect(gradedSlabUploadOptions("PAPER", "PMG", "OBVERSE", true)).toEqual({
      autoCrop: true,
      removeBackground: true,
      cleanCutout: true,
      shapeHint: "note",
    });
    expect(gradedSlabUploadOptions("CARD", "PSA", "OBVERSE", false)).toEqual({
      autoCrop: false,
      removeBackground: false,
      cleanCutout: false,
      shapeHint: "rect",
    });
  });

  it("runs canonical 3-step save: createItem(auto_appraise=false) -> OBVERSE -> REVERSE -> appraiseItem", async () => {
    const order: string[] = [];
    vi.spyOn(api, "createItem").mockImplementation(async (payload) => {
      order.push(`create:${String(payload.auto_appraise)}`);
      return { id: "item-123" } as never;
    });
    vi.spyOn(api, "uploadPhoto").mockImplementation(async (_id, _f, label, _p, opts) => {
      order.push(`upload:${label}:cut=${String(opts?.cleanCutout)}:hint=${String(opts?.shapeHint)}`);
      return { id: `p-${label}` } as never;
    });
    vi.spyOn(api, "appraiseItem").mockImplementation(async () => {
      order.push("appraise");
      return { id: "job-999", status: "PENDING" } as never;
    });

    renderScan();
    const input = document.getElementById("scan-upload-input") as HTMLInputElement;
    const rev = new File(["r"], "back.jpg", { type: "image/jpeg" });
    const obv = new File(["o"], "front.jpg", { type: "image/jpeg" });
    fireEvent.change(input, { target: { files: [obv, rev] } });

    await waitFor(() => expect(api.identifyImages).toHaveBeenCalled());
    const saveBtn = await screen.findByRole("button", { name: /Save Item to Vault/i });
    fireEvent.click(saveBtn);

    await waitFor(() => expect(api.appraiseItem).toHaveBeenCalledWith("item-123"));
    expect(order).toEqual([
      "create:false",
      "upload:OBVERSE:cut=true:hint=coin",
      "upload:REVERSE:cut=true:hint=coin",
      "appraise",
    ]);
  });

  it("defers appraiseItem if a photo upload fails", async () => {
    vi.spyOn(api, "createItem").mockResolvedValue({ id: "item-fail" } as never);
    vi.spyOn(api, "uploadPhoto").mockRejectedValueOnce(new Error("upload boom"));
    const appraiseSpy = vi.spyOn(api, "appraiseItem").mockResolvedValue({ id: "j" } as never);

    renderScan();
    const input = document.getElementById("scan-upload-input") as HTMLInputElement;
    fireEvent.change(input, {
      target: {
        files: [
          new File(["o"], "front.jpg", { type: "image/jpeg" }),
          new File(["r"], "back.jpg", { type: "image/jpeg" }),
        ],
      },
    });
    await waitFor(() => expect(api.identifyImages).toHaveBeenCalled());
    fireEvent.click(await screen.findByRole("button", { name: /Save Item to Vault/i }));

    expect(await screen.findByText(/upload boom/i)).toBeInTheDocument();
    expect(appraiseSpy).not.toHaveBeenCalled();
  });
});
