import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import {
  COIN_PING_PROFILES,
  buildProfileFromItem,
  checkDimensions,
  getCounterfeitDiagnosticForItem,
  hasMeasuredAcousticProfile,
  hasSourcedReedCount,
  type MagneticResponse,
  type SgMethod,
} from "../data/coinPingProfiles";
import { useBleScale } from "../hooks/useBleScale";
import {
  FFT_SIZE,
  calibrateAmbientNoise,
  extractPeaksFromFrequencyData,
  matchBestProfile,
  playReferencePingTones,
} from "../lib/acousticPing";
import { ApiError, type CollectionItem } from "../lib/api";
import { verificationApi } from "../lib/verificationApi";
import { useToast } from "./ToastProvider";

type Props = {
  itemId: string;
  item?: CollectionItem;
  physicallyVerified?: boolean;
};

export function VerificationLabPanel({ itemId, item, physicallyVerified }: Props) {
  const toast = useToast();
  const qc = useQueryClient();
  const scale = useBleScale();
  const itemProfile = useMemo(() => buildProfileFromItem(item), [item]);
  const [profileCode, setProfileCode] = useState(itemProfile?.code || "ASE");
  const [spectrum, setSpectrum] = useState<number[]>([]);
  const [peaks, setPeaks] = useState<number[]>([]);
  const [matchLabel, setMatchLabel] = useState("");
  const [weightG, setWeightG] = useState("");
  const [diameterMm, setDiameterMm] = useState("");
  const [thicknessMm, setThicknessMm] = useState("");
  const [reedCount, setReedCount] = useState("");
  const [sgMethod, setSgMethod] = useState<SgMethod>("TARED_WATER_CUP");
  const [dryG, setDryG] = useState("");
  const [wetG, setWetG] = useState("");
  const [magneticResponse, setMagneticResponse] = useState<MagneticResponse>("UNKNOWN");
  const [sigma, setSigma] = useState("");
  const [xrf, setXrf] = useState("");
  const [listening, setListening] = useState(false);
  const [playingTone, setPlayingTone] = useState(false);
  const audioRef = useRef<AudioContext | null>(null);

  const logsQ = useQuery({
    queryKey: ["verifications", itemId],
    queryFn: () => verificationApi.list(itemId),
    enabled: Boolean(itemId),
  });

  const profile = useMemo(() => {
    if (profileCode === "ITEM_CATALOG" && itemProfile) return itemProfile;
    return COIN_PING_PROFILES.find((p) => p.code === profileCode) || itemProfile || COIN_PING_PROFILES[0];
  }, [profileCode, itemProfile]);
  const acousticAvailable = hasMeasuredAcousticProfile(profile);
  const reedScored = hasSourcedReedCount(profile);

  const dims = checkDimensions(profile, {
    weightG: weightG ? Number(weightG) : scale.weightG,
    diameterMm: diameterMm ? Number(diameterMm) : null,
    thicknessMm: thicknessMm ? Number(thicknessMm) : null,
    dryG: dryG ? Number(dryG) : null,
    wetG: wetG ? Number(wetG) : null,
    sgMethod,
    magneticResponse,
    reedCount: reedCount ? Number(reedCount) : null,
  });

  const counterfeitCard = useMemo(
    () => (item ? getCounterfeitDiagnosticForItem(item) : null),
    [item]
  );

  const saveMut = useMutation({
    mutationFn: (body: Record<string, unknown>) => verificationApi.create(itemId, body),
    onSuccess: (created) => {
      void qc.invalidateQueries({ queryKey: ["verifications", itemId] });
      void qc.invalidateQueries({ queryKey: ["item", itemId] });
      toast.success(`Verification logged (${created.overall_status || (created.passed ? "PASSED" : "FAILED")})`);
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
          f1_hz: hz[0]?.toFixed(2) ?? best.nearestHz.toFixed(2),
          f2_hz: hz[1]?.toFixed(2) ?? null,
          f3_hz: hz[2]?.toFixed(2) ?? null,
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

  async function handlePlayReferenceTone() {
    if (!acousticAvailable || !profile.f1Hz) return;
    setPlayingTone(true);
    try {
      const modes = [profile.f1Hz, profile.f2Hz, profile.f3Hz].filter(
        (v): v is number => v != null && v > 0 && v <= 16000
      );
      await playReferencePingTones(modes);
    } finally {
      setPlayingTone(false);
    }
  }

  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-slate-100 font-medium">Verification Lab</h3>
        {physicallyVerified ||
        item?.physical_auth_status === "PASSED" ||
        (logsQ.data || []).some((l) => l.passed) ? (
          <span className="text-xs font-semibold uppercase tracking-wide text-emerald-300 border border-emerald-500/40 rounded px-2 py-1">
            Physically verified
          </span>
        ) : item?.physical_auth_status === "FAILED" ? (
          <span className="text-xs font-semibold uppercase tracking-wide text-rose-300 border border-rose-500/40 rounded px-2 py-1">
            Verification failed
          </span>
        ) : null}
      </div>

      {counterfeitCard && (
        <div
          className="rounded-lg border border-rose-500/35 bg-rose-500/10 p-3 text-xs space-y-1.5"
          data-testid="counterfeit-diagnostic-card"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-rose-200">{counterfeitCard.target}</span>
            <span className="px-1.5 py-0.5 rounded bg-rose-500/20 text-[10px] font-bold text-rose-300">
              {counterfeitCard.risk_level}
            </span>
          </div>
          <p className="text-rose-200/80">
            <span className="font-semibold">Common fakes:</span> {counterfeitCard.common_fakes.join(" · ")}
          </p>
          <ul className="list-disc pl-4 space-y-0.5 text-rose-100/90">
            {counterfeitCard.diagnostics.map((d, i) => (
              <li key={i}>{d}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-wrap gap-2 items-center">
        <select
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
          value={profileCode}
          onChange={(e) => setProfileCode(e.target.value)}
        >
          {itemProfile && itemProfile.code === "ITEM_CATALOG" && (
            <option value="ITEM_CATALOG">Item specs: {itemProfile.label}</option>
          )}
          {COIN_PING_PROFILES.map((p) => (
            <option key={p.code} value={p.code}>
              {p.label}
            </option>
          ))}
        </select>
        {acousticAvailable && (
          <>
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
              className="rounded-lg border border-amber-500/40 text-amber-200 px-3 py-2 text-sm"
              onClick={() => void handlePlayReferenceTone()}
              disabled={playingTone}
            >
              {playingTone ? "Playing…" : "Play reference tone"}
            </button>
          </>
        )}
        <button
          type="button"
          className="rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-200"
          onClick={() => void scale.connect()}
        >
          {scale.supported ? "BLE scale" : "BLE unsupported"}
        </button>
      </div>

      {!acousticAvailable && (
        <p
          className="rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-300"
          data-testid="acoustic-unavailable-notice"
        >
          Acoustic ping scoring is currently unavailable for this item because no measured
          reference profile exists. Weight, caliper, specific gravity, magnetic, and Sigma/XRF
          checks remain usable.
        </p>
      )}

      {(acousticAvailable || profile.weightG > 0 || profile.sgTarget > 0 || reedScored) && (
        <p className="text-[11px] font-mono text-slate-400">
          {acousticAvailable && profile.f1Hz != null
            ? `Target modes: f1 ${profile.f1Hz} Hz${profile.f2Hz ? ` · f2 ${profile.f2Hz} Hz` : ""}${profile.f3Hz ? ` · f3 ${profile.f3Hz} Hz` : ""} (±${profile.tolerancePct}%)`
            : "Physical specs:"}
          {profile.weightG > 0 ? ` ${profile.weightG} g ±${profile.weightToleranceG} g` : ""}
          {profile.sgTarget > 0 ? ` · SG ${profile.sgTarget} ±${profile.sgTolerance}` : ""}
          {reedScored && profile.reedCount != null ? ` · ${profile.reedCount} reeds` : ""}
        </p>
      )}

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

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="text-slate-400">SG Method:</span>
        {(["TARED_WATER_CUP", "SUSPENDED_WEIGHT"] as const).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => setSgMethod(m)}
            className={`px-2.5 py-1 rounded-md border font-medium transition ${
              sgMethod === m
                ? "bg-amber-500/20 border-amber-500 text-amber-200"
                : "bg-slate-900 border-slate-700 text-slate-400"
            }`}
          >
            {m === "TARED_WATER_CUP" ? "Tared Water Cup" : "Suspended Under-Balance"}
          </button>
        ))}
      </div>
      <p className="text-[11px] text-slate-400">
        {sgMethod === "TARED_WATER_CUP"
          ? "Tare cup of water to 0.00 g on your pocket scale, suspend the coin fully submerged (not touching bottom/sides), and enter displaced water grams below."
          : "Enter dry air weight and under-balance submerged weight: SG = dry / (dry - submerged)."}
      </p>

      <div className="grid gap-2 sm:grid-cols-3">
        {(
          [
            ["Weight g", weightG, setWeightG, scale.weightG?.toString() ?? ""],
            ["Diameter mm", diameterMm, setDiameterMm, profile.diameterMm ? String(profile.diameterMm) : ""],
            ["Thickness mm", thicknessMm, setThicknessMm, profile.thicknessMm ? String(profile.thicknessMm) : ""],
            ["Dry g (SG)", dryG, setDryG, ""],
            [
              sgMethod === "TARED_WATER_CUP" ? "Displaced water g" : "Submerged g",
              wetG,
              setWetG,
              "",
            ],
            ["Reed count (informational)", reedCount, setReedCount, reedScored && profile.reedCount != null ? String(profile.reedCount) : ""],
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

      <div className="grid gap-2 sm:grid-cols-3">
        <label className="text-xs text-slate-400 space-y-1">
          <span>Magnetic response</span>
          <select
            aria-label="Magnetic response"
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            value={magneticResponse}
            onChange={(e) => setMagneticResponse(e.target.value as MagneticResponse)}
          >
            <option value="UNKNOWN">Not tested</option>
            <option value="NON_MAGNETIC">Non-magnetic</option>
            <option value="DIAMAGNETIC_SLIDE">Diamagnetic slide (Ag/Au)</option>
            <option value="WEAKLY_MAGNETIC">Weakly magnetic</option>
            <option value="STRONGLY_MAGNETIC">Strongly magnetic</option>
          </select>
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Sigma reading</span>
          <input
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            placeholder="Sigma reading"
            value={sigma}
            onChange={(e) => setSigma(e.target.value)}
          />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>XRF composition notes</span>
          <input
            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            placeholder="XRF composition notes"
            value={xrf}
            onChange={(e) => setXrf(e.target.value)}
          />
        </label>
      </div>

      <p className="text-xs text-slate-300">
        SG expected {dims.expectedSg.toFixed(2)}
        {dims.measuredSg != null ? ` · measured ${dims.measuredSg.toFixed(4)}` : ""} —{" "}
        <span
          className={
            dims.overallStatus === "FAILED"
              ? "text-rose-300 font-semibold"
              : dims.overallStatus === "WARNING"
                ? "text-amber-300 font-semibold"
                : dims.overallStatus === "INCONCLUSIVE"
                  ? "text-slate-400 font-semibold"
                  : "text-emerald-300 font-semibold"
          }
        >
          {dims.overallStatus === "PASSED"
            ? "within tolerance"
            : dims.overallStatus === "WARNING"
              ? "warning (review wear/magnet)"
              : dims.overallStatus === "INCONCLUSIVE"
                ? "inconclusive (enter measurements)"
                : "out of tolerance"}
        </span>
        {dims.hint ? ` · ${dims.hint}` : ""}
      </p>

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
            measured_sg: dims.measuredSg != null ? dims.measuredSg.toFixed(4) : null,
            dry_weight_g: dryG || null,
            wet_weight_g: wetG || null,
            sg_method: sgMethod,
            magnetic_response: magneticResponse,
            reed_count_measured: reedCount ? Number(reedCount) : null,
            sigma_reading: sigma,
            xrf_composition: xrf ? { notes: xrf } : {},
            notes: dims.hint || (dims.allOk ? "Within published tolerances" : "Out of tolerance"),
          })
        }
      >
        Save hardware / SG log
      </button>

      <p className="text-[10px] text-slate-500">
        Advisory only: physical calculators help screen counterfeits offline but do not replace certified XRF/Sigma or third-party authentication.
      </p>

      <ul className="text-xs text-slate-500 space-y-1">
        {(logsQ.data || []).map((l) => {
          const reeval = (l.evaluated_tolerance_details as Record<string, unknown> | undefined)
            ?.reevaluation as { reason?: string } | undefined;
          return (
            <li key={l.id}>
              {new Date(l.created_at).toLocaleString()} — {l.method} —{" "}
              {l.overall_status || (l.passed ? "pass" : "fail")}
              {reeval?.reason ? ` (${reeval.reason})` : ""}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
