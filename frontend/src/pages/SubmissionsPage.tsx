import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ClipboardList, Nfc, Printer } from "lucide-react";
import { useState } from "react";
import { ApiError, api } from "../lib/api";
import { gradingApi, webNfcSupported, type GradingBatch } from "../lib/gradingApi";
import { useToast } from "../components/ToastProvider";

export function SubmissionsPage() {
  const toast = useToast();
  const qc = useQueryClient();
  const [service, setService] = useState("PCGS");
  const [itemId, setItemId] = useState("");
  const [gradingFee, setGradingFee] = useState("35");
  const [shippingFee, setShippingFee] = useState("15");
  const [returnLine, setReturnLine] = useState<{ batchId: string; lineId: string } | null>(null);
  const [grade, setGrade] = useState("");
  const [cert, setCert] = useState("");
  const [nfcMsg, setNfcMsg] = useState("");

  const batchesQuery = useQuery({ queryKey: ["grading-batches"], queryFn: gradingApi.listBatches });
  const itemsQuery = useQuery({
    queryKey: ["items-for-grading"],
    queryFn: () => api.getItems({ page_size: "100" }),
  });

  const createMut = useMutation({
    mutationFn: () =>
      gradingApi.createBatch({
        service,
        shipping_fee: shippingFee,
        insurance_fee: "0",
        handling_fee: "0",
        lines: [{ item_id: itemId, declared_value: "200", grading_fee: gradingFee }],
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["grading-batches"] });
      toast.success("Submission batch created.");
      setItemId("");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Create failed"),
  });

  const returnMut = useMutation({
    mutationFn: () =>
      gradingApi.returnLine(returnLine!.batchId, returnLine!.lineId, {
        returned_grade: grade,
        returned_cert_number: cert,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["grading-batches"] });
      setReturnLine(null);
      setGrade("");
      setCert("");
      toast.success("Return recorded — fees rolled into cost basis.");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Return failed"),
  });

  async function printPacking(batch: GradingBatch) {
    const blob = await gradingApi.packingList(batch.id);
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
  }

  async function scanNfc() {
    if (!webNfcSupported()) {
      setNfcMsg("Web NFC is not supported in this browser (Chrome Android recommended).");
      return;
    }
    try {
      // @ts-expect-error NDEFReader is experimental
      const reader = new NDEFReader();
      await reader.scan();
      reader.onreading = async (event: { message: { records: Array<{ recordType: string; data?: DataView }> } }) => {
        for (const record of event.message.records) {
          if (record.recordType === "url" && record.data) {
            const bytes = new Uint8Array(record.data.buffer);
            const uri = new TextDecoder().decode(bytes);
            const resolved = await gradingApi.resolveNfc(uri);
            setNfcMsg(`PCGS ${resolved.cert_number} · ${resolved.matches.length} vault match(es)`);
            toast.success(`Resolved cert ${resolved.cert_number}`);
          }
        }
      };
      setNfcMsg("Hold a PCGS Gold Shield near the phone…");
    } catch (err) {
      setNfcMsg(err instanceof Error ? err.message : "NFC scan failed");
    }
  }

  const items = Array.isArray(itemsQuery.data) ? itemsQuery.data : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <ClipboardList className="h-6 w-6 text-amber-400" /> Grading Submissions
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Build PCGS/NGC batches, print packing lists, and roll fees into cost basis on return.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
        <h2 className="text-sm font-medium text-slate-200">New batch</h2>
        <div className="flex flex-wrap gap-2">
          <select
            value={service}
            onChange={(e) => setService(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          >
            {["PCGS", "NGC", "ANACS", "CACG", "OTHER"].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <select
            value={itemId}
            onChange={(e) => setItemId(e.target.value)}
            className="flex-1 min-w-[12rem] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          >
            <option value="">Select item…</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.title}
              </option>
            ))}
          </select>
          <input
            value={gradingFee}
            onChange={(e) => setGradingFee(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Grade $"
          />
          <input
            value={shippingFee}
            onChange={(e) => setShippingFee(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Ship $"
          />
          <button
            type="button"
            disabled={!itemId || createMut.isPending}
            onClick={() => createMut.mutate()}
            className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold disabled:opacity-40"
          >
            Create
          </button>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-slate-200 flex items-center gap-2">
            <Nfc className="h-4 w-4" /> NFC tap-to-verify
          </h2>
          <button
            type="button"
            onClick={() => void scanNfc()}
            className="px-3 py-1.5 rounded-xl bg-slate-800 text-xs"
          >
            {webNfcSupported() ? "Scan Gold Shield" : "NFC unsupported"}
          </button>
        </div>
        {nfcMsg && <p className="text-xs text-slate-400">{nfcMsg}</p>}
      </div>

      <div className="space-y-3">
        {(batchesQuery.data || []).map((batch) => (
          <div key={batch.id} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-slate-100 font-medium">
                  {batch.service} · {batch.status}
                </p>
                <p className="text-xs text-slate-500">
                  #{batch.submission_number || "—"} · ship ${batch.shipping_fee}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void printPacking(batch)}
                className="inline-flex items-center gap-1 text-xs text-amber-200"
              >
                <Printer className="h-3.5 w-3.5" /> Packing list
              </button>
            </div>
            {batch.lines.map((line) => (
              <div key={line.id} className="flex justify-between gap-2 text-sm border-t border-slate-800 pt-2">
                <span className="text-slate-300 truncate">{line.item_title}</span>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-xs text-slate-500">{line.status}</span>
                  {line.status !== "RETURNED" && (
                    <button
                      type="button"
                      className="text-xs text-amber-300"
                      onClick={() => setReturnLine({ batchId: batch.id, lineId: line.id })}
                    >
                      Complete return
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>

      {returnLine && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-3">
            <h3 className="text-slate-100 font-semibold">Return grade</h3>
            <input
              value={grade}
              onChange={(e) => setGrade(e.target.value)}
              placeholder="MS65"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
            />
            <input
              value={cert}
              onChange={(e) => setCert(e.target.value)}
              placeholder="Cert number"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setReturnLine(null)} className="px-3 py-2 text-sm text-slate-400">
                Cancel
              </button>
              <button
                type="button"
                disabled={!grade || !cert || returnMut.isPending}
                onClick={() => returnMut.mutate()}
                className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold disabled:opacity-40"
              >
                Save return
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
