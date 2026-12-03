import { useCallback, useState } from "react";

type BleScaleState = {
  supported: boolean;
  connected: boolean;
  weightG: number | null;
  error: string | null;
};

/**
 * Web Bluetooth BLE scale reader with graceful fallback when unsupported.
 * Many consumer scales use proprietary GATT; this probes common weight characteristics
 * and falls back to a manual entry hint when the device is unavailable.
 */
export function useBleScale() {
  const supported = typeof navigator !== "undefined" && "bluetooth" in navigator;
  const [state, setState] = useState<BleScaleState>({
    supported,
    connected: false,
    weightG: null,
    error: null,
  });

  const connect = useCallback(async () => {
    if (!supported) {
      setState((s) => ({
        ...s,
        error: "Web Bluetooth is not supported in this browser. Enter weight manually.",
      }));
      return null;
    }
    try {
      // @ts-expect-error Web Bluetooth typings vary by TS lib
      const device = await navigator.bluetooth.requestDevice({
        acceptAllDevices: true,
        optionalServices: ["weight_scale", "0000181d-0000-1000-8000-00805f9b34fb"],
      });
      const server = await device.gatt?.connect();
      if (!server) throw new Error("GATT connect failed");
      setState((s) => ({ ...s, connected: true, error: null }));
      // Best-effort: try weight scale service; otherwise leave weight null for manual entry.
      try {
        const service = await server.getPrimaryService("weight_scale");
        const characteristic = await service.getCharacteristic("weight_measurement");
        const value = await characteristic.readValue();
        // IEEE 11073 float-ish simplification: treat first 2 bytes as grams * 10
        const raw = value.getUint16(1, true);
        const grams = raw / 10;
        setState((s) => ({ ...s, weightG: grams, connected: true, error: null }));
        return grams;
      } catch {
        setState((s) => ({
          ...s,
          connected: true,
          error: "Scale connected but weight characteristic unavailable — enter grams manually.",
        }));
        return null;
      }
    } catch (err) {
      setState((s) => ({
        ...s,
        connected: false,
        error: err instanceof Error ? err.message : "Bluetooth scale connection failed",
      }));
      return null;
    }
  }, [supported]);

  const setManualWeight = useCallback((grams: number) => {
    setState((s) => ({ ...s, weightG: grams, error: null }));
  }, []);

  return { ...state, connect, setManualWeight };
}
