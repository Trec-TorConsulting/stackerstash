import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ApiError, api, type AppraisalJob } from "../lib/api";

const MAX_POLL_DURATION_MS = 3 * 60 * 1000;
const MAX_CONSECUTIVE_ERRORS = 3;

interface UseAppraisalJobOptions {
  itemId?: string;
  workspaceId?: string;
  initialJobId?: string | null;
}

/**
 * Polls an active appraisal job using React Query with exponential backoff
 * (1500ms -> 3000ms -> 5000ms), background-tab pausing, 3-error / 3-minute caps,
 * item_id validation, and automatic `?job=` URL cleanup on terminal states.
 */
export function useAppraisalJob({
  itemId,
  workspaceId,
  initialJobId,
}: UseAppraisalJobOptions) {
  const qc = useQueryClient();
  const [, setSearchParams] = useSearchParams();
  const [jobId, setJobId] = useState<string | null>(initialJobId || null);
  const [seededJob, setSeededJob] = useState<AppraisalJob | null>(null);
  const [timedOut, setTimedOut] = useState(false);
  const startedAtRef = useRef<number | null>(initialJobId ? Date.now() : null);
  const pollCountRef = useRef(0);
  const consecutiveErrorsRef = useRef(0);
  const terminalHandledRef = useRef<string | null>(null);

  const clearJobQueryParam = () => {
    setSearchParams(
      (prev) => {
        if (!prev.has("job")) return prev;
        const next = new URLSearchParams(prev);
        next.delete("job");
        return next;
      },
      { replace: true },
    );
  };

  const query = useQuery({
    queryKey: ["appraisal-job", workspaceId, jobId],
    queryFn: async () => {
      try {
        const job = await api.getAppraisalJob(jobId!);
        consecutiveErrorsRef.current = 0;
        if (itemId && job.item_id && job.item_id !== itemId) {
          setJobId(null);
          clearJobQueryParam();
          throw new ApiError("Appraisal job does not belong to this item.", { status: 404 });
        }
        return job;
      } catch (err) {
        consecutiveErrorsRef.current += 1;
        if (
          err instanceof ApiError &&
          (err.status === 401 || err.status === 403 || err.status === 404)
        ) {
          setJobId(null);
          clearJobQueryParam();
        } else if (consecutiveErrorsRef.current >= MAX_CONSECUTIVE_ERRORS) {
          setJobId(null);
        }
        throw err;
      }
    },
    enabled: Boolean(jobId) && !timedOut,
    retry: false,
    refetchIntervalInBackground: false,
    refetchInterval: (q) => {
      const data = q.state.data ?? seededJob;
      if (data && (data.status === "COMPLETED" || data.status === "FAILED")) {
        return false;
      }
      if (!data && q.state.status !== "error") {
        return false;
      }
      if (consecutiveErrorsRef.current >= MAX_CONSECUTIVE_ERRORS) {
        return false;
      }
      if (startedAtRef.current && Date.now() - startedAtRef.current >= MAX_POLL_DURATION_MS) {
        setTimedOut(true);
        return false;
      }
      pollCountRef.current += 1;
      if (pollCountRef.current <= 3) return 1500;
      if (pollCountRef.current <= 8) return 3000;
      return 5000;
    },
  });

  const activeJob = query.data ?? seededJob;

  useEffect(() => {
    if (!activeJob) return;
    if (activeJob.status === "COMPLETED" && terminalHandledRef.current !== activeJob.id) {
      terminalHandledRef.current = activeJob.id;
      clearJobQueryParam();
      void qc.invalidateQueries({ queryKey: ["item", workspaceId, itemId] });
      void qc.invalidateQueries({ queryKey: ["item", itemId] });
      void qc.invalidateQueries({ queryKey: ["item-valuations", workspaceId, itemId] });
      void qc.invalidateQueries({ queryKey: ["item-valuations", itemId] });
      void qc.invalidateQueries({ queryKey: ["items"] });
      void qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
    } else if (activeJob.status === "FAILED" && terminalHandledRef.current !== activeJob.id) {
      terminalHandledRef.current = activeJob.id;
      clearJobQueryParam();
    }
  }, [activeJob, itemId, qc, workspaceId]);

  const startJob = (job: AppraisalJob) => {
    startedAtRef.current = Date.now();
    pollCountRef.current = 0;
    consecutiveErrorsRef.current = 0;
    terminalHandledRef.current = null;
    setTimedOut(false);
    setSeededJob(job);
    setJobId(job.id);
  };

  const dismissJob = () => {
    setJobId(null);
    setSeededJob(null);
    setTimedOut(false);
    clearJobQueryParam();
  };

  return {
    activeJob,
    timedOut,
    isPolling:
      Boolean(jobId) &&
      !timedOut &&
      activeJob?.status !== "COMPLETED" &&
      activeJob?.status !== "FAILED",
    startJob,
    dismissJob,
  };
}
