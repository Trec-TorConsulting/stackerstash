import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  CheckCircle2,
  ClipboardList,
  Nfc,
  Pencil,
  Plus,
  Printer,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useToast } from "../components/ToastProvider";
import { ApiError, api } from "../lib/api";
import { gradingApi, webNfcSupported, type GradingBatch } from "../lib/gradingApi";

const SERVICE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "PCGS", label: "PCGS" },
  { value: "NGC", label: "NGC" },
  { value: "CACG", label: "CAC Grading" },
  { value: "ANACS", label: "ANACS" },
  { value: "PMG", label: "PMG" },
  { value: "PCGS_BANKNOTE", label: "PCGS Banknote" },
  { value: "PSA", label: "PSA" },
  { value: "BGS", label: "BGS" },
  { value: "CGC", label: "CGC" },
  { value: "SGC", label: "SGC" },
  { value: "OTHER", label: "Other" },
];

const STATUS_META: Record<string, { label: string; className: string }> = {
  DRAFT: { label: "Draft", className: "bg-slate-800 text-slate-300 border-slate-700" },
  READY: { label: "Ready to ship", className: "bg-sky-500/15 text-sky-300 border-sky-500/30" },
  SHIPPED: { label: "Shipped", className: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30" },
  AT_SERVICE: { label: "At grading service", className: "bg-amber-500/15 text-amber-300 border-amber-500/30" },
  RETURNED: { label: "Returned", className: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30" },
  CANCELLED: { label: "Cancelled", className: "bg-rose-500/15 text-rose-300 border-rose-500/30" },
};

const NEXT_STATUS: Record<string, { status: string; label: string }> = {
  DRAFT: { status: "READY", label: "Mark ready" },
  READY: { status: "SHIPPED", label: "Mark shipped" },
  SHIPPED: { status: "AT_SERVICE", label: "At service" },
};

type FilterTab = "ALL" | "ACTIVE" | "RETURNED" | "CANCELLED";

interface StagedLine {
  item_id: string;
  item_title: string;
  declared_value: string;
  grading_fee: string;
}

interface EditState {
  batch: GradingBatch;
  submission_number: string;
  tier_name: string;
  shipping_fee: string;
  insurance_fee: string;
  handling_fee: string;
  shipped_date: string;
  expected_return_date: string;
  notes: string;
  addItemId: string;
  addDeclaredValue: string;
  addGradingFee: string;
}

function errorMessage(e: unknown, fallback: string): string {
  return e instanceof ApiError ? e.message : fallback;
}

export function SubmissionsPage() {
  const toast = useToast();
  const qc = useQueryClient();

  const [filterTab, setFilterTab] = useState<FilterTab>("ALL");

  // New batch form state
  const [service, setService] = useState("PCGS");
  const [submissionNumber, setSubmissionNumber] = useState("");
  const [tierName, setTierName] = useState("");
  const [itemId, setItemId] = useState("");
  const [declaredValue, setDeclaredValue] = useState("200");
  const [gradingFee, setGradingFee] = useState("35");
  const [shippingFee, setShippingFee] = useState("15");
  const [insuranceFee, setInsuranceFee] = useState("0");
  const [handlingFee, setHandlingFee] = useState("0");
  const [notes, setNotes] = useState("");
  const [stagedLines, setStagedLines] = useState<StagedLine[]>([]);

  // Modals
  const [returnLine, setReturnLine] = useState<{ batchId: string; lineId: string } | null>(null);
  const [grade, setGrade] = useState("");
  const [cert, setCert] = useState("");
  const [editState, setEditState] = useState<EditState | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<GradingBatch | null>(null);

  const [nfcMsg, setNfcMsg] = useState("");

  const batchesQuery = useQuery({ queryKey: ["grading-batches"], queryFn: gradingApi.listBatches });
  const itemsQuery = useQuery({
    queryKey: ["items-for-grading"],
    queryFn: () => api.getItems({ page_size: "100" }),
  });

  const items = useMemo(
    () => (Array.isArray(itemsQuery.data) ? itemsQuery.data : []),
    [itemsQuery.data],
  );
  const batches = useMemo(() => batchesQuery.data || [], [batchesQuery.data]);

  const counts = useMemo(() => {
    let active = 0;
    let returned = 0;
    let cancelled = 0;
    for (const b of batches) {
      if (b.status === "RETURNED") returned += 1;
      else if (b.status === "CANCELLED") cancelled += 1;
      else active += 1;
    }
    return { ALL: batches.length, ACTIVE: active, RETURNED: returned, CANCELLED: cancelled };
  }, [batches]);

  const visibleBatches = useMemo(() => {
    if (filterTab === "ALL") return batches;
    if (filterTab === "RETURNED") return batches.filter((b) => b.status === "RETURNED");
    if (filterTab === "CANCELLED") return batches.filter((b) => b.status === "CANCELLED");
    return batches.filter((b) => b.status !== "RETURNED" && b.status !== "CANCELLED");
  }, [batches, filterTab]);

  const invalidate = () => qc.invalidateQueries({ queryKey: ["grading-batches"] });

  const createMut = useMutation({
    mutationFn: () => {
      const lines =
        stagedLines.length > 0
          ? stagedLines.map((l) => ({
              item_id: l.item_id,
              declared_value: l.declared_value || "0",
              grading_fee: l.grading_fee || "0",
            }))
          : [{ item_id: itemId, declared_value: declaredValue || "0", grading_fee: gradingFee || "0" }];
      return gradingApi.createBatch({
        service,
        submission_number: submissionNumber,
        tier_name: tierName,
        shipping_fee: shippingFee || "0",
        insurance_fee: insuranceFee || "0",
        handling_fee: handlingFee || "0",
        notes,
        lines,
      });
    },
    onSuccess: () => {
      void invalidate();
      toast.success("Submission batch created.");
      setItemId("");
      setSubmissionNumber("");
      setTierName("");
      setNotes("");
      setStagedLines([]);
    },
    onError: (e) => toast.error(errorMessage(e, "Create failed")),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status, message }: { id: string; status: string; message: string }) =>
      gradingApi.setStatus(id, status).then(() => message),
    onSuccess: (message) => {
      void invalidate();
      toast.success(message);
    },
    onError: (e) => toast.error(errorMessage(e, "Status update failed")),
  });

  const updateMut = useMutation({
    mutationFn: (state: EditState) =>
      gradingApi.updateBatch(state.batch.id, {
        submission_number: state.submission_number,
        tier_name: state.tier_name,
        shipping_fee: state.shipping_fee || "0",
        insurance_fee: state.insurance_fee || "0",
        handling_fee: state.handling_fee || "0",
        shipped_date: state.shipped_date || null,
        expected_return_date: state.expected_return_date || null,
        notes: state.notes,
      }),
    onSuccess: () => {
      void invalidate();
      setEditState(null);
      toast.success("Submission batch updated.");
    },
    onError: (e) => toast.error(errorMessage(e, "Update failed")),
  });

  const addLineMut = useMutation({
    mutationFn: (state: EditState) =>
      gradingApi.addLine(state.batch.id, {
        item_id: state.addItemId,
        declared_value: state.addDeclaredValue || "0",
        grading_fee: state.addGradingFee || "0",
      }),
    onSuccess: (updated) => {
      void invalidate();
      setEditState((prev) =>
        prev ? { ...prev, batch: updated, addItemId: "" } : null,
      );
      toast.success("Item added to batch.");
    },
    onError: (e) => toast.error(errorMessage(e, "Could not add item")),
  });

  const removeLineMut = useMutation({
    mutationFn: ({ batchId, lineId }: { batchId: string; lineId: string }) =>
      gradingApi.removeLine(batchId, lineId),
    onSuccess: () => {
      void invalidate();
      toast.success("Item removed from batch.");
    },
    onError: (e) => toast.error(errorMessage(e, "Could not remove item")),
  });

  const deleteMut = useMutation({
    mutationFn: (batch: GradingBatch) => gradingApi.deleteBatch(batch.id),
    onSuccess: () => {
      void invalidate();
      setDeleteTarget(null);
      toast.success("Submission batch deleted.");
    },
    onError: (e) => toast.error(errorMessage(e, "Delete failed")),
  });

  const returnMut = useMutation({
    mutationFn: () =>
      gradingApi.returnLine(returnLine!.batchId, returnLine!.lineId, {
        returned_grade: grade,
        returned_cert_number: cert,
      }),
    onSuccess: () => {
      void invalidate();
      setReturnLine(null);
      setGrade("");
      setCert("");
      toast.success("Return recorded — fees rolled into cost basis.");
    },
    onError: (e) => toast.error(errorMessage(e, "Return failed")),
  });

  function stageSelectedItem() {
    if (stagedLines.some((l) => l.item_id === itemId)) {
      toast.error("Item is already staged in this batch.");
      return;
    }
    const found = items.find((it) => it.id === itemId);
    setStagedLines((prev) => [
      ...prev,
      {
        item_id: itemId,
        item_title: found?.title || itemId,
        declared_value: declaredValue || "0",
        grading_fee: gradingFee || "0",
      },
    ]);
    setItemId("");
  }

  function openEditModal(batch: GradingBatch) {
    setEditState({
      batch,
      submission_number: batch.submission_number,
      tier_name: batch.tier_name,
      shipping_fee: batch.shipping_fee,
      insurance_fee: batch.insurance_fee,
      handling_fee: batch.handling_fee,
      shipped_date: batch.shipped_date || "",
      expected_return_date: batch.expected_return_date || "",
      notes: batch.notes,
      addItemId: "",
      addDeclaredValue: "200",
      addGradingFee: "35",
    });
  }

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

  const canCreate = (stagedLines.length > 0 || Boolean(itemId)) && !createMut.isPending;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <ClipboardList className="h-6 w-6 text-amber-400" /> Grading Submissions
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Build grading batches, track status, cancel or delete submissions, and roll fees into cost basis on return.
        </p>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
        <h2 className="text-sm font-medium text-slate-200">New batch</h2>
        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Grading service"
            value={service}
            onChange={(e) => setService(e.target.value)}
            className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          >
            {SERVICE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <select
            aria-label="Vault item"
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
            value={declaredValue}
            onChange={(e) => setDeclaredValue(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Declared $"
          />
          <input
            value={gradingFee}
            onChange={(e) => setGradingFee(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Grade $"
          />
          <button
            type="button"
            disabled={!itemId}
            onClick={stageSelectedItem}
            className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-slate-700 bg-slate-800 text-slate-200 text-sm disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" /> Add to batch
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            value={submissionNumber}
            onChange={(e) => setSubmissionNumber(e.target.value)}
            className="w-36 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Submission #"
          />
          <input
            value={tierName}
            onChange={(e) => setTierName(e.target.value)}
            className="w-36 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Tier (e.g. Economy)"
          />
          <input
            value={shippingFee}
            onChange={(e) => setShippingFee(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Ship $"
          />
          <input
            value={insuranceFee}
            onChange={(e) => setInsuranceFee(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Insure $"
          />
          <input
            value={handlingFee}
            onChange={(e) => setHandlingFee(e.target.value)}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Handle $"
          />
          <input
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="flex-1 min-w-[10rem] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            placeholder="Notes (optional)"
          />
          <button
            type="button"
            disabled={!canCreate}
            onClick={() => createMut.mutate()}
            className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold disabled:opacity-40"
          >
            Create
          </button>
        </div>
        {stagedLines.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-1">
            {stagedLines.map((line) => (
              <span
                key={line.item_id}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-xs text-slate-200"
              >
                <span className="truncate max-w-[14rem]">{line.item_title}</span>
                <span className="text-slate-400">(${line.grading_fee})</span>
                <button
                  type="button"
                  aria-label={`Unstage ${line.item_title}`}
                  onClick={() => setStagedLines((prev) => prev.filter((l) => l.item_id !== line.item_id))}
                  className="text-slate-400 hover:text-rose-300"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>
        )}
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

      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter submissions">
        {(
          [
            ["ALL", "All"],
            ["ACTIVE", "Active"],
            ["RETURNED", "Returned"],
            ["CANCELLED", "Cancelled"],
          ] as Array<[FilterTab, string]>
        ).map(([tab, label]) => (
          <button
            key={tab}
            type="button"
            role="tab"
            aria-selected={filterTab === tab}
            onClick={() => setFilterTab(tab)}
            className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
              filterTab === tab
                ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                : "bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200"
            }`}
          >
            {label} ({counts[tab]})
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {visibleBatches.length === 0 && (
          <p className="text-sm text-slate-500 py-4 text-center rounded-2xl border border-dashed border-slate-800">
            No submission batches match this filter.
          </p>
        )}
        {visibleBatches.map((batch) => {
          const statusMeta = STATUS_META[batch.status] || {
            label: batch.status,
            className: "bg-slate-800 text-slate-300 border-slate-700",
          };
          const hasReturned = batch.lines.some((l) => l.status === "RETURNED");
          const isClosed = batch.status === "RETURNED" || batch.status === "CANCELLED";
          const nextStep = NEXT_STATUS[batch.status];
          const batchFeeTotal = (
            Number(batch.shipping_fee || 0) +
            Number(batch.insurance_fee || 0) +
            Number(batch.handling_fee || 0)
          ).toFixed(2);

          return (
            <div key={batch.id} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-slate-100 font-medium">
                      {batch.service} · {batch.status}
                    </p>
                    <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${statusMeta.className}`}>
                      {statusMeta.label}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">
                    #{batch.submission_number || "—"}
                    {batch.tier_name ? ` · ${batch.tier_name}` : ""}
                    {` · ${batch.lines.length} item${batch.lines.length === 1 ? "" : "s"}`}
                    {` · ship $${batch.shipping_fee} (total fees $${batchFeeTotal})`}
                  </p>
                  {(batch.shipped_date || batch.expected_return_date || batch.notes) && (
                    <p className="text-xs text-slate-500">
                      {batch.shipped_date ? `Shipped ${batch.shipped_date}` : ""}
                      {batch.shipped_date && batch.expected_return_date ? " · " : ""}
                      {batch.expected_return_date ? `ETA ${batch.expected_return_date}` : ""}
                      {(batch.shipped_date || batch.expected_return_date) && batch.notes ? " · " : ""}
                      {batch.notes}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {nextStep && (
                    <button
                      type="button"
                      disabled={statusMut.isPending}
                      onClick={() =>
                        statusMut.mutate({
                          id: batch.id,
                          status: nextStep.status,
                          message: `Batch updated to ${STATUS_META[nextStep.status].label}.`,
                        })
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/30 text-xs text-amber-200 hover:bg-amber-500/25 disabled:opacity-40"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> {nextStep.label}
                    </button>
                  )}
                  {!isClosed && (
                    <button
                      type="button"
                      onClick={() => openEditModal(batch)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-xs text-slate-200 hover:bg-slate-700"
                    >
                      <Pencil className="h-3 w-3" /> Edit
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void printPacking(batch)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-xs text-amber-200 hover:bg-slate-700"
                  >
                    <Printer className="h-3.5 w-3.5" /> Packing list
                  </button>
                  {!isClosed && !hasReturned && (
                    <button
                      type="button"
                      disabled={statusMut.isPending}
                      onClick={() =>
                        statusMut.mutate({
                          id: batch.id,
                          status: "CANCELLED",
                          message: "Submission batch cancelled.",
                        })
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 hover:bg-rose-500/20 disabled:opacity-40"
                    >
                      <Ban className="h-3 w-3" /> Cancel batch
                    </button>
                  )}
                  {batch.status === "CANCELLED" && (
                    <button
                      type="button"
                      disabled={statusMut.isPending}
                      onClick={() =>
                        statusMut.mutate({
                          id: batch.id,
                          status: "DRAFT",
                          message: "Submission batch reopened.",
                        })
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-sky-500/15 border border-sky-500/30 text-xs text-sky-200 hover:bg-sky-500/25 disabled:opacity-40"
                    >
                      <RotateCcw className="h-3 w-3" /> Reopen
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(batch)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-400 hover:text-rose-300 hover:border-rose-500/40"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
              </div>

              {batch.lines.map((line) => (
                <div
                  key={line.id}
                  className="flex flex-wrap items-center justify-between gap-2 text-sm border-t border-slate-800 pt-2"
                >
                  <div className="min-w-0">
                    <span className="text-slate-200 truncate block">{line.item_title}</span>
                    <span className="text-xs text-slate-500">
                      Declared ${line.declared_value} · grade fee ${line.grading_fee} · alloc ${line.allocated_batch_fee}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {line.returned_grade && (
                      <span className="px-2 py-0.5 rounded-full text-xs bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                        {line.returned_grade}
                        {line.returned_cert_number ? ` · #${line.returned_cert_number}` : ""}
                      </span>
                    )}
                    <span className="text-xs text-slate-500">{line.status}</span>
                    {line.status !== "RETURNED" && batch.status !== "CANCELLED" && (
                      <button
                        type="button"
                        className="text-xs text-amber-300 hover:underline"
                        onClick={() => setReturnLine({ batchId: batch.id, lineId: line.id })}
                      >
                        Complete return
                      </button>
                    )}
                    {!isClosed && line.status !== "RETURNED" && (
                      <button
                        type="button"
                        aria-label={`Remove ${line.item_title}`}
                        disabled={removeLineMut.isPending}
                        onClick={() => removeLineMut.mutate({ batchId: batch.id, lineId: line.id })}
                        className="text-xs text-slate-500 hover:text-rose-300 disabled:opacity-40"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          );
        })}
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

      {editState && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4">
            <h3 className="text-slate-100 font-semibold">
              Edit {editState.batch.service} submission
            </h3>
            <div className="grid grid-cols-2 gap-2">
              <input
                value={editState.submission_number}
                onChange={(e) => setEditState({ ...editState, submission_number: e.target.value })}
                placeholder="Submission #"
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
              <input
                value={editState.tier_name}
                onChange={(e) => setEditState({ ...editState, tier_name: e.target.value })}
                placeholder="Tier name"
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
              <input
                value={editState.shipping_fee}
                onChange={(e) => setEditState({ ...editState, shipping_fee: e.target.value })}
                placeholder="Shipping $"
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
              <input
                value={editState.insurance_fee}
                onChange={(e) => setEditState({ ...editState, insurance_fee: e.target.value })}
                placeholder="Insurance $"
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
              <input
                value={editState.handling_fee}
                onChange={(e) => setEditState({ ...editState, handling_fee: e.target.value })}
                placeholder="Handling $"
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
              <input
                type="date"
                aria-label="Shipped date"
                value={editState.shipped_date}
                onChange={(e) => setEditState({ ...editState, shipped_date: e.target.value })}
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
              <input
                type="date"
                aria-label="Expected return date"
                value={editState.expected_return_date}
                onChange={(e) => setEditState({ ...editState, expected_return_date: e.target.value })}
                className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm col-span-2"
              />
            </div>
            <textarea
              value={editState.notes}
              onChange={(e) => setEditState({ ...editState, notes: e.target.value })}
              placeholder="Notes"
              rows={2}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
            {(editState.batch.status === "DRAFT" || editState.batch.status === "READY") && (
              <div className="border-t border-slate-800 pt-3 space-y-2">
                <p className="text-xs font-medium text-slate-300">Add item to batch</p>
                <div className="flex flex-wrap gap-2">
                  <select
                    aria-label="Add item to batch"
                    value={editState.addItemId}
                    onChange={(e) => setEditState({ ...editState, addItemId: e.target.value })}
                    className="flex-1 min-w-[10rem] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  >
                    <option value="">Select item…</option>
                    {items
                      .filter((it) => !editState.batch.lines.some((l) => l.item_id === it.id))
                      .map((it) => (
                        <option key={it.id} value={it.id}>
                          {it.title}
                        </option>
                      ))}
                  </select>
                  <input
                    value={editState.addDeclaredValue}
                    onChange={(e) => setEditState({ ...editState, addDeclaredValue: e.target.value })}
                    placeholder="Add declared $"
                    className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                  <input
                    value={editState.addGradingFee}
                    onChange={(e) => setEditState({ ...editState, addGradingFee: e.target.value })}
                    placeholder="Add grade $"
                    className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                  <button
                    type="button"
                    disabled={!editState.addItemId || addLineMut.isPending}
                    onClick={() => addLineMut.mutate(editState)}
                    className="px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-xs text-slate-200 disabled:opacity-40"
                  >
                    Add item
                  </button>
                </div>
              </div>
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditState(null)}
                className="px-3 py-2 text-sm text-slate-400"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={updateMut.isPending}
                onClick={() => updateMut.mutate(editState)}
                className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold disabled:opacity-40"
              >
                Save changes
              </button>
            </div>
          </div>
        </div>
      )}

      {deleteTarget && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-3">
            <h3 className="text-slate-100 font-semibold">Delete Submission</h3>
            <p className="text-sm text-slate-300">
              Permanently delete this {deleteTarget.service} submission batch
              {deleteTarget.submission_number ? ` (#${deleteTarget.submission_number})` : ""}? Your vault items will
              NOT be deleted.
            </p>
            {deleteTarget.lines.some((l) => l.status === "RETURNED") && (
              <p className="text-xs text-amber-200 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3">
                Some items in this batch have already returned. Their updated grades, cert numbers, and rolled-up cost
                basis will remain intact on those vault items.
              </p>
            )}
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="px-3 py-2 text-sm text-slate-400"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleteMut.isPending}
                onClick={() => deleteMut.mutate(deleteTarget)}
                className="px-3 py-2 rounded-xl bg-rose-600 text-white text-sm font-semibold hover:bg-rose-500 disabled:opacity-40"
              >
                Delete batch
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
