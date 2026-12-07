import { sidesLookTheSame } from '../sideDifference';

const SIZE = 24;

function grid(paint: (x: number, y: number) => number): number[] {
  const values = new Array<number>(SIZE * SIZE);
  for (let y = 0; y < SIZE; y += 1) {
    for (let x = 0; x < SIZE; x += 1) values[y * SIZE + x] = paint(x, y);
  }
  return values;
}

function shift(values: number[], dx: number, dy: number): number[] {
  const out = new Array<number>(SIZE * SIZE).fill(40);
  for (let y = 0; y < SIZE; y += 1) {
    for (let x = 0; x < SIZE; x += 1) {
      const sx = x - dx;
      const sy = y - dy;
      if (sx >= 0 && sx < SIZE && sy >= 0 && sy < SIZE) out[y * SIZE + x] = values[sy * SIZE + sx];
    }
  }
  return out;
}

describe('sidesLookTheSame', () => {
  const front = grid((x, y) => (x > 4 && x < 14 && y > 6 && y < 16 && (x + y) % 3 !== 0 ? 210 : 35));

  it('treats a second shot of the same side as a match', () => {
    expect(sidesLookTheSame(front, front, SIZE)).toBe(true);
    expect(sidesLookTheSame(front, shift(front, 1, 1), SIZE)).toBe(true);
  });

  it('accepts a different design as the other side', () => {
    const back = grid((x, y) => (y > 3 && y < 8 ? 200 : x > 16 ? 80 : 30));
    expect(sidesLookTheSame(front, back, SIZE)).toBe(false);
  });

  it('does not block two flat frames', () => {
    const flat = new Array<number>(SIZE * SIZE).fill(90);
    expect(sidesLookTheSame(flat, flat, SIZE)).toBe(false);
  });

  it('accepts the other face of the same round coin', () => {
    const disk = (x: number, y: number) => (x - 12) ** 2 + (y - 12) ** 2 <= 9 ** 2;
    const frontFace = grid((x, y) => {
      if (!disk(x, y)) return 28;
      return (x > 11 && x < 14) || (y > 8 && y < 11 && x >= 8 && x <= 14) ? 210 : 120;
    });
    const backFace = grid((x, y) => {
      if (!disk(x, y)) return 28;
      const left = (x - 9) ** 2 + (y - 10) ** 2 <= 4;
      const right = (x - 15) ** 2 + (y - 15) ** 2 <= 4;
      return left || right ? 210 : 120;
    });
    expect(sidesLookTheSame(frontFace, backFace, SIZE)).toBe(false);
    expect(sidesLookTheSame(frontFace, shift(frontFace, 1, 0), SIZE)).toBe(true);
  });
});