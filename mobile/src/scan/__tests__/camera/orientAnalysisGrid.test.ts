import { orientAnalysisGrid } from '../../camera/orientAnalysisGrid';

/** 3×2 upright grid: [1, 2, 3, 4, 5, 6] */
const upright = [1, 2, 3, 4, 5, 6];

describe('orientAnalysisGrid', () => {
  it('leaves an upright buffer unchanged', () => {
    const oriented = orientAnalysisGrid(upright, 3, 2, 'up');
    expect(oriented).toEqual({ values: upright, width: 3, height: 2 });
  });

  it('undoes a 180° buffer', () => {
    const oriented = orientAnalysisGrid([6, 5, 4, 3, 2, 1], 3, 2, 'down');
    expect(oriented).toEqual({ values: upright, width: 3, height: 2 });
  });

  it('undoes a +90° buffer into a portrait grid', () => {
    const clockwise = [4, 1, 5, 2, 6, 3];
    const oriented = orientAnalysisGrid(clockwise, 2, 3, 'right');
    expect(oriented).toEqual({ values: upright, width: 3, height: 2 });
  });

  it('undoes a -90° buffer', () => {
    const counterClockwise = [3, 6, 2, 5, 1, 4];
    const oriented = orientAnalysisGrid(counterClockwise, 2, 3, 'left');
    expect(oriented).toEqual({ values: upright, width: 3, height: 2 });
  });

  it('mirrors the upright grid to match a mirrored preview', () => {
    const oriented = orientAnalysisGrid(upright, 3, 2, 'up', true);
    expect(oriented).toEqual({ values: [3, 2, 1, 6, 5, 4], width: 3, height: 2 });
  });
});
