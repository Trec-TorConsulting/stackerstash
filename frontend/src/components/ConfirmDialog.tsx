import { AlertTriangle } from "lucide-react";
import { useId } from "react";
import { Modal } from "./Modal";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "danger" | "primary";
  isPending?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "danger",
  isPending = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const titleId = useId();
  const descId = useId();

  return (
    <Modal
      open={open}
      onClose={onCancel}
      disableEscape={isPending}
      ariaLabelledBy={titleId}
      ariaDescribedBy={descId}
      panelClassName="w-full max-w-md rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl space-y-4"
    >
      <div className="flex items-start gap-3">
        <div
          className={`p-2 rounded-xl shrink-0 ${
            tone === "danger"
              ? "bg-rose-500/15 text-rose-400 border border-rose-500/30"
              : "bg-amber-500/15 text-amber-400 border border-amber-500/30"
          }`}
        >
          <AlertTriangle className="h-5 w-5" />
        </div>
        <div>
          <h2 id={titleId} className="text-base font-semibold text-slate-100">
            {title}
          </h2>
          <p id={descId} className="text-xs text-slate-400 mt-1 leading-relaxed">
            {description}
          </p>
        </div>
      </div>

      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button"
          disabled={isPending}
          onClick={onCancel}
          className="px-3.5 py-2 min-h-[44px] md:min-h-0 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium disabled:opacity-50"
        >
          {cancelLabel}
        </button>
        <button
          type="button"
          disabled={isPending}
          onClick={onConfirm}
          className={`px-3.5 py-2 min-h-[44px] md:min-h-0 rounded-xl text-xs font-semibold transition disabled:opacity-50 ${
            tone === "danger"
              ? "bg-rose-600 hover:bg-rose-500 text-white"
              : "bg-amber-500 hover:bg-amber-400 text-slate-950"
          }`}
        >
          {isPending ? "Working..." : confirmLabel}
        </button>
      </div>
    </Modal>
  );
}
