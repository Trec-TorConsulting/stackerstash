import { analyzeDownsampledLuma } from '../../assist/liveFrameAnalysis';
import { advanceGuidedLock, createInitialGuidedLockState } from '../../assist/guidedLock';

const WIDTH = 96;
const HEIGHT = 72;

function paint(inside: (x: number, y: number) => boolean): number[] {
  const values = new Array<number>(WIDTH * HEIGHT);
  for (let y = 0; y < HEIGHT; y += 1) {
    for (let x = 0; x < WIDTH; x += 1) {
      if (!inside(x, y)) {
        values[y * WIDTH + x] = 28;
      } else {
        values[y * WIDTH + x] = (x + y) % 2 === 0 ? 220 : 60;
      }
    }
  }
  return values;
}

describe('analyzeDownsampledLuma', () => {
  it('measures sharpness on the coin face, not its rim', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(30);
    for (let y = 0; y < HEIGHT; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) {
        const dist = Math.hypot(x - 48, y - 36);
        if (dist <= 14) values[y * WIDTH + x] = 160;
        else if (dist <= 20) values[y * WIDTH + x] = (x + y) % 2 === 0 ? 40 : 220;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.overlay).not.toBeNull();
    expect(analyzed.sample.sharpness).toBeLessThan(0.22);
  });

  it('does not call a large centered coin a hand', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(24);
    for (let y = 0; y < HEIGHT; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) {
        if ((x - 48) ** 2 + (y - 36) ** 2 <= 36 ** 2) {
          values[y * WIDTH + x] = (x + y) % 2 === 0 ? 210 : 80;
        }
      }
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.sample.handInFrame).not.toBe(true);
  });

  it('does not call a bill that touches the frame a hand', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(18);
    for (let y = 48; y < HEIGHT; y += 1) {
      for (let x = 4; x < WIDTH - 4; x += 1) {
        values[y * WIDTH + x] = (x + y) % 3 === 0 ? 220 : 90;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.shape).toBe('note');
    expect(analyzed.sample.handInFrame).not.toBe(true);
  });

  it('does not call a long side cable a hand', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(22);
    for (let y = 18; y <= 54; y += 1) {
      for (let x = 28; x <= 68; x += 1) values[y * WIDTH + x] = 200;
    }
    // Horizontal cord from the left wall past mid-frame — clutter, not a finger.
    for (let y = 50; y <= 54; y += 1) {
      for (let x = 0; x <= 55; x += 1) values[y * WIDTH + x] = 160;
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.sample.handInFrame).not.toBe(true);
  });

  it('does not lock while fingers reach in from the frame edge', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(30);
    // Coin sits lower so a top-edge finger stays a separate component.
    for (let y = 0; y < HEIGHT; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) {
        if ((x - 48) ** 2 + (y - 50) ** 2 <= 14 ** 2) values[y * WIDTH + x] = 200;
      }
    }
    // Narrow finger from the top edge — clears the raised hand-area floor.
    for (let y = 0; y < 20; y += 1) {
      for (let x = 38; x <= 46; x += 1) values[y * WIDTH + x] = 170;
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.sample.handInFrame).toBe(true);
    let state = createInitialGuidedLockState();
    for (let i = 0; i < 8; i += 1) {
      state = advanceGuidedLock(state, analyzed.sample, analyzed.shape);
    }
    expect(state.completed).toBe(false);
    expect(state.guidance).toMatch(/fingers/i);
  });

  it('returns no subject on a flat frame', () => {
    const values = new Array(WIDTH * HEIGHT).fill(40);
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1);
    expect(analyzed.overlay).toBeNull();
    expect(analyzed.sample.box).toBeNull();
    expect(analyzed.shape).toBe('coin');
  });

  it('ignores sparse cable-like clutter that would false-lock green', () => {
    const values = new Array(WIDTH * HEIGHT).fill(36);
    // Thin diagonal streak — high bbox, low fill (desk cable / wall cord).
    for (let i = 0; i < 70; i += 1) {
      const x = 20 + Math.floor(i * 0.7);
      const y = 10 + Math.floor(i * 0.55);
      if (x >= 0 && x < WIDTH && y >= 0 && y < HEIGHT) values[y * WIDTH + x] = 180;
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1);
    expect(analyzed.overlay).toBeNull();
    expect(analyzed.sample.box).toBeNull();
  });

  it.each([
    [
      'coin',
      (x: number, y: number) => (x - 48) ** 2 + (y - 36) ** 2 <= 22 ** 2,
    ],
    [
      'note',
      (x: number, y: number) => x >= 12 && x <= 84 && y >= 21 && y <= 51,
    ],
    [
      'card',
      (x: number, y: number) => x >= 28 && x <= 68 && y >= 10 && y <= 62,
    ],
    [
      'slab',
      (x: number, y: number) => x >= 26 && x <= 70 && y >= 14 && y <= 64,
    ],
  ] as const)('classifies a centered %s and can advance the lock', (shape, inside) => {
    const values = paint(inside);
    let prev: Float32Array | null = null;
    let state = createInitialGuidedLockState();
    let analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    for (let i = 0; i < 8; i += 1) {
      analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, prev, 1_000 + i * 100);
      prev = analyzed.luma;
      state = advanceGuidedLock(state, analyzed.sample, analyzed.shape);
    }
    expect(analyzed.shape).toBe(shape);
    expect(analyzed.overlay).toEqual(
      expect.objectContaining({
        x: expect.any(Number),
        y: expect.any(Number),
        width: expect.any(Number),
        height: expect.any(Number),
      }),
    );
    expect(analyzed.overlay!.x).toBeGreaterThanOrEqual(0);
    expect(analyzed.overlay!.y).toBeGreaterThanOrEqual(0);
    expect(analyzed.overlay!.x + analyzed.overlay!.width).toBeLessThanOrEqual(1.01);
    expect(analyzed.overlay!.y + analyzed.overlay!.height).toBeLessThanOrEqual(1.01);
    expect(state.progress).toBeGreaterThan(0);
  });

  it('classifies a dark coin inside a bright square holder as a coin', () => {
    const width = 96;
    const height = 72;
    const values = new Array<number>(width * height).fill(30);
    for (let y = 16; y <= 56; y += 1) {
      for (let x = 28; x <= 68; x += 1) values[y * width + x] = 210;
    }
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        if ((x - 48) ** 2 + (y - 36) ** 2 <= 12 ** 2) values[y * width + x] = 80;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.overlay).not.toBeNull();
    expect(analyzed.overlay!.width).toBeLessThan(0.4);
  });

  it('classifies a cent close in brightness to a square holder as a coin', () => {
    const width = 96;
    const height = 72;
    const values = new Array<number>(width * height).fill(30);
    for (let y = 16; y <= 56; y += 1) {
      for (let x = 28; x <= 68; x += 1) values[y * width + x] = 210;
    }
    // Twelve steps under the cardboard — below the old 28-luma disk cut.
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        if ((x - 48) ** 2 + (y - 36) ** 2 <= 12 ** 2) values[y * width + x] = 198;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.overlay).not.toBeNull();
    expect(analyzed.overlay!.width).toBeLessThan(0.4);
    expect(analyzed.overlay!.height).toBeLessThan(0.5);
    expect(analyzed.overlay!.x + analyzed.overlay!.width / 2).toBeGreaterThan(0.4);
    expect(analyzed.overlay!.x + analyzed.overlay!.width / 2).toBeLessThan(0.6);
  });

  it('ignores a bright strip on the top edge and keeps the coin', () => {
    const values = paint((x, y) => (x - 48) ** 2 + (y - 40) ** 2 <= 16 ** 2);
    for (let y = 0; y < 5; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) values[y * WIDTH + x] = 245;
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.overlay).not.toBeNull();
    expect(analyzed.overlay!.y).toBeGreaterThan(0.15);
  });

  it('does not treat a bright strip on the frame edge as the item', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(30);
    for (let y = 0; y < 5; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) values[y * WIDTH + x] = 240;
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.overlay).toBeNull();
    expect(analyzed.sample.box).toBeNull();
  });

  it('follows a bright centered coin when a dimmer region touches the frame', () => {
    const values = new Array<number>(WIDTH * HEIGHT).fill(24);
    for (let y = 0; y < 28; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) values[y * WIDTH + x] = 70;
    }
    for (let y = 0; y < HEIGHT; y += 1) {
      for (let x = 0; x < WIDTH; x += 1) {
        if ((x - 48) ** 2 + (y - 40) ** 2 <= 16 ** 2) values[y * WIDTH + x] = 210;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.overlay).not.toBeNull();
    expect(analyzed.overlay!.y).toBeGreaterThan(0.08);
    expect(analyzed.sample.edgeClipped).not.toBe(true);
  });

  it('does not lock a coin that is cut off by the frame', () => {
    const values = paint((x, y) => (x - 4) ** 2 + (y - 36) ** 2 <= 22 ** 2);
    let prev: Float32Array | null = null;
    let state = createInitialGuidedLockState();
    let analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, null, 1_000);
    for (let i = 0; i < 8; i += 1) {
      analyzed = analyzeDownsampledLuma(values, WIDTH, HEIGHT, prev, 1_000 + i * 100);
      prev = analyzed.luma;
      state = advanceGuidedLock(state, analyzed.sample, analyzed.shape);
    }
    expect(analyzed.sample.edgeClipped).toBe(true);
    expect(state.gates.framing).toBe(false);
    expect(state.completed).toBe(false);
    expect(state.guidance).toMatch(/inside the frame/i);
  });

  it('does not treat a soft card as sharp enough to lock', () => {
    const width = 72;
    const height = 96;
    const values = new Array<number>(width * height).fill(40);
    for (let y = 28; y <= 74; y += 1) {
      for (let x = 20; x <= 52; x += 1) values[y * width + x] = 150;
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.sample.sharpness).toBeLessThan(0.22);
  });

  it('keeps a card when a dim halo would otherwise measure as a slab', () => {
    const width = 72;
    const height = 96;
    const values = new Array<number>(width * height).fill(28);
    for (let y = 18; y <= 81; y += 1) {
      for (let x = 20; x <= 52; x += 1) values[y * width + x] = 90;
    }
    for (let y = 30; y <= 75; y += 1) {
      for (let x = 20; x <= 52; x += 1) values[y * width + x] = 220;
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('card');
  });

  it('keeps a bright card inside a large lit mat', () => {
    const width = 72;
    const height = 96;
    const values = new Array<number>(width * height).fill(40);
    for (let y = 15; y <= 82; y += 1) {
      for (let x = 1; x <= 70; x += 1) values[y * width + x] = 95;
    }
    for (let y = 30; y <= 72; y += 1) {
      for (let x = 20; x <= 48; x += 1) {
        values[y * width + x] = (x + y) % 2 === 0 ? 220 : 180;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('card');
  });

  it('keeps a bright coin inside a large lit mat', () => {
    const width = 72;
    const height = 96;
    const values = new Array<number>(width * height).fill(40);
    for (let y = 15; y <= 82; y += 1) {
      for (let x = 1; x <= 70; x += 1) values[y * width + x] = 95;
    }
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        if ((x - 36) ** 2 + (y - 48) ** 2 <= 18 ** 2) {
          values[y * width + x] = (x + y) % 2 === 0 ? 220 : 170;
        }
      }
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('coin');
  });

  it('keeps a bright note inside a large lit mat', () => {
    const width = 72;
    const height = 96;
    const values = new Array<number>(width * height).fill(40);
    for (let y = 15; y <= 82; y += 1) {
      for (let x = 1; x <= 70; x += 1) values[y * width + x] = 95;
    }
    for (let y = 40; y <= 55; y += 1) {
      for (let x = 8; x <= 64; x += 1) {
        values[y * width + x] = (x + y) % 2 === 0 ? 220 : 180;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('note');
  });

  it('classifies a circle on a portrait grid as a coin', () => {
    const width = 72;
    const height = 96;
    const values = new Array<number>(width * height);
    for (let y = 0; y < height; y += 1) {
      for (let x = 0; x < width; x += 1) {
        const inside = (x - 36) ** 2 + (y - 48) ** 2 <= 22 ** 2;
        values[y * width + x] = inside ? ((x + y) % 2 === 0 ? 220 : 60) : 28;
      }
    }
    const analyzed = analyzeDownsampledLuma(values, width, height, null, 1_000);
    expect(analyzed.shape).toBe('coin');
    expect(analyzed.overlay).not.toBeNull();
  });
});
