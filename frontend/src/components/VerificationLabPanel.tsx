import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import { COIN_PING_PROFILES, checkDimensions } from "../data/coinPingProfiles";
import { useBleScale } from "../hooks/useBleScale";
import {
  FFT_SIZE,
  calibrateAmbientNoise,
  extractPeaksFromFrequencyData,
  matchBestProfile,
} from "../lib/acousticPing";
import { ApiError } from "../lib/api";
import { verificationApi } from "../lib/verificationApi";
import { useToast } from "./ToastProvider";

type Props = {
  itemId: string;
  physicallyVerified?: boolean;
};

export function VerificationLabPanel({ itemId, physicallyVerified }: Props) {
  const toast = useToast();
  const qc = useQueryClient();
  const scale = useBleScale();
  const [profileCode, setProfileCode] = useState("ASE");
  const [spectrum, setSpectrum] = useState<number[]>([]);
  const [peaks, setPeaks] = useState<number[]>([]);
  const [matchLabel, setMatchLabel] = useState("");
  const [weightG, setWeightG] = useState("");
  const [diameterMm, setDiameterMm] = useState("");
  const [thicknessMm, setThicknessMm] = useState("");
  const [dryG, setDryG] = useState("");
  const [wetG, setWetG] = useState("");
  const [sigma, setSigma] = useState("");
  const [xrf, setXrf] = useState("");
  const [listening, setListening] = useState(false);
  const audioRef = useRef<AudioContext | null>(null);

  const logsQ = useQuery({
    queryKey: ["verifications", itemId],
    queryFn: () => verificationApi.list(itemId),
    enabled: Boolean(itemId),
  });

  const profile = useMemo(
    () => COIN_PING_PROFILES.find((p) => p.code === profileCode) || COIN_PING_PROFILES[0],
    [profileCode]
  );

  const dims = checkDimensions(profile, {
    weightG: weightG ? Number(weightG) : scale.weightG,
    diameterMm: diameterMm ? Number(diameterMm) : null,
    thicknessMm: thicknessMm ? Number(thicknessMm) : null,
    dryG: dryG ? Number(dryG) : null,
    wetG: wetG ? Number(wetG) : null,
  });

  const saveMut = useMutation({
    mutationFn: (body: Record<string, unknown>) => verificationApi.create(itemId, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["verifications", itemId] });
      toast.success("Verification logged");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Save failed"),
  });

  async function runPing() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      audioRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = FFT_SIZE;
      source.connect(analyser);
      setListening(true);
      const floor = await calibrateAmbientNoise(analyser, 300);
      const buf = new Uint8Array(analyser.frequencyBinCount);
      await new Promise((r) => setTimeout(r, 700));
      analyser.getByteFrequencyData(buf);
      const extracted = extractPeaksFromFrequencyData(buf, ctx.sampleRate, {
        floor: Math.max(0.12, floor * 1.5),
      });
      const hz = extracted.map((p) => p.hz);
      setPeaks(hz);
      setSpectrum(Array.from(buf).filter((_, i) => i % 32 === 0).map((v) => v / 255));
      const best = matchBestProfile(hz);
      setMatchLabel(
        best.profile
          ? `${best.matched ? "Match" : "Near"} ${best.profile.label} (Δ ${best.deltaHz?.toFixed(0)} Hz)`
          : "No catalog match"
      );
      stream.getTracks().forEach((t) => t.stop());
      await ctx.close();
      setListening(false);
      if (best.matched && best.nearestHz != null) {
        saveMut.mutate({
          method: "ACOUSTIC_PING",
          passed: true,
          resonance_hz: best.nearestHz.toFixed(2),
          notes: matchLabel || best.profile?.label,
        });
      }
    } catch (e) {
      setListening(false);
      const message =
        e instanceof DOMException && e.name === "NotAllowedError"
          ? e.message || "Permission denied"
          : e instanceof Error
            ? e.message
            : "Microphone / AudioContext failed";
      toast.error(message);
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-slate-100 font-medium">Verification Lab</h3>
        {physicallyVerified || (logsQ.data || []).some((l) => l.passed) ? (
          <span className="text-xs font-semibold uppercase tracking-wide text-emerald-300 border border-emerald-500/40 rounded px-2 py-1">
            Physically verified
          </span>
        ) : null}
      </div>

      <div className="flex flex-wrap gap-2 items-center">
        <select
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
          value={profileCode}
          onChange={(e) => setProfileCode(e.target.value)}
        >
          {COIN_PING_PROFILES.map((p) => (
            <option key={p.code} value={p.code}>
              {p.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="rounded-lg bg-amber-500/90 text-slate-950 px-3 py-2 text-sm font-semibold"
          onClick={() => void runPing()}
          disabled={listening}
        >
          {listening ? "Listening…" : "Acoustic ping (FFT)"}
        </button>
        <button
          type="button"
          className="rounded-lg border border-slate-600 px-3 py-2 text-sm"
          onClick={() => void scale.connect()}
        >
          {scale.supported ? "BLE scale" : "BLE unsupported"}
        </button>
      </div>
      {scale.error && <p className="text-xs text-amber-300">{scale.error}</p>}
      {matchLabel && <p className="text-sm text-slate-300">{matchLabel}</p>}
      {peaks.length > 0 && (
        <p className="text-xs text-slate-500">Peaks: {peaks.map((h) => h.toFixed(0)).join(", ")} Hz</p>
      )}
      {spectrum.length > 0 && (
        <div className="flex items-end gap-px h-16">
          {spectrum.map((v, i) => (
            <div
              key={i}
              className="flex-1 bg-amber-400/70"
              style={{ height: `${Math.max(4, v * 100)}%` }}
              title={`${(v * 100).toFixed(0)}%`}
            />
          ))}
        </div>
      )}

      <div className="grid gap-2 sm:grid-cols-3">
        {(
          [
            ["Weight g", weightG, setWeightG, scale.weightG?.toString() ?? ""],
            ["Diameter mm", diameterMm, setDiameterMm, ""],
            ["Thickness mm", thicknessMm, setThicknessMm, ""],
            ["Dry g (SG)", dryG, setDryG, ""],
            ["Wet g (SG)", wetG, setWetG, ""],
          ] as const
        ).map(([label, value, setter, placeholder]) => (
          <label key={label} className="text-xs text-slate-400 space-y-1">
            <span>{label}</span>
            <input
              className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              value={value}
              placeholder={placeholder}
              onChange={(e) => setter(e.target.value)}
            />
          </label>
        ))}
      </div>
      <p className="text-xs text-slate-400">
        SG expected {dims.expectedSg.toFixed(2)}
        {dims.measuredSg != null ? ` · measured ${dims.measuredSg.toFixed(3)}` : ""} —{" "}
        {dims.allOk ? "within tolerance" : "out of tolerance"}
      </p>

      <div className="grid gap-2 sm:grid-cols-2">
        <input
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
          placeholder="Sigma reading"
          value={sigma}
          onChange={(e) => setSigma(e.target.value)}
        />
        <input
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
          placeholder="XRF composition notes"
          value={xrf}
          onChange={(e) => setXrf(e.target.value)}
        />
      </div>
      <button
        type="button"
        className="rounded-lg border border-emerald-500/50 text-emerald-200 px-3 py-2 text-sm"
        onClick={() =>
          saveMut.mutate({
            method: sigma || xrf ? (sigma ? "SIGMA" : "XRF") : "SPECIFIC_GRAVITY",
            passed: dims.allOk,
            measured_weight_g: weightG || scale.weightG || null,
            measured_diameter_mm: diameterMm || null,
            measured_thickness_mm: thicknessMm || null,
            measured_sg: dims.measuredSg,
            sigma_reading: sigma,
            xrf_composition: xrf ? { notes: xrf } : {},
            notes: dims.allOk ? "Within published tolerances" : "Out of tolerance",
          })
        }
      >
        Save hardware / SG log
      </button>

      <ul className="text-xs text-slate-500 space-y-1">
        {(logsQ.data || []).map((l) => (
          <li key={l.id}>
            {new Date(l.created_at).toLocaleString()} — {l.method} — {l.passed ? "pass" : "fail"}
          </li>
        ))}
      </ul>
    </div>
  );
}
