export type CropAspect = 'free' | '1:1' | '4:3' | '3:4' | '16:9';

export const CROP_ASPECTS: CropAspect[] = ['free', '1:1', '4:3', '3:4', '16:9'];

export interface CropState {
  width: number;
  height: number;
  rotation: 0 | 90 | 180 | 270;
  aspect: CropAspect;
  /** 1 = no extra zoom; larger values tighten the crop window. */
  zoom: number;
  /** Normalised pan inside the available slack, -1 (left/top) .. 1 (right/bottom). */
  offsetX: number;
  offsetY: number;
}

export interface CropRect {
  originX: number;
  originY: number;
  width: number;
  height: number;
}

export function aspectRatioValue(aspect: CropAspect): number | null {
  if (aspect === 'free') return null;
  const [w, h] = aspect.split(':').map(Number);
  return w / h;
}

export function rotatedSize(width: number, height: number, rotation: number) {
  const swap = rotation === 90 || rotation === 270;
  return { width: swap ? height : width, height: swap ? width : height };
}

/** Crop rectangle in the coordinate space of the *rotated* image. */
export function computeCropRect(state: CropState): CropRect {
  const { width: rw, height: rh } = rotatedSize(state.width, state.height, state.rotation);
  const ratio = aspectRatioValue(state.aspect) ?? rw / rh;
  let cw: number;
  let ch: number;
  if (rw / rh > ratio) {
    ch = rh;
    cw = rh * ratio;
  } else {
    cw = rw;
    ch = rw / ratio;
  }
  const zoom = Math.max(1, state.zoom);
  cw = Math.max(1, Math.floor(cw / zoom));
  ch = Math.max(1, Math.floor(ch / zoom));
  cw = Math.min(cw, rw);
  ch = Math.min(ch, rh);
  const slackX = rw - cw;
  const slackY = rh - ch;
  const clamp = (v: number) => Math.max(-1, Math.min(1, v));
  const originX = Math.round((slackX / 2) * (1 + clamp(state.offsetX)));
  const originY = Math.round((slackY / 2) * (1 + clamp(state.offsetY)));
  return {
    originX: Math.max(0, Math.min(originX, rw - cw)),
    originY: Math.max(0, Math.min(originY, rh - ch)),
    width: cw,
    height: ch,
  };
}
