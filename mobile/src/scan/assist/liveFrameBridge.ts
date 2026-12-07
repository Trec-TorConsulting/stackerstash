import type { GuidedFrameSample, ScanShapeMode, SubjectBox } from './guidedLock';

export type LiveFrameListener = (
  sample: GuidedFrameSample,
  shape: ScanShapeMode,
  overlay: SubjectBox | null,
  frameAspect?: number,
) => void;

const listeners = new Set<LiveFrameListener>();

export function subscribeLiveFrames(listener: LiveFrameListener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Publish one analyzed camera frame. Tests and the Vision Camera worklet bridge both call this. */
export function publishLiveFrame(
  sample: GuidedFrameSample,
  shape: ScanShapeMode,
  overlay: SubjectBox | null = sample.box,
  frameAspect = 4 / 3,
): void {
  listeners.forEach((listener) => {
    listener(sample, shape, overlay, frameAspect);
  });
}
