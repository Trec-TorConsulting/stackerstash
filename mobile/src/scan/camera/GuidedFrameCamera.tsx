import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useRef } from 'react';
import { StyleSheet } from 'react-native';
import { scheduleOnRN } from 'react-native-worklets';
import {
  Camera,
  CommonResolutions,
  useCameraDevice,
  useFrameOutput,
  useObjectOutput,
  usePhotoOutput,
  type CameraRef,
  type ScannedCode,
  type ScannedObjectType,
} from 'react-native-vision-camera';
import { analyzeDownsampledLuma, yuvToRgba } from '../assist/liveFrameAnalysis';
import type { SubjectBox as MetricsSubjectBox } from '../assist/cameraMetrics';
import { publishLiveFrame } from '../assist/liveFrameBridge';
import { orientAnalysisGrid } from './orientAnalysisGrid';

const ANALYSIS_W = 160;
const ANALYSIS_H = 120;

export type GuidedCameraHandle = {
  takePictureAsync: () => Promise<{ uri: string; width?: number; height?: number } | undefined>;
  focusToNormalized: (nx: number, ny: number, settle?: 'track' | 'lock') => Promise<void>;
};

export type StillFlashMode = 'off' | 'auto' | 'on';

type GuidedFrameCameraProps = {
  active: boolean;
  torch: boolean;
  zoom: number;
  flashMode?: StillFlashMode;
  onCodeScanned?: (value: string) => void;
};

const SLAB_BARCODE_TYPES: ScannedObjectType[] = [
  'qr',
  'code-128',
  'code-39',
  'data-matrix',
  'pdf-417',
  'ean-13',
  'upc-e',
];

function downsampleLumaPlane(
  bytes: Uint8Array,
  srcW: number,
  srcH: number,
  stride: number,
): number[] {
  'worklet';
  const out = new Array<number>(ANALYSIS_W * ANALYSIS_H);
  for (let y = 0; y < ANALYSIS_H; y++) {
    const sy = Math.min(srcH - 1, Math.floor((y / ANALYSIS_H) * srcH));
    const row = sy * stride;
    for (let x = 0; x < ANALYSIS_W; x++) {
      const sx = Math.min(srcW - 1, Math.floor((x / ANALYSIS_W) * srcW));
      out[y * ANALYSIS_W + x] = bytes[row + sx] ?? 0;
    }
  }
  return out;
}

function downsampleInterleavedChroma(
  bytes: Uint8Array,
  srcW: number,
  srcH: number,
  stride: number,
): { u: number[]; v: number[] } {
  'worklet';
  const u = new Array<number>(ANALYSIS_W * ANALYSIS_H);
  const v = new Array<number>(ANALYSIS_W * ANALYSIS_H);
  for (let y = 0; y < ANALYSIS_H; y++) {
    const sy = Math.min(srcH - 1, Math.floor((y / ANALYSIS_H) * srcH));
    const row = sy * stride;
    for (let x = 0; x < ANALYSIS_W; x++) {
      const sx = Math.min(srcW - 1, Math.floor((x / ANALYSIS_W) * srcW));
      const idx = row + sx * 2;
      u[y * ANALYSIS_W + x] = bytes[idx] ?? 128;
      v[y * ANALYSIS_W + x] = bytes[idx + 1] ?? 128;
    }
  }
  return { u, v };
}

/**
 * Live preview plus a ~10 Hz luma+chroma frame stream. Still capture is a single photo,
 * not a competing still-sample loop.
 */
