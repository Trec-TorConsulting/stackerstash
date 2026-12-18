import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import * as autoCrop from "../lib/autoCrop";
import * as cameraMetrics from "../lib/cameraMetrics";
import * as imageUtils from "../lib/imageUtils";
import * as offlineCache from "../lib/offlineCache";
import { ScanAddPage } from "../pages/ScanAddPage";

vi.mock("react-easy-crop", () => ({
  default: () => <div>CropperStub</div>,
}));

const WS: apiModule.UserWorkspace = {
  id: "ws-1",
  name: "Vault",
  slug: "vault",
  default_currency: "USD",
  role: "OWNER",
};

const jpg = (name: string, size?: number) => {
  const f = new File(["x"], name, { type: "image/jpeg" });
  if (size) Object.defineProperty(f, "size", { value: size });
  return f;
};

function renderScan(withToasts = false) {
  const page = (
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/scan"]}>
        <Routes>
          <Route path="/scan" element={<ScanAddPage activeWorkspace={WS} />} />
          <Route path="/collection" element={<div>Collection Dest</div>} />
          <Route path="/items/:id" element={<div>Item Dest</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  return render(withToasts ? <ToastProvider>{page}</ToastProvider> : page);
}
const uploadInput = (c: HTMLElement) => c.querySelector('input[type="file"][multiple]') as HTMLInputElement;
const upload = (c: HTMLElement, files: File[]) => fireEvent.change(uploadInput(c), { target: { files } });

beforeEach(() => {
  vi.spyOn(URL, "createObjectURL").mockImplementation((b) => `blob:${(b as File).name || "p"}`);
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  vi.spyOn(cameraMetrics, "evaluateImageFileGlare").mockResolvedValue({ hasGlare: false, glareRatio: 0 });
  vi.spyOn(autoCrop, "isAutoCropSupported").mockReturnValue(false);
  vi.spyOn(imageUtils, "normalizeImageFileForUpload").mockImplementation(async (f) => f);
  vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
  vi.spyOn(offlineCache, "saveScanDraft").mockResolvedValue(undefined);
  vi.spyOn(offlineCache, "loadScanDraft").mockResolvedValue(null);
  vi.spyOn(offlineCache, "clearScanDraft").mockResolvedValue(undefined);
  vi.spyOn(apiModule.api, "identifyImages").mockResolvedValue({
    provider_used: "gemini",
    quota_deferred: false,
    verification_status: "VERIFIED",
    verification_warnings: [],
    candidate: { title: "Found", category: "BAR", ai_confidence: 0.9 },
  } as unknown as apiModule.VisionIdentifyResponse);
});
afterEach(() => {
  vi.restoreAllMocks();
});

describe("ScanAddPage ingest guards", () => {
  it("skips oversized images with a message, still ingesting the rest", async () => {
    const { container } = renderScan();
    upload(container, [jpg("big.jpg", 11 * 1024 * 1024)]);
    expect(await screen.findByText("1 image(s) exceeded the 10 MB upload limit and were skipped.")).toBeInTheDocument();
    upload(container, [jpg("big2.jpg", 12 * 1024 * 1024), jpg("ok.jpg")]);
    await waitFor(() => expect(screen.getByLabelText(/Remove .* photo/i)).toBeInTheDocument());
  });

  it("ignores late HEIC conversions after unmount", async () => {
    let resolve!: (v: { file: File; converted: boolean }) => void;
    vi.spyOn(imageUtils, "convertHeicToJpegResult").mockImplementation(
      () => new Promise<never>((r) => { resolve = r as (v: unknown) => void; }),
    );
    const { container, unmount } = renderScan();
    upload(container, [new File(["h"], "p.heic", { type: "image/heic" })]);
    await waitFor(() => expect(imageUtils.convertHeicToJpegResult).toHaveBeenCalled());
    unmount();
    await act(async () => resolve({ file: jpg("p.jpg"), converted: true }));
    expect(apiModule.api.identifyImages).not.toHaveBeenCalled();
  });

  it("discards identification results that arrive after unmount", async () => {
    let resolve!: (v: unknown) => void;
    vi.spyOn(apiModule.api, "identifyImages").mockImplementation(
      () => new Promise<never>((r) => { resolve = r as (v: unknown) => void; }),
    );
    const { container, unmount } = renderScan();
    upload(container, [jpg("a.jpg"), jpg("b.jpg")]);
    await waitFor(() => expect(apiModule.api.identifyImages).toHaveBeenCalled());
    unmount();
    await act(async () => resolve({ provider_used: "x", candidate: { title: "late" }, verification_status: "VERIFIED" }));
  });
});

describe("ScanAddPage drafts and unload protection", () => {
  it("autosaves the draft and warns before unloading with unsaved photos", async () => {
    const { container } = renderScan();
    upload(container, [jpg("a.jpg")]);
    await waitFor(() => expect(offlineCache.saveScanDraft).toHaveBeenCalled(), { timeout: 3000 });
    const ev = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(true);
  });
});

describe("ScanAddPage dealer want-list matches", () => {
  it("toasts each customer want-list match returned when an item is created", async () => {
    vi.spyOn(apiModule.api, "createItem").mockResolvedValue({
      id: "new-1",
      title: "1921-D Morgan Dollar",
      want_list_matches: [
        {
          want_list_id: "w1",
          customer_id: "c1",
          customer_name: "Morgan Mike",
          customer_phone: "",
          customer_email: "",
          max_price: null,
          within_budget: true,
          item_id: "new-1",
          item_title: "1921-D Morgan Dollar",
          notes: "",
        },
      ],
    } as never);
    vi.spyOn(apiModule.api, "uploadPhoto").mockResolvedValue({} as never);
    const { container } = renderScan(true);
    upload(container, [jpg("front.jpg"), jpg("back.jpg")]);
    await waitFor(() => expect(screen.getAllByLabelText(/Remove .* photo/i)).toHaveLength(2));
    fireEvent.submit(document.querySelector("form")!);
    expect(await screen.findByText('Want-list match: "1921-D Morgan Dollar" fits Morgan Mike.')).toBeInTheDocument();
  });
});

describe("ScanAddPage save re-entrancy and batch retry", () => {
  async function stageBoth(container: HTMLElement) {
    upload(container, [jpg("front.jpg"), jpg("back.jpg")]);
    await waitFor(() => expect(screen.getAllByLabelText(/Remove .* photo/i)).toHaveLength(2));
  }

  it("ignores a second submit while the first save is in flight", async () => {
    let finish!: (v: unknown) => void;
    const create = vi
      .spyOn(apiModule.api, "createItem")
      .mockImplementation(() => new Promise<never>((r) => { finish = r as (v: unknown) => void; }));
    vi.spyOn(apiModule.api, "uploadPhoto").mockResolvedValue({} as never);
    const { container } = renderScan();
    await stageBoth(container);
    const form = document.querySelector("form")!;
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    expect(create).toHaveBeenCalledTimes(1);
    await act(async () => finish({ id: "new-1", title: "T" }));
    expect(await screen.findByText("Item Dest")).toBeInTheDocument();
  });

  it("ignores a second batch run while one is active, and resumes without re-uploading photos", async () => {
    const create = vi.spyOn(apiModule.api, "createItem");
    const uploads = vi
      .spyOn(apiModule.api, "uploadPhoto")
      .mockResolvedValueOnce({} as never)
      .mockRejectedValueOnce(new Error("upload failed"))
      .mockResolvedValue({} as never);
    let finishFirst!: (v: unknown) => void;
    create.mockImplementationOnce(() => new Promise<never>((r) => { finishFirst = r as (v: unknown) => void; }));
    create.mockResolvedValue({ id: "b-2", title: "B" } as never);

    const { container } = renderScan();
    upload(container, [jpg("1.jpg"), jpg("2.jpg"), jpg("3.jpg"), jpg("4.jpg")]);
    const catalog = await screen.findByRole("button", { name: /Catalog All/i });
    act(() => {
      fireEvent.click(catalog);
      fireEvent.click(catalog);
    });
    await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
    await act(async () => finishFirst({ id: "b-1", title: "A" }));
    expect(await screen.findByText("upload failed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Catalog All/i }));
    expect(await screen.findByText("Collection Dest")).toBeInTheDocument();
    // first pair's front photo was already uploaded and is not re-sent
    expect(create).toHaveBeenCalledTimes(2);
    expect(uploads.mock.calls.length).toBe(5);
  });
});

describe("ScanAddPage photo editor", () => {
  it("closes the editor via Escape", async () => {
    const { container } = renderScan();
    upload(container, [jpg("front.jpg"), jpg("back.jpg")]);
    fireEvent.click(await screen.findByRole("button", { name: "Crop or rotate OBVERSE photo" }));
    expect(screen.getByRole("dialog", { name: "Edit Draft Photo" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit Draft Photo" })).toBeNull());
  });
});

describe("ScanAddPage KISS workflow controls", () => {
  it("opens manual entry and toggles More Details & Reference Specs", () => {
    renderScan();
    fireEvent.click(screen.getByRole("button", { name: /Enter details manually →/i }));
    expect(screen.getByLabelText(/Title \*/i)).toBeInTheDocument();
    expect(screen.queryByTestId("taxonomy-path-input")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /More Details & Reference Specs/i }));
    expect(screen.getByTestId("taxonomy-path-input")).toBeInTheDocument();
  });

  it("swaps Front & Back photos and clears all staged photos", async () => {
    const { container } = renderScan();
    upload(container, [jpg("front.jpg"), jpg("back.jpg")]);
    const swapBtn = await screen.findByRole("button", { name: /Swap Front & Back/i });
    fireEvent.click(swapBtn);

    const selects = screen.getAllByRole("combobox", { name: /Photo \d+ side/i }) as HTMLSelectElement[];
    expect(selects[0].value).toBe("OBVERSE");
    expect(selects[1].value).toBe("REVERSE");

    fireEvent.click(screen.getByRole("button", { name: /Clear/i }));
    expect(screen.queryByRole("button", { name: /Swap Front & Back/i })).toBeNull();
    expect(screen.getByRole("button", { name: /Enter details manually/i })).toBeInTheDocument();
  });
});
