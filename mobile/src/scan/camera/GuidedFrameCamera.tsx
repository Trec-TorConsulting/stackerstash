import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useRef } from 'react';
import { StyleSheet } from 'react-native';
import { scheduleOnRN } from 'react-native-worklets';
import {
  Camera,
  CommonResolutions,
  useCameraDevice,
  useFrameOutput,
  usePhotoOutput,
  type CameraRef,
} from 'react-native-vision-camera';
import { analyzeDownsampledLuma } from '../assist/liveFrameAnalysis';
import { publishLiveFrame } from '../assist/liveFrameBridge';
import { orientAnalysisGrid } from './orientAnalysisGrid';

const ANALYSIS_W = 96;
const ANALYSIS_H = 72;

export type GuidedCameraHandle = {
  takePictureAsync: () => Promise<{ uri: string; width?: number; height?: number } | undefined>;
  focusToNormalized: (nx: number, ny: number, settle?: 'track' | 'lock') => Promise<void>;
};

type GuidedFrameCameraProps = {
  active: boolean;
  torch: boolean;
  zoom: number;
};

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

/**
 * Live preview plus a ~10 Hz luma frame stream. Still capture is a single photo,
 * not a competing still-sample loop.
 */
export const GuidedFrameCamera = forwardRef<GuidedCameraHandle, GuidedFrameCameraProps>(
  function GuidedFrameCamera({ active, torch, zoom }, ref) {
    const backDevice = useCameraDevice('back');
    const frontDevice = useCameraDevice('front');
    const device = backDevice ?? frontDevice;
    const cameraRef = useRef<CameraRef>(null);
    const layout = useRef({ width: 1, height: 1 });
    const prevLuma = useRef<Float32Array | null>(null);
    const lastDeliver = useRef(0);
    const photoOutput = usePhotoOutput({
      targetResolution: CommonResolutions.UHD_4_3,
      quality: 0.95,
      // 'quality' waits until the lens and exposure fully settle. After a flip
      // that wait is the long pause between a green lock and the shutter.
      qualityPrioritization: 'balanced',
    });
    useEffect(() => {
      void photoOutput.prepareSettings([{ flashMode: 'off' }]).catch(() => undefined);
    }, [photoOutput]);

    const deliverLuma = useCallback((values: number[], width: number, height: number) => {
      const now = Date.now();
      if (now - lastDeliver.current < 90) return;
      lastDeliver.current = now;
      const analyzed = analyzeDownsampledLuma(values, width, height, prevLuma.current, now);
      prevLuma.current = analyzed.luma;
      publishLiveFrame(analyzed.sample, analyzed.shape, analyzed.overlay, width / Math.max(1, height));
    }, []);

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
          if (frame.isPlanar) {
            const plane = frame.getPlanes()[0];
            if (!plane) return;
            srcW = plane.width;
            srcH = plane.height;
            stride = plane.bytesPerRow;
            bytes = new Uint8Array(plane.getPixelBuffer());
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
          scheduleOnRN(deliverLuma, oriented.values, oriented.width, oriented.height);
        } finally {
          frame.dispose();
        }
      },
    });

    useImperativeHandle(ref, () => ({
      async takePictureAsync() {
        const photo = await photoOutput.capturePhotoToFile({ flashMode: 'off' }, {});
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
        outputs={[frameOutput, photoOutput]}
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