export const GuidedFrameCamera = forwardRef<GuidedCameraHandle, GuidedFrameCameraProps>(
  function GuidedFrameCamera({ active, torch, zoom, flashMode = 'off', onCodeScanned }, ref) {
    const multiBackDevice = useCameraDevice('back', {
      physicalDevices: ['ultra-wide-angle', 'wide-angle', 'telephoto'],
    });
    const fallbackBackDevice = useCameraDevice('back');
    const backDevice = multiBackDevice ?? fallbackBackDevice;
    const frontDevice = useCameraDevice('front');
    const device = backDevice ?? frontDevice;
    const cameraRef = useRef<CameraRef>(null);
    const flashModeRef = useRef<StillFlashMode>(flashMode);
    flashModeRef.current = flashMode;
    const layout = useRef({ width: 1, height: 1 });
    const prevLuma = useRef<Float32Array | null>(null);
    const prevSubjectBox = useRef<MetricsSubjectBox | null>(null);
    const lastDeliver = useRef(0);
    const lastBarcodeRef = useRef<{ value: string; at: number }>({ value: '', at: 0 });
    const onCodeScannedRef = useRef(onCodeScanned);
    onCodeScannedRef.current = onCodeScanned;
    const objectOutput =
      typeof useObjectOutput === 'function'
        ? // eslint-disable-next-line react-hooks/rules-of-hooks
          useObjectOutput({
            types: SLAB_BARCODE_TYPES,
            onObjectsScanned(objects) {
              const handler = onCodeScannedRef.current;
              if (!handler || !Array.isArray(objects)) return;
              const now = Date.now();
              for (const obj of objects) {
                const val = (obj as ScannedCode)?.value;
                if (typeof val === 'string' && val.trim()) {
                  if (val === lastBarcodeRef.current.value && now - lastBarcodeRef.current.at < 2500) {
                    return;
                  }
                  lastBarcodeRef.current = { value: val, at: now };
                  handler(val.trim());
                  return;
                }
              }
            },
          })
        : null;
    const photoOutput = usePhotoOutput({
      targetResolution: CommonResolutions.UHD_4_3,
      quality: 0.95,
      // Wait for lens AF & exposure to settle cleanly before shutter fires.
      qualityPrioritization: 'quality',
    });
    useEffect(() => {
      void photoOutput.prepareSettings([{ flashMode }]).catch(() => undefined);
    }, [photoOutput, flashMode]);

    useEffect(() => {
      if (!active) {
        prevLuma.current = null;
        prevSubjectBox.current = null;
      }
    }, [active]);

    const deliverLuma = useCallback(
      (
        values: number[],
        width: number,
        height: number,
        uValues?: number[] | null,
        vValues?: number[] | null,
      ) => {
        const now = Date.now();
        if (now - lastDeliver.current < 90) return;
        lastDeliver.current = now;
        const rgba =
          uValues && vValues && uValues.length === values.length && vValues.length === values.length
            ? yuvToRgba(values, uValues, vValues)
            : null;
        const analyzed = analyzeDownsampledLuma(
          values,
          width,
          height,
          prevLuma.current,
          now,
          rgba,
          prevSubjectBox.current,
        );
        prevLuma.current = analyzed.luma;
        prevSubjectBox.current = analyzed.subjectBox;
        publishLiveFrame(analyzed.sample, analyzed.shape, analyzed.overlay, width / Math.max(1, height));
      },
      [],
    );

    const frameOutput = useFrameOutput({
      pixelFormat: 'yuv',
      targetResolution: { width: 320, height: 240 },
      dropFramesWhileBusy: true,
      onFrame(frame) {
        'worklet';
        try {
          const now = Date.now();
          const last = (globalThis as { __stackersFrameMs?: number }).__stackersFrameMs ?? 0;
          if (now - last < 90) return;
          (globalThis as { __stackersFrameMs?: number }).__stackersFrameMs = now;

          let bytes: Uint8Array;
          let srcW: number;
          let srcH: number;
          let stride: number;
          let uGrid: number[] | null = null;
          let vGrid: number[] | null = null;
          if (frame.isPlanar) {
            const planes = frame.getPlanes();
            const plane = planes[0];
            if (!plane) return;
            srcW = plane.width;
            srcH = plane.height;
            stride = plane.bytesPerRow;
            bytes = new Uint8Array(plane.getPixelBuffer());
            if (planes.length >= 3 && planes[1] && planes[2]) {
              const uPlane = planes[1];
              const vPlane = planes[2];
              if (uPlane.width >= 6 && uPlane.height >= 6 && vPlane.width >= 6 && vPlane.height >= 6) {
                uGrid = downsampleLumaPlane(
                  new Uint8Array(uPlane.getPixelBuffer()),
                  uPlane.width,
                  uPlane.height,
                  uPlane.bytesPerRow,
                );
                vGrid = downsampleLumaPlane(
                  new Uint8Array(vPlane.getPixelBuffer()),
                  vPlane.width,
                  vPlane.height,
                  vPlane.bytesPerRow,
                );
              }
            } else if (planes.length === 2 && planes[1]) {
              const uvPlane = planes[1];
              if (uvPlane.width >= 6 && uvPlane.height >= 6) {
                const uv = downsampleInterleavedChroma(
                  new Uint8Array(uvPlane.getPixelBuffer()),
                  uvPlane.width,
                  uvPlane.height,
                  uvPlane.bytesPerRow,
                );
                uGrid = uv.u;
                vGrid = uv.v;
              }
            }
          } else {
            srcW = frame.width;
            srcH = frame.height;
            stride = Math.max(frame.bytesPerRow, frame.width);
            bytes = new Uint8Array(frame.getPixelBuffer());
          }
          if (srcW < 12 || srcH < 12) return;
          const grid = downsampleLumaPlane(bytes, srcW, srcH, stride);
          const oriented = orientAnalysisGrid(
            grid,
            ANALYSIS_W,
            ANALYSIS_H,
            frame.orientation,
            frame.isMirrored,
          );
          const orientedU = uGrid
            ? orientAnalysisGrid(uGrid, ANALYSIS_W, ANALYSIS_H, frame.orientation, frame.isMirrored).values
            : null;
          const orientedV = vGrid
            ? orientAnalysisGrid(vGrid, ANALYSIS_W, ANALYSIS_H, frame.orientation, frame.isMirrored).values
            : null;
          scheduleOnRN(
            deliverLuma,
            oriented.values,
            oriented.width,
            oriented.height,
            orientedU,
            orientedV,
          );
        } finally {
          frame.dispose();
        }
      },
    });

    useImperativeHandle(ref, () => ({
      async takePictureAsync() {
        const photo = await photoOutput.capturePhotoToFile({ flashMode: flashModeRef.current }, {});
        const path = photo.filePath;
        const uri = path.startsWith('file://') ? path : `file://${path}`;
        return { uri, width: photo.width, height: photo.height };
      },
      async focusToNormalized(nx: number, ny: number, settle: 'track' | 'lock' = 'track') {
        const x = Math.max(0, Math.min(layout.current.width, nx * layout.current.width));
        const y = Math.max(0, Math.min(layout.current.height, ny * layout.current.height));
        await cameraRef.current?.focusTo(
          { x, y },
          settle === 'lock'
            ? {
                modes: ['AE', 'AF'],
                responsiveness: 'snappy',
                adaptiveness: 'locked',
                autoResetAfter: null,
              }
            : { modes: ['AE', 'AF'], responsiveness: 'snappy', adaptiveness: 'continuous' },
        );
      },
    }));

    if (!device || !active) return null;

    return (
      <Camera
        ref={cameraRef}
        style={StyleSheet.absoluteFill}
        isActive={active}
        device={device}
        orientationSource="interface"
        outputs={objectOutput ? [frameOutput, photoOutput, objectOutput] : [frameOutput, photoOutput]}
        zoom={zoom}
        torchMode={torch ? 'on' : 'off'}
        enableNativeTapToFocusGesture
        onLayout={(event) => {
          layout.current = {
            width: event.nativeEvent.layout.width,
            height: event.nativeEvent.layout.height,
          };
        }}
      />
    );
  },
);
