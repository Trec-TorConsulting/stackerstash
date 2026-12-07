import { mapFrameBoxToView } from '../../camera/previewMapping';

describe('mapFrameBoxToView', () => {
  const view = { width: 390, height: 844 };

  it('keeps the frame center on the preview center', () => {
    const mapped = mapFrameBoxToView({ x: 0.5, y: 0.5, width: 0, height: 0 }, view.width, view.height);
    expect(mapped.x).toBeCloseTo(view.width / 2, 4);
    expect(mapped.y).toBeCloseTo(view.height / 2, 4);
  });

  it('covers the portrait preview and crops the sides of a 4:3 frame', () => {
    const mapped = mapFrameBoxToView({ x: 0, y: 0, width: 1, height: 1 }, view.width, view.height);
    expect(mapped.y).toBeCloseTo(0, 4);
    expect(mapped.height).toBeCloseTo(view.height, 4);
    expect(mapped.x).toBeLessThan(0);
    expect(mapped.x + mapped.width).toBeGreaterThan(view.width);
  });
});
