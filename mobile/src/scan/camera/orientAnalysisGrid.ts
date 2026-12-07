export type AnalysisOrientation = 'up' | 'right' | 'down' | 'left';

export type OrientedGrid = {
  values: number[];
  width: number;
  height: number;
};

/**
 * Counter-rotate a row-major luma grid so it matches the camera preview.
 * `orientation` is how the pixel buffer is rotated relative to that preview:
 * `'right'` means the pixels are already +90° from upright.
 * `mirrored` flips the upright grid on X so a mirrored preview stays aligned.
 */
export function orientAnalysisGrid(
  values: ArrayLike<number>,
  width: number,
  height: number,
  orientation: AnalysisOrientation,
  mirrored = false,
): OrientedGrid {
  'worklet';
  let upright: OrientedGrid;
  if (orientation === 'down') {
    const out = new Array<number>(width * height);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        out[(height - 1 - y) * width + (width - 1 - x)] = values[y * width + x] ?? 0;
      }
    }
    upright = { values: out, width, height };
  } else if (orientation === 'right') {
    const dstW = height;
    const dstH = width;
    const out = new Array<number>(dstW * dstH);
    for (let uy = 0; uy < dstH; uy++) {
      for (let ux = 0; ux < dstW; ux++) {
        const sx = width - 1 - uy;
        const sy = ux;
        out[uy * dstW + ux] = values[sy * width + sx] ?? 0;
      }
    }
    upright = { values: out, width: dstW, height: dstH };
  } else if (orientation === 'left') {
    const dstW = height;
    const dstH = width;
    const out = new Array<number>(dstW * dstH);
    for (let uy = 0; uy < dstH; uy++) {
      for (let ux = 0; ux < dstW; ux++) {
        const sx = uy;
        const sy = height - 1 - ux;
        out[uy * dstW + ux] = values[sy * width + sx] ?? 0;
      }
    }
    upright = { values: out, width: dstW, height: dstH };
  } else {
    const out = new Array<number>(width * height);
    for (let i = 0; i < width * height; i++) out[i] = values[i] ?? 0;
    upright = { values: out, width, height };
  }

  if (!mirrored) return upright;
  const { values: src, width: w, height: h } = upright;
  const flipped = new Array<number>(w * h);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      flipped[y * w + (w - 1 - x)] = src[y * w + x] ?? 0;
    }
  }
  return { values: flipped, width: w, height: h };
}
