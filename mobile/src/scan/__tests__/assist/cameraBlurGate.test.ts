import React from 'react';
import { render } from '@testing-library/react-native';
import { useCameraDevice, usePhotoOutput } from 'react-native-vision-camera';
import { evaluateFrameMetrics } from '../../assist/cameraMetrics';
import { GuidedFrameCamera } from '../../camera/GuidedFrameCamera';

/**
 * Build a centered circular coin inside a crisp dark plastic capsule ring.
 * When blurCoinCore is true, the engraved coin lines inside the coin center are
 * replaced with low-frequency bokeh gradients while the black capsule ring stays sharp.
 */
function buildCapsuleLumaFrame(width: number, height: number, blurCoinCore: boolean): Float32Array {
  const luma = new Float32Array(width * height);
  const cx = width / 2;
  const cy = height / 2;
  const outerR = Math.min(width, height) * 0.34;
  const innerR = Math.min(width, height) * 0.25;

  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const dist = Math.hypot(x - cx, y - cy);
      let val = 235; // clean background
      if (dist <= outerR && dist > innerR) {
        // High-contrast dark plastic capsule rim
        val = 18;
      } else if (dist <= innerR) {
        if (blurCoinCore) {
          // Smooth out-of-focus bokeh blob with zero sharp interior edges
          val = 165 - (dist / innerR) * 18;
        } else {
          // Crisp struck coin relief detail inside core
          val = (x % 2 === 0 ? 195 : 135) + (y % 3 === 0 ? 20 : -15);
        }
      }
      luma[y * width + x] = Math.max(0, Math.min(255, val));
    }
  }
  return luma;
}

describe('camera interior blur gate & macro device configuration', () => {
  beforeEach(() => {
    (useCameraDevice as jest.Mock).mockClear();
    (usePhotoOutput as jest.Mock).mockClear();
  });

  it('flags bokeh coin interior even when outer black capsule rim is crisp', () => {
    const W = 160;
    const H = 120;
    const sharpFrame = buildCapsuleLumaFrame(W, H, false);
    const blurryFrame = buildCapsuleLumaFrame(W, H, true);

    const sharpRes = evaluateFrameMetrics(sharpFrame, sharpFrame, W, H, 1);
    const blurryRes = evaluateFrameMetrics(blurryFrame, blurryFrame, W, H, 1);

    expect(sharpRes.hasSubject).toBe(true);
    expect(sharpRes.quality.isGood).toBe(true);

    expect(blurryRes.hasSubject).toBe(true);
    expect(blurryRes.quality.isGood).toBe(false);
    expect(blurryRes.quality.label.toLowerCase()).toContain('focus');
  });

  it('requests multi-camera macro lenses and quality prioritization in GuidedFrameCamera', async () => {
    await render(React.createElement(GuidedFrameCamera, { active: true, torch: false, zoom: 1 }));

    expect(useCameraDevice).toHaveBeenCalledWith('back', {
      physicalDevices: ['ultra-wide-angle', 'wide-angle', 'telephoto'],
    });
    expect(useCameraDevice).toHaveBeenCalledWith('back');
    expect(usePhotoOutput).toHaveBeenCalledWith(
      expect.objectContaining({
        qualityPrioritization: 'quality',
      }),
    );
  });
});
