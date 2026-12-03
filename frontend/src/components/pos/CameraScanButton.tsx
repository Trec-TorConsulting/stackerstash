import { useEffect, useRef, useState } from "react";
import { Camera } from "lucide-react";
import { BTN_SECONDARY } from "./posUi";

interface DetectorLike {
  detect: (source: HTMLVideoElement) => Promise<Array<{ rawValue: string }>>;
}
type DetectorCtor = new (opts?: { formats?: string[] }) => DetectorLike;

function getDetectorCtor(): DetectorCtor | null {
  const ctor = (globalThis as unknown as { BarcodeDetector?: DetectorCtor }).BarcodeDetector;
  return typeof ctor === "function" ? ctor : null;
}

/** Camera barcode/QR scanner (Barcode Detection API). Renders nothing where unsupported; USB scanners still type into the input. */
export function CameraScanButton({ onCode }: { onCode: (code: string) => void }) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const Ctor = getDetectorCtor() as DetectorCtor;
    let stopped = false;
    let stream: MediaStream | null = null;
    let timer: ReturnType<typeof setInterval> | undefined;
    const stop = () => {
      stopped = true;
      if (timer) clearInterval(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "environment" } })
      .then((s) => {
        if (stopped) {
          s.getTracks().forEach((t) => t.stop());
          return;
        }
        stream = s;
        const video = videoRef.current;
        if (video) {
          video.srcObject = s;
          void video.play?.();
        }
        const detector = new Ctor({ formats: ["qr_code", "code_128", "ean_13", "upc_a"] });
        timer = setInterval(async () => {
          if (!videoRef.current) return;
          try {
            const found = await detector.detect(videoRef.current);
            if (found.length > 0 && !stopped) {
              onCode(found[0].rawValue);
              setOpen(false);
            }
          } catch {
            // ignore transient detection errors
          }
        }, 300);
      })
      .catch(() => setError("Camera unavailable. Use a USB scanner or type the SKU."));
    return stop;
  }, [open, onCode]);

  if (!getDetectorCtor()) return null;
  return (
    <>
      <button type="button" className={BTN_SECONDARY} onClick={() => { setError(""); setOpen((v) => !v); }}>
        <Camera className="inline h-3.5 w-3.5 mr-1" />
        {open ? "Stop camera" : "Scan with camera"}
      </button>
      {open && (
        <div className="w-full space-y-1">
          <video ref={videoRef} aria-label="Scanner preview" muted playsInline className="w-full max-w-xs rounded-xl bg-black" />
        </div>
      )}
      {error && (
        <p role="alert" className="text-xs text-red-400">
          {error}
        </p>
      )}
    </>
  );
}
