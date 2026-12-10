import { useMutation } from "@tanstack/react-query";
import { MessageSquarePlus, X } from "lucide-react";
import { useState } from "react";
import { useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { useToast } from "./ToastProvider";

interface FeedbackDialogProps {
  open: boolean;
  onClose: () => void;
  defaultEmail?: string;
}

export function FeedbackDialog({ open, onClose, defaultEmail = "" }: FeedbackDialogProps) {
  const location = useLocation();
  const toast = useToast();
  const [message, setMessage] = useState("");
  const [replyEmail, setReplyEmail] = useState(defaultEmail);
  const [error, setError] = useState<string | null>(null);

  const submitMut = useMutation({
    mutationFn: () =>
      api.submitFeedback({
        message: message.trim(),
        route: location.pathname,
        reply_email: replyEmail.trim(),
      }),
    onSuccess: () => {
      setMessage("");
      setError(null);
      toast.success("Thanks for your feedback!");
      onClose();
    },
    onError: (err: Error) => {
      setError(err.message || "Could not send feedback.");
    },
  });

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="feedback-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-2xl bg-slate-900 border border-slate-800 p-6 shadow-2xl space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <MessageSquarePlus className="h-5 w-5 text-amber-400 shrink-0" />
            <h2 id="feedback-dialog-title" className="text-base font-bold text-slate-100">
              Send Feedback
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close feedback dialog"
            className="p-1 rounded-lg text-slate-400 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
            {error}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setError(null);
            submitMut.mutate();
          }}
          className="space-y-3"
        >
          <div>
            <label htmlFor="feedback-message" className="block text-xs text-slate-400 mb-1">
              Message (sent with current route {location.pathname})
            </label>
            <textarea
              id="feedback-message"
              required
              maxLength={4000}
              rows={4}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Share a bug report, feature idea, or preset request..."
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="feedback-reply-email" className="block text-xs text-slate-400 mb-1">
              Reply Email (Optional)
            </label>
            <input
              id="feedback-reply-email"
              type="email"
              value={replyEmail}
              onChange={(e) => setReplyEmail(e.target.value)}
              placeholder="collector@example.com"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-xl bg-slate-800 text-slate-300 text-xs font-semibold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!message.trim() || submitMut.isPending}
              className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
            >
              {submitMut.isPending ? "Sending..." : "Send Feedback"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
