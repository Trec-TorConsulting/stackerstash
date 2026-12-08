import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CameraScanButton, detectBarcodeFromVideo } from "../components/pos/CameraScanButton";
import { LabelStudio } from "../components/pos/LabelStudio";
import { PosRegister } from "../components/pos/PosRegister";
import { StaffGate } from "../components/pos/StaffGate";
import { newClientTxId, printHtml, useOnline } from "../components/pos/posUi";
import { ToastProvider } from "../components/ToastProvider";
import { ApiError } from "../lib/api";
import { posApi, type PosCatalogItem, type PosSettings } from "../lib/posApi";
import { listQueuedSales, resetPosOfflineForTests, cachePosCatalog, loadPosCatalog } from "../lib/posOffline";
import type { StateTaxRule } from "../lib/posTax";

const SETTINGS: PosSettings = {
  cost_cipher: "BLACKHORSE",
  default_state_code: "TX",
  local_tax_rate: "8.25",
  card_surcharge_pct: "3",
  receipt_footer: "Thanks",
  shop_name: "Coin Shop",
  tax_rule_overrides: {},
};
const RULES: StateTaxRule[] = [
  {
    state_code: "TX",
    state_name: "Texas",
    is_fully_exempt: false,
    min_threshold_usd: "0",
    applies_to_bullion: false,
    applies_to_numismatics: true,
    applies_to_currency: false,
  },
  {
    state_code: "OR",
    is_fully_exempt: true,
    min_threshold_usd: "0",
    applies_to_bullion: false,
    applies_to_numismatics: false,
    applies_to_currency: false,
  },
];
const item = (id: string, extra: Partial<PosCatalogItem> = {}): PosCatalogItem => ({
  id,
  sku: `SKU-${id}`,
  title: `Coin ${id}`,
  category: "COIN",
  metal_type: "SILVER",
  tax_class: "NUMISMATIC",
  grading_service: "PCGS",
  grade: "MS63",
  cert_number: `CERT${id}`,
  serial_number: `SER${id}`,
  quantity: 1,
  status: "IN_VAULT",
  ownership_type: "OWNED",
  price: "100.00",
  hold_until: null,
  cost_code: "BCK",
  ...extra,
});

const CATALOG = [item("1"), item("2", { quantity: 3, price: "50.00" }), item("3", { hold_until: "2999-01-01T00:00:00Z" })];

function renderRegister(over: Partial<React.ComponentProps<typeof PosRegister>> = {}) {
  const props = {
    workspaceId: "ws",
    online: true,
    settings: SETTINGS,
    rules: RULES,
    catalog: CATALOG,
    session: { staffId: "s1", displayName: "Sam", role: "STAFF", token: "tok", signedInAt: "x" },
    onQueueChanged: vi.fn(),
    onCatalogChanged: vi.fn(),
    ...over,
  };
  render(
    <ToastProvider>
      <PosRegister {...props} />
    </ToastProvider>
  );
  return props;
}

