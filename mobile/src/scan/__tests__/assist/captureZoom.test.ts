import { recommendOpticalZoom } from '../../assist/captureZoom';
import type { GuidedFrameSample } from '../../assist/guidedLock';

function sample(partial: Partial<GuidedFrameSample> & Pick<GuidedFrameSample, 'box'>): GuidedFrameSample {
  return {
    timestampMs: 1_000,
    shapeConfidence: 0.9,
    sharpness: 0.4,
    luma: 0.5,
    ...partial,
  };
}

describe('recommendOpticalZoom', () => {
  it('zooms a small centered coin from 1x to 2x', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.35, y: 0.38, width: 0.3, height: 0.22 }, sharpness: 0.5 }),
      ),
    ).toBe(2);
  });

  it('zooms a soft coin that already sits in the brackets', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({
          box: { x: 0.28, y: 0.3, width: 0.44, height: 0.4 },
          sharpness: 0.1,
        }),
      ),
    ).toBe(2);
  });

  it('does not zoom a soft wide note just for softness', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({
          box: { x: 0.12, y: 0.32, width: 0.76, height: 0.36 },
          sharpness: 0.1,
        }),
      ),
    ).toBeNull();
  });

  it('zooms a medium coin whose face is still soft at 1x', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.25, y: 0.3, width: 0.5, height: 0.4 }, sharpness: 0.3 }),
      ),
    ).toBe(2);
  });

  it('holds zoom when a soft coin already fills the frame', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.15, y: 0.22, width: 0.7, height: 0.55 }, sharpness: 0.12 }),
      ),
    ).toBeNull();
  });

  it('holds 1x when the coin is sharp and large enough', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.22, y: 0.26, width: 0.56, height: 0.48 }, sharpness: 0.6 }),
      ),
    ).toBeNull();
  });

  it('zooms a small subject that is only mildly off-center', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.14, y: 0.4, width: 0.22, height: 0.2 }, sharpness: 0.5 }),
      ),
    ).toBe(2);
  });

  it('does not zoom a subject that is nearly off the frame', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.02, y: 0.4, width: 0.14, height: 0.14 }, sharpness: 0.1 }),
      ),
    ).toBeNull();
  });

  it('zooms a small trading card so the user does not walk the phone closer', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({
          box: { x: 0.32, y: 0.28, width: 0.28, height: 0.4 },
          sharpness: 0.55,
        }),
      ),
    ).toBe(2);
  });

  it('tries 2x when a soft centered coin is marked as cut off', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({
          box: { x: 0.18, y: 0, width: 0.6, height: 0.5 },
          edgeClipped: true,
          sharpness: 0.08,
        }),
      ),
    ).toBe(2);
  });

  it('zooms out when the item is cut off', () => {
    expect(
      recommendOpticalZoom(
        2,
        sample({
          box: { x: 0.1, y: 0.2, width: 0.7, height: 0.5 },
          edgeClipped: true,
          sharpness: 0.5,
        }),
      ),
    ).toBe(1);
  });

  it('uses 3x only when a tiny coin-like subject is still tiny at 2x', () => {
    expect(
      recommendOpticalZoom(
        2,
        sample({ box: { x: 0.4, y: 0.42, width: 0.2, height: 0.18 }, sharpness: 0.5 }),
      ),
    ).toBe(3);
  });

  it('does not push a small card to 3x', () => {
    expect(
      recommendOpticalZoom(
        2,
        sample({ box: { x: 0.38, y: 0.35, width: 0.22, height: 0.32 }, sharpness: 0.5 }),
      ),
    ).toBeNull();
  });

  it('does not go to 3x just because 2x is soft', () => {
    expect(
      recommendOpticalZoom(
        2,
        sample({ box: { x: 0.3, y: 0.32, width: 0.4, height: 0.3 }, sharpness: 0.08 }),
      ),
    ).toBeNull();
  });
});
