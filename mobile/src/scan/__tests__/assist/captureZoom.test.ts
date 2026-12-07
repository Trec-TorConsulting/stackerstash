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
        sample({ box: { x: 0.25, y: 0.3, width: 0.5, height: 0.4 }, sharpness: 0.6 }),
      ),
    ).toBeNull();
  });

  it('does not zoom into an off-center subject', () => {
    expect(
      recommendOpticalZoom(
        1,
        sample({ box: { x: 0.08, y: 0.4, width: 0.18, height: 0.18 }, sharpness: 0.1 }),
      ),
    ).toBeNull();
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

  it('uses 3x only when 2x still leaves the item tiny', () => {
    expect(
      recommendOpticalZoom(
        2,
        sample({ box: { x: 0.4, y: 0.42, width: 0.2, height: 0.16 }, sharpness: 0.5 }),
      ),
    ).toBe(3);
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