const scan = async (code: string) => {
  fireEvent.change(screen.getByLabelText("Scan SKU, QR or barcode"), { target: { value: code } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
};

const readBlob = (b: Blob) =>
  new Promise<string>((resolve) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.readAsText(b);
  });

let created: string[] = [];
beforeEach(() => {
  resetPosOfflineForTests();
  created = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(() => Promise.resolve());
  vi.stubGlobal("URL", {
    ...URL,
    createObjectURL: vi.fn(() => {
      created.push("url");
      return "blob:x";
    }),
    revokeObjectURL: vi.fn(),
  });
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PosRegister", () => {
  it("scans to cart, applies tax + trade-in, splits tender, and syncs online", async () => {
    const sync = vi.spyOn(posApi, "syncTransactions").mockResolvedValue({
      results: [
        {
          client_tx_id: "x",
          status: "CREATED",
          transaction_id: "srv-1",
          transaction_status: "COMPLETED",
          flags: [],
          conflicts: [],
          detail: "",
        },
      ],
    });
    // The server result must echo the queued id; patch after we see the call.
    sync.mockImplementation(async (txs) => ({
      results: txs.map((t) => ({
        client_tx_id: t.client_tx_id,
        status: "CREATED" as const,
        transaction_id: "srv-1",
        transaction_status: "COMPLETED",
        flags: [],
        conflicts: [],
        detail: "",
      })),
    }));
    const props = renderRegister();
    await scan("sku-1");
    expect(await screen.findByText("Coin 1")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Trade-in credit"), { target: { value: "20" } });
    // 100 - 20 = 80 taxable at 8.25% = 6.60
    await waitFor(() => expect(screen.getByText("$6.60")).toBeInTheDocument());

    // Card split: $40 cash + remainder on card (surcharge 3% on the card portion).
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.change(screen.getByLabelText("CASH amount"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "+ Card" }));
    expect(screen.getByLabelText("CARD amount")).toHaveValue("46.60");
    expect(screen.getByText(/Card charged/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));

    await waitFor(() => expect(screen.getByRole("dialog", { name: "Sale complete" })).toBeInTheDocument());
    await waitFor(() => expect(sync).toHaveBeenCalledTimes(1));
    const sent = sync.mock.calls[0][0][0];
    expect(sent).toMatchObject({
      staff_token: "tok",
      state_code: "TX",
      trade_in_credit: "20.00",
      tax_amount: "6.60",
      surcharge_amount: "1.40",
      offline: false,
    });
    expect(sent.tenders).toEqual([
      { method: "CASH", amount: "40.00" },
      { method: "CARD", amount: "46.60" },
    ]);
    expect((await listQueuedSales("ws"))[0].status).toBe("SYNCED");
    expect(props.onCatalogChanged).toHaveBeenCalled();
    expect(await screen.findByText(/Sync complete: 1 synced/)).toBeInTheDocument();

    // Receipt print + server PDF download.
    const open = vi.fn(() => ({ document: { write: vi.fn(), close: vi.fn() }, focus: vi.fn(), print: vi.fn() }));
    vi.stubGlobal("open", open);
    fireEvent.click(screen.getByRole("button", { name: "Print receipt" }));
    expect(open).toHaveBeenCalled();
    vi.spyOn(posApi, "receiptPdf").mockResolvedValue(new Blob(["pdf"]));
    fireEvent.click(screen.getByRole("button", { name: "PDF" }));
    await waitFor(() => expect(created).toContain("url"));
    fireEvent.click(screen.getByRole("button", { name: "New sale" }));
    expect(screen.queryByRole("dialog", { name: "Sale complete" })).toBeNull();
  });

  it("queues sales durably while offline (offline sale + reconnect sync)", async () => {
    const sync = vi.spyOn(posApi, "syncTransactions");
    renderRegister({ online: false, session: null });
    expect(screen.getByText("Offline mode")).toBeInTheDocument();
    await scan("CERT2"); // offline catalog resolves by cert number
    await screen.findByText("Coin 2");
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText(/Offline: sale saved on this device/)).toBeInTheDocument();
    expect(sync).not.toHaveBeenCalled();
    const queued = await listQueuedSales("ws");
    expect(queued).toHaveLength(1);
    expect(queued[0]).toMatchObject({ status: "PENDING", payload: { offline: true, total: "54.13" } });
    expect(screen.getByRole("button", { name: /Sync now/ })).toBeDisabled();
  });

  it("validates cart, tenders and trade-in; handles holds, stock and unknown codes", async () => {
    renderRegister({ online: false });
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText("Add at least one item to the cart.")).toBeInTheDocument();

    await scan("   ");
    await scan("SER3"); // police-hold item
    expect(await screen.findByText(/under a police hold/)).toBeInTheDocument();
    await scan("nope");
    expect(await screen.findByText(/in the offline catalog/)).toBeInTheDocument();

    await scan("SKU-1");
    await screen.findByText("Coin 1");
    await scan("SKU-1"); // only one in stock
    expect(await screen.findByText(/Only 1 of "Coin 1" in stock/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText(/Tenders must add up to/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Trade-in credit"), { target: { value: "500" } });
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText(/Trade-in credit cannot exceed/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Trade-in credit"), { target: { value: "bad" } });

    // Price override is flagged; quantity clamps to stock.
    fireEvent.change(screen.getByLabelText("Price for Coin 1"), { target: { value: "90" } });
    expect(screen.getByText(/override from \$100.00/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Quantity for Coin 1"), { target: { value: "9" } });
    expect(screen.getByLabelText("Quantity for Coin 1")).toHaveValue(1);
    fireEvent.change(screen.getByLabelText("Quantity for Coin 1"), { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Remove Coin 1" }));
    expect(screen.getByText("Scan an item to begin a sale.")).toBeInTheDocument();
  });

  it("increments quantity for repeated scans and shows flags on queued sales", async () => {
    vi.spyOn(posApi, "syncTransactions").mockImplementation(async (txs) => ({
      results: txs.map((t) => ({
        client_tx_id: t.client_tx_id,
        status: "CONFLICT" as const,
        transaction_id: "srv",
        transaction_status: "NEEDS_REVIEW",
        flags: ["DOUBLE_SELL"],
        conflicts: [],
        detail: "Sold elsewhere",
      })),
    }));
    renderRegister();
    await scan("SKU-2");
    await scan("SKU-2");
    await waitFor(() => expect(screen.getByLabelText("Quantity for Coin 2")).toHaveValue(2));
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText("DOUBLE_SELL")).toBeInTheDocument();
    const open = vi.fn(() => ({ document: { write: vi.fn(), close: vi.fn() }, focus: vi.fn(), print: vi.fn() }));
    vi.stubGlobal("open", open);
    fireEvent.click(screen.getByRole("button", { name: /^Receipt$/ }));
    expect(open).toHaveBeenCalled();
    expect(await screen.findByText(/need manager review/)).toBeInTheDocument();
  });

  it("adds misc lines, switches state/resale, edits and removes tenders", async () => {
    renderRegister({ online: false });
    fireEvent.click(screen.getByRole("button", { name: "Add misc" }));
    expect(await screen.findByText(/Enter a description/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Misc description"), { target: { value: "Supplies" } });
    fireEvent.change(screen.getByLabelText("Misc price"), { target: { value: "12.5" } });
    fireEvent.change(screen.getByLabelText("Misc tax class"), { target: { value: "BULLION" } });
    fireEvent.click(screen.getByRole("button", { name: "Add misc" }));
    expect(await screen.findByText("Supplies")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Sale state"), { target: { value: "OR" } });
    expect(screen.getByText(/no state sales tax/)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Resale certificate/));
    fireEvent.click(screen.getByRole("button", { name: "+ Check" }));
    fireEvent.change(screen.getByLabelText("Tender method"), { target: { value: "ZELLE" } });
    expect(screen.getByLabelText("ZELLE amount")).toHaveValue("12.50");
    fireEvent.click(screen.getByRole("button", { name: "Remove ZELLE tender" }));
    expect(screen.queryByLabelText("ZELLE amount")).toBeNull();
  });

  it("looks up unknown codes on the server when online and reports failures", async () => {
    const lookup = vi.spyOn(posApi, "lookup");
    lookup.mockResolvedValueOnce([item("9", { sku: "SKU-9", title: "Remote coin" })]);
    lookup.mockResolvedValueOnce([]);
    lookup.mockRejectedValueOnce(new Error("lookup down"));
    renderRegister();
    await scan("remote");
    expect(await screen.findByText("Remote coin")).toBeInTheDocument();
    await scan("none");
    expect(await screen.findByText(/No sellable item matches "none"/)).toBeInTheDocument();
    await scan("boom");
    expect(await screen.findByText("lookup down")).toBeInTheDocument();
  });

  it("shows conflict/held outcomes and supports owner override retry", async () => {
    const calls: string[] = [];
    vi.spyOn(posApi, "syncTransactions").mockImplementation(async (txs, reason) => {
      calls.push(reason ?? "");
      return {
        results: txs.map((t) => ({
          client_tx_id: t.client_tx_id,
          status: reason ? ("CREATED" as const) : ("HELD" as const),
          transaction_id: reason ? "srv" : null,
          transaction_status: "",
          flags: reason ? [] : ["POLICE_HOLD"],
          conflicts: [],
          detail: reason ? "" : "Held until 2999",
        })),
      };
    });
    renderRegister();
    await scan("SKU-1");
    await screen.findByText("Coin 1");
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText(/1 blocked by a police hold/)).toBeInTheDocument();
    expect(await screen.findByText("Held until 2999")).toBeInTheDocument();
    const retry = screen.getByRole("button", { name: "Retry with override" });
    expect(retry).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Owner override reason"), { target: { value: "Manager approved" } });
    fireEvent.click(retry);
    await waitFor(() => expect(calls).toEqual(["", "Manager approved"]));
  });

  it("includes rejected sales in the sync-complete toast", async () => {
    vi.spyOn(posApi, "syncTransactions").mockImplementation(async (txs) => ({
      results: txs.map((t) => ({
        client_tx_id: t.client_tx_id,
        status: "REJECTED" as const,
        transaction_id: null,
        transaction_status: "",
        flags: [],
        conflicts: [],
        detail: "policy",
      })),
    }));
    renderRegister();
    await scan("SKU-1");
    await screen.findByText("Coin 1");
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText(/Sync complete:.*1 rejected/)).toBeInTheDocument();
  });

  it("reports offline and server errors from a manual sync", async () => {
    const sync = vi.spyOn(posApi, "syncTransactions");
    sync.mockRejectedValueOnce(new TypeError("network"));
    renderRegister();
    await scan("SKU-2");
    await screen.findByText("Coin 2");
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    expect(await screen.findByText(/Still offline/)).toBeInTheDocument();
    sync.mockRejectedValueOnce(new ApiError("Server said no", { status: 500 }));
    fireEvent.click(screen.getByRole("button", { name: /Sync now/ }));
    expect(await screen.findByText("Server said no")).toBeInTheDocument();
  });

  it("warns when pop-ups block the receipt and when the PDF download fails", async () => {
    vi.spyOn(posApi, "syncTransactions").mockImplementation(async (txs) => ({
      results: txs.map((t) => ({
        client_tx_id: t.client_tx_id,
        status: "CREATED" as const,
        transaction_id: "srv",
        transaction_status: "",
        flags: [],
        conflicts: [],
        detail: "",
      })),
    }));
    renderRegister();
    await scan("SKU-2");
    await screen.findByText("Coin 2");
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    await screen.findByRole("dialog", { name: "Sale complete" });
    vi.stubGlobal("open", vi.fn(() => null));
    fireEvent.click(screen.getByRole("button", { name: "Print receipt" }));
    expect(await screen.findByText(/Allow pop-ups to print the receipt/)).toBeInTheDocument();
    vi.spyOn(posApi, "receiptPdf").mockRejectedValue(new Error("pdf failed"));
    fireEvent.click(screen.getByRole("button", { name: "PDF" }));
    expect(await screen.findByText("pdf failed")).toBeInTheDocument();
  });

  it("adds items scanned with the camera button", async () => {
    const detect = vi.fn().mockResolvedValue([{ rawValue: "SKU-1" }]);
    vi.stubGlobal(
      "BarcodeDetector",
      class {
        detect = detect;
      }
    );
    const stop = vi.fn();
    vi.stubGlobal("navigator", {
      ...navigator,
      onLine: true,
      mediaDevices: { getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }) },
    });
    renderRegister();
    fireEvent.click(screen.getByRole("button", { name: /Scan with camera/ }));
    expect(await screen.findByText("Coin 1", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(stop).toHaveBeenCalled();
  });
});

describe("detectBarcodeFromVideo", () => {
  it("returns null without a video element or when detection fails", async () => {
    const detect = vi.fn();
    expect(await detectBarcodeFromVideo(null, { detect })).toBeNull();
    expect(detect).not.toHaveBeenCalled();
    detect.mockRejectedValueOnce(new Error("transient"));
    const video = document.createElement("video");
    expect(await detectBarcodeFromVideo(video, { detect })).toBeNull();
    detect.mockResolvedValueOnce([{ rawValue: "SKU-1" }]);
    expect(await detectBarcodeFromVideo(video, { detect })).toBe("SKU-1");
  });
});

describe("CameraScanButton", () => {
  it("renders nothing without BarcodeDetector support", () => {
    const { container } = render(<CameraScanButton onCode={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("reports camera failures and tolerates detection errors / early unmount", async () => {
    const detect = vi.fn().mockRejectedValue(new Error("transient"));
    vi.stubGlobal(
      "BarcodeDetector",
      class {
        detect = detect;
      }
    );
    const getUserMedia = vi.fn().mockRejectedValueOnce(new Error("denied"));
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });
    const { unmount } = render(<CameraScanButton onCode={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /Scan with camera/ }));
    expect(await screen.findByText(/Camera unavailable/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Stop camera/ })); // closes

    const stop = vi.fn();
    getUserMedia.mockResolvedValueOnce({ getTracks: () => [{ stop }] });
    fireEvent.click(screen.getByRole("button", { name: /Scan with camera/ }));
    await waitFor(() => expect(detect).toHaveBeenCalled(), { timeout: 3000 });
    unmount();
    expect(stop).toHaveBeenCalled();

    // Stream arrives after the user already stopped scanning.
    let resolve!: (s: unknown) => void;
    getUserMedia.mockReturnValueOnce(new Promise((r) => (resolve = r)));
    const second = render(<CameraScanButton onCode={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /Scan with camera/ }));
    second.unmount();
    const lateStop = vi.fn();
    resolve({ getTracks: () => [{ stop: lateStop }] });
    await waitFor(() => expect(lateStop).toHaveBeenCalled());
  });

  it("ignores detection ticks after the preview video unmounts", async () => {
    vi.useFakeTimers();
    const detect = vi.fn().mockResolvedValue([{ rawValue: "SKU-9" }]);
    vi.stubGlobal(
      "BarcodeDetector",
      class {
        detect = detect;
      },
    );
    let resolveMedia!: (s: MediaStream) => void;
    const getUserMedia = vi.fn(
      () =>
        new Promise<MediaStream>((resolve) => {
          resolveMedia = resolve;
        }),
    );
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });
    const onCode = vi.fn();
    render(<CameraScanButton onCode={onCode} />);
    fireEvent.click(screen.getByRole("button", { name: /Scan with camera/ }));
    fireEvent.click(screen.getByRole("button", { name: /Stop camera/ }));
    resolveMedia({ getTracks: () => [{ stop: vi.fn() }] } as unknown as MediaStream);
    await vi.advanceTimersByTimeAsync(600);
    expect(detect).not.toHaveBeenCalled();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });
});

describe("StaffGate", () => {
  const staff = [
    { id: "s1", display_name: "Sam", role: "STAFF", is_active: true },
    { id: "s2", display_name: "Mia", role: "MANAGER", is_active: true },
  ];
  const cached = { staffId: "s1", displayName: "Sam", role: "STAFF", token: "old", signedInAt: "x" };

  it("verifies the PIN and signs in", async () => {
    const onSignedIn = vi.fn();
    vi.spyOn(posApi, "verifyPin").mockResolvedValue({ staff_id: "s2", display_name: "Mia", role: "MANAGER", staff_token: "t" });
    render(<StaffGate staff={staff} online cachedSession={null} onSignedIn={onSignedIn} />);
    expect(screen.getByRole("option", { name: "Mia (Manager)" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Staff member"), { target: { value: "s2" } });
    fireEvent.change(screen.getByLabelText("PIN"), { target: { value: "12a" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("PIN must be 4 to 6 digits.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("PIN"), { target: { value: "1234" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() =>
      expect(onSignedIn).toHaveBeenCalledWith({ staffId: "s2", displayName: "Mia", role: "MANAGER", token: "t" })
    );
  });

  it("maps wrong-PIN, lockout and generic failures", async () => {
    const verify = vi.spyOn(posApi, "verifyPin");
    render(<StaffGate staff={staff} online cachedSession={null} onSignedIn={vi.fn()} />);
    const submit = async (pin: string) => {
      fireEvent.change(screen.getByLabelText("PIN"), { target: { value: pin } });
      fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    };
    verify.mockRejectedValueOnce(new ApiError("bad", { status: 401 }));
    await submit("1111");
    expect(await screen.findByText("Wrong PIN.")).toBeInTheDocument();
    verify.mockRejectedValueOnce(new ApiError("locked", { status: 423 }));
    await submit("1111");
    expect(await screen.findByText(/locked after repeated wrong PINs/)).toBeInTheDocument();
    verify.mockRejectedValueOnce(new Error("boom"));
    await submit("1111");
    expect(await screen.findByText("boom")).toBeInTheDocument();
    verify.mockRejectedValueOnce("weird");
    await submit("1111");
    expect(await screen.findByText("Unable to verify PIN.")).toBeInTheDocument();
  });

  it("offers resuming the cached session while offline", () => {
    const onSignedIn = vi.fn();
    render(<StaffGate staff={[]} online={false} cachedSession={cached} onSignedIn={onSignedIn} />);
    expect(screen.getByRole("button", { name: "Sign in" })).toBeDisabled();
    expect(screen.getByText(/Offline: sign in again/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Resume as Sam" }));
    expect(onSignedIn).toHaveBeenCalledWith(cached);
  });
});

describe("LabelStudio", () => {
  const catalog = [item("1"), item("2", { cost_code: undefined, cert_number: "" })];

  it("filters, selects, and downloads ZPL / PDF / print with cost cipher", async () => {
    const blobs: Blob[] = [];
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn((b: Blob) => (blobs.push(b), "blob:z")),
      revokeObjectURL: vi.fn(),
    });
    const render$ = vi.spyOn(posApi, "renderLabels").mockResolvedValue(new Blob(["%PDF"]));
    render(
      <ToastProvider>
        <LabelStudio online settings={SETTINGS} catalog={catalog} />
      </ToastProvider>
    );
    fireEvent.click(screen.getByRole("button", { name: "Download ZPL (Zebra)" }));
    expect(await screen.findByText("Select at least one item.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Browser print/ }));
    fireEvent.click(screen.getByRole("button", { name: /Download PDF/ }));

    expect(screen.getByText("BCK", { selector: "code" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filter label items"), { target: { value: "coin 1" } });
    expect(screen.queryByLabelText("Select Coin 2")).toBeNull();
    fireEvent.change(screen.getByLabelText("Filter label items"), { target: { value: "" } });
    fireEvent.click(screen.getByLabelText("Select Coin 1"));
    fireEvent.click(screen.getByLabelText("Select Coin 2"));
    fireEvent.click(screen.getByLabelText("Select Coin 2")); // deselect again
    fireEvent.change(screen.getByLabelText("Asking price for Coin 1"), { target: { value: "125" } });
    fireEvent.change(screen.getByLabelText("Copies for Coin 1"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Copies for Coin 1"), { target: { value: "500" } });
    fireEvent.change(screen.getByLabelText("Copies for Coin 1"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Copies for Coin 1"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Label size"), { target: { value: "TRAY" } });

    fireEvent.click(screen.getByRole("button", { name: "Download ZPL (Zebra)" }));
    expect(await screen.findByText(/ZPL for 2 label\(s\) downloaded/)).toBeInTheDocument();
    const zpl = await readBlob(blobs[0]);
    expect(zpl).toContain("^FDQA,SKU-1^FS");
    expect(zpl).toContain("BCK");
    expect(zpl).toContain("$125.00");
    expect(zpl).not.toContain("145.00"); // cost is only ever shown as cipher

    fireEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    await waitFor(() =>
      expect(render$).toHaveBeenCalledWith({
        items: [{ item_id: "1", asking_price: "125", copies: 2 }],
        size: "TRAY",
        format: "PDF",
        include_cost: true,
      })
    );

    fireEvent.click(screen.getByLabelText("Print cost cipher"));
    expect(screen.queryByText("BCK", { selector: "code" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Download ZPL (Zebra)" }));
    await waitFor(() => expect(blobs.length).toBeGreaterThan(2));

    const open = vi.fn(() => ({ document: { write: vi.fn(), close: vi.fn() }, focus: vi.fn(), print: vi.fn() }));
    vi.stubGlobal("open", open);
    fireEvent.click(screen.getByRole("button", { name: /Browser print/ }));
    expect(open).toHaveBeenCalled();
    vi.stubGlobal("open", vi.fn(() => null));
    fireEvent.click(screen.getByRole("button", { name: /Browser print/ }));
    expect(await screen.findByText(/Allow pop-ups to print labels/)).toBeInTheDocument();
  });

  it("handles PDF failures, offline mode, an invalid cipher and an empty catalog", async () => {
    vi.spyOn(posApi, "renderLabels").mockRejectedValue(new Error("render failed"));
    const { rerender } = render(
      <ToastProvider>
        <LabelStudio online settings={{ ...SETTINGS, cost_cipher: "bad" }} catalog={catalog} />
      </ToastProvider>
    );
    fireEvent.click(screen.getByLabelText("Select Coin 1"));
    fireEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    expect(await screen.findByText("render failed")).toBeInTheDocument();
    expect(screen.queryByText(/Cipher/)).toBeNull();
    rerender(
      <ToastProvider>
        <LabelStudio online={false} settings={SETTINGS} catalog={[]} />
      </ToastProvider>
    );
    expect(screen.getByText(/PDF needs a connection/)).toBeInTheDocument();
    expect(screen.getByText("No sellable inventory to label.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download PDF/ })).toBeDisabled();
  });
});

describe("posUi helpers", () => {
  it("falls back when crypto.randomUUID is unavailable", () => {
    expect(newClientTxId()).toMatch(/^[0-9a-f-]{36}$/);
    vi.stubGlobal("crypto", {});
    expect(newClientTxId()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  });

  it("prints through a popup and reports blocked popups", () => {
    const w = { document: { write: vi.fn(), close: vi.fn() }, focus: vi.fn(), print: vi.fn() };
    vi.stubGlobal("open", vi.fn(() => w));
    expect(printHtml("<p>x</p>")).toBe(true);
    expect(w.print).toHaveBeenCalled();
    vi.stubGlobal("open", vi.fn(() => null));
    expect(printHtml("<p>x</p>")).toBe(false);
  });

  it("tracks online/offline events", () => {
    function Probe() {
      return <span>{useOnline() ? "online" : "offline"}</span>;
    }
    const { unmount } = render(<Probe />);
    expect(screen.getByText("online")).toBeInTheDocument();
    fireEvent(window, new Event("offline"));
    expect(screen.getByText("offline")).toBeInTheDocument();
    fireEvent(window, new Event("online"));
    expect(screen.getByText("online")).toBeInTheDocument();
    unmount();
  });

  it("keeps the catalog cache helper usable in tests", async () => {
    resetPosOfflineForTests();
    await cachePosCatalog("w", [item("1")]);
    expect((await loadPosCatalog("w"))!.items).toHaveLength(1);
  });
});
