import {
  advanceGuidedLock,
  createInitialGuidedLockState,
  evaluateGuidedGates,
  preferOuterCardBox,
  type GuidedLockState,
} from '../../assist/guidedLock';
import { emptyGuidedSample, lockReadySample, sampleFromDetectedBoxes } from '../../assist/guidedAnalyzer';

function feed(
  state: GuidedLockState,
  n: number,
  sampleFactory: () => ReturnType<typeof lockReadySample>,
  mode: 'coin' | 'card' | 'slab' | 'note' = 'coin'
): GuidedLockState {
  let s = state;
  for (let i = 0; i < n; i += 1) {
    s = advanceGuidedLock(s, sampleFactory(), mode);
  }
  return s;
}

describe('guidedLock', () => {
  it('locks a mildly soft note that would fail the coin sharpness floor', () => {
    const note = lockReadySample('note', { sharpness: 0.30 });
    const gates = evaluateGuidedGates(note, 'note', null);
    expect(gates.sharpness).toBe(true);
    const state = feed(createInitialGuidedLockState(), 6, () => note, 'note');
    expect(state.lockReady || state.completed).toBe(true);
  });

  it('still rejects a blurry note below the note sharpness floor', () => {
    const note = lockReadySample('note', { sharpness: 0.18 });
    const gates = evaluateGuidedGates(note, 'note', null);
    expect(gates.sharpness).toBe(false);
  });

  it('locks a mildly soft card that would fail the coin sharpness floor', () => {
    const card = lockReadySample('card', { sharpness: 0.33 });
    const gates = evaluateGuidedGates(card, 'card', null);
    expect(gates.sharpness).toBe(true);
    const state = feed(createInitialGuidedLockState(), 6, () => card, 'card');
    expect(state.lockReady || state.completed).toBe(true);
  });

  it('tells the user to move back when a soft coin already fills the frame', () => {
    const close = lockReadySample('coin', {
      box: { x: 0.2, y: 0.2, width: 0.6, height: 0.6 },
      sharpness: 0.2,
    });
    const state = advanceGuidedLock(createInitialGuidedLockState(), close, 'coin');
    expect(state.completed).toBe(false);
    expect(state.guidance).toMatch(/farther back/i);
  });

  it('keeps a smaller soft coin on the hold-steady prompt', () => {
    const soft = lockReadySample('coin', { sharpness: 0.2 });
    const state = advanceGuidedLock(createInitialGuidedLockState(), soft, 'coin');
    expect(state.completed).toBe(false);
    expect(state.guidance).toMatch(/sharpening|hold steady/i);
  });

  it('never completes on empty frames', () => {
    let state = createInitialGuidedLockState();
    for (let i = 0; i < 50; i += 1) {
      state = advanceGuidedLock(state, emptyGuidedSample(), 'coin');
    }
    expect(state.completed).toBe(false);
    expect(state.progress).toBe(0);
    expect(state.gates.presence).toBe(false);
  });

  it('hard-resets only after substantial progress when the subject jumps', () => {
    let state = createInitialGuidedLockState();
    // Two samples → progress ~0.67 (300ms lock / 10Hz), above the 0.55 hard-reset floor.
    state = feed(state, 2, () => lockReadySample('coin'), 'coin');
    expect(state.progress).toBeGreaterThan(0.55);
    expect(state.completed).toBe(false);

    const moved = lockReadySample('coin', {
      box: { x: 0.55, y: 0.55, width: 0.4, height: 0.4 },
    });
    state = advanceGuidedLock(state, moved, 'coin');
    expect(state.progress).toBeLessThan(0.2);
    expect(state.completed).toBe(false);
  });

  it('decays instead of hard-resetting early wobble', () => {
    let state = createInitialGuidedLockState();
    state = feed(state, 1, () => lockReadySample('coin'), 'coin');
    expect(state.progress).toBeGreaterThan(0);
    expect(state.progress).toBeLessThanOrEqual(0.55);
    const before = state.progress;
    const moved = lockReadySample('coin', {
      box: { x: 0.55, y: 0.55, width: 0.4, height: 0.4 },
    });
    // softFailTolerance is 5 — one wobble keeps progress
    state = advanceGuidedLock(state, moved, 'coin');
    expect(state.progress).toBe(before);
  });

  it('tolerates brief soft flicker without hard reset', () => {
    let state = createInitialGuidedLockState();
    state = feed(state, 2, () => lockReadySample('card'), 'card');
    expect(state.progress).toBeGreaterThan(0);
    expect(state.completed).toBe(false);
    const before = state.progress;
    // Soft fail: slightly soft sharpness once
    state = advanceGuidedLock(
      state,
      lockReadySample('card', { sharpness: 0.1 }),
      'card'
    );
    expect(state.progress).toBe(before); // within softFailTolerance
    state = feed(state, 2, () => lockReadySample('card'), 'card');
    expect(state.progress).toBeGreaterThan(before);
  });

  it('completes after sustained lock-ready samples', () => {
    let state = createInitialGuidedLockState();
    // 400ms at 10Hz ≈ 4 samples; allow a few extra for ramp
    state = feed(state, 8, () => lockReadySample('coin'), 'coin');
    expect(state.completed).toBe(true);
    expect(state.progress).toBe(1);
    expect(state.lockReady).toBe(true);
  });

  it('preferOuterCardBox picks portrait outer over landscape inset', () => {
    const outer = preferOuterCardBox([
      { x: 0.3, y: 0.45, width: 0.4, height: 0.22, confidence: 0.95 }, // inner text panel
      { x: 0.25, y: 0.15, width: 0.5, height: 0.7, confidence: 0.8 }, // outer card
    ]);
    expect(outer).not.toBeNull();
    expect(outer!.height).toBeGreaterThan(outer!.width);
    expect(outer!.height).toBeCloseTo(0.7);
  });

  it('sampleFromDetectedBoxes uses outer card in card mode', () => {
    const sample = sampleFromDetectedBoxes(
      [
        { x: 0.3, y: 0.5, width: 0.4, height: 0.2, confidence: 0.99 },
        { x: 0.25, y: 0.15, width: 0.5, height: 0.7, confidence: 0.7 },
      ],
      'card',
      { sharpness: 0.6, luma: 0.4 }
    );
    expect(sample.box?.height).toBeCloseTo(0.7);
  });

  it('suggests torch in a dark scene without completing lock', () => {
    let state = createInitialGuidedLockState();
    state = advanceGuidedLock(
      state,
      lockReadySample('coin', { luma: 0.05, sharpness: 0.7 }),
      'coin'
    );
    expect(state.suggestTorch).toBe(true);
    expect(state.guidance.toLowerCase()).toContain('torch');
    expect(state.completed).toBe(false);
  });

  it('locks for card, slab, and note shape modes', () => {
    for (const mode of ['card', 'slab', 'note'] as const) {
      const state = feed(createInitialGuidedLockState(), 8, () => lockReadySample(mode), mode);
      expect(state.completed).toBe(true);
    }
  });

  it('prompts reframe (not mode switch) when shape gates fail', () => {
    const state = advanceGuidedLock(
      createInitialGuidedLockState(),
      lockReadySample('note', { shapeConfidence: 0.1 }),
      'coin'
    );
    expect(state.gates.shapeFit).toBe(false);
    expect(state.guidance.toLowerCase()).toMatch(/finding the item|hold steady/);
    expect(state.guidance.toLowerCase()).not.toMatch(/switch.*mode|shape mode/);
  });

  it('refuses to lock when the subject is cut by the frame', () => {
    const sample = lockReadySample('coin', {
      edgeClipped: true,
      previewBox: { x: 0.22, y: 0.22, width: 0.5, height: 0.5 },
    });
    const state = advanceGuidedLock(createInitialGuidedLockState(), sample, 'coin');
    expect(state.gates.framing).toBe(false);
    expect(state.completed).toBe(false);
    expect(state.guidance).toMatch(/inside the frame/i);
  });

  it('locks a large centered coin that fills the brackets', () => {
    const sample = lockReadySample('coin', {
      box: { x: 0.06, y: 0.22, width: 0.88, height: 0.5 },
      previewBox: { x: 0.06, y: 0.22, width: 0.88, height: 0.5 },
    });
    expect(evaluateGuidedGates(sample, 'coin', null).framing).toBe(true);
  });

  it('refuses a subject sitting on the screen edge', () => {
    const sample = lockReadySample('coin', {
      box: { x: 0.01, y: 0.28, width: 0.44, height: 0.44 },
      previewBox: { x: 0.01, y: 0.28, width: 0.44, height: 0.44 },
    });
    const gates = evaluateGuidedGates(sample, 'coin', null);
    expect(gates.framing).toBe(false);
  });

  it('rejects off-center corner captures on textured mats and guides centering', () => {
    // Mirrors item0_SLAB_1_REVERSE (top-left corner)
    const topLeftSlab = lockReadySample('slab', {
      box: { x: 0.02, y: 0.01, width: 0.43, height: 0.50 },
      previewBox: { x: 0.02, y: 0.01, width: 0.43, height: 0.50 },
    });
    expect(evaluateGuidedGates(topLeftSlab, 'slab', null).framing).toBe(false);
    const slabState = feed(createInitialGuidedLockState(), 10, () => topLeftSlab, 'slab');
    expect(slabState.completed).toBe(false);

    // Mirrors item1_COIN_0_OBVERSE (bottom-right corner)
    const bottomRightCoin = lockReadySample('coin', {
      box: { x: 0.25, y: 0.43, width: 0.71, height: 0.55 },
      previewBox: { x: 0.25, y: 0.43, width: 0.71, height: 0.55 },
    });
    expect(evaluateGuidedGates(bottomRightCoin, 'coin', null).framing).toBe(false);
    const coinState = feed(createInitialGuidedLockState(), 10, () => bottomRightCoin, 'coin');
    expect(coinState.completed).toBe(false);

    // Non-clipped subject tucked in the corner (center offset > 0.28)
    const cornerCoin = lockReadySample('coin', {
      box: { x: 0.09, y: 0.09, width: 0.30, height: 0.30 },
      previewBox: { x: 0.09, y: 0.09, width: 0.30, height: 0.30 },
    });
    expect(evaluateGuidedGates(cornerCoin, 'coin', null).framing).toBe(false);
    const cornerState = advanceGuidedLock(createInitialGuidedLockState(), cornerCoin, 'coin');
    expect(cornerState.guidance).toMatch(/center the item in the frame/i);
  });

  it('uses the preview box for fill so a portrait card is not marked too small', () => {
    const sample = {
      timestampMs: 1,
      // Physical lock box is small in square space; preview fill is what matters.
      box: { x: 0.28, y: 0.28, width: 0.22, height: 0.28 },
      previewBox: { x: 0.2, y: 0.18, width: 0.46, height: 0.62 },
      shapeConfidence: 0.9,
      sharpness: 0.7,
      luma: 0.45,
      glareFraction: 0.05,
    };
    expect(evaluateGuidedGates(sample, 'card', null).framing).toBe(true);
    expect(evaluateGuidedGates({ ...sample, previewBox: null }, 'card', null).framing).toBe(false);
  });

  it('blocks Auto-Snap on localized specular hotspot and shows tilt guidance', () => {
    const glared = lockReadySample('coin', {
      luma: 0.55,
      sharpness: 0.7,
      glareFraction: 0.10,
      hotspotFraction: 0.10,
    });
    let state = createInitialGuidedLockState();
    for (let i = 0; i < 6; i += 1) {
      state = advanceGuidedLock(state, glared, 'coin');
    }
    expect(state.gates.exposure).toBe(false);
    expect(state.completed).toBe(false);
    expect(state.guidance).toMatch(/tilt slightly to reduce glare/i);
  });

  it('allows distributed metallic luster below hotspot and total glare bounds', () => {
    const luster = lockReadySample('coin', {
      luma: 0.55,
      sharpness: 0.7,
      glareFraction: 0.12,
      hotspotFraction: 0.03,
    });
    expect(evaluateGuidedGates(luster, 'coin', null).exposure).toBe(true);
  });

  it('applies multi-frame dim-light hysteresis for suggestTorch', () => {
    let state = createInitialGuidedLockState();
    const dimSample = lockReadySample('coin', { luma: 0.18, sharpness: 0.7 });
    // First 3 dim frames do not prematurely trigger suggestTorch
    for (let i = 0; i < 3; i += 1) {
      state = advanceGuidedLock(state, dimSample, 'coin');
    }
    expect(state.suggestTorch).toBe(false);
    // 4th consecutive dim frame activates suggestTorch
    state = advanceGuidedLock(state, dimSample, 'coin');
    expect(state.suggestTorch).toBe(true);
    // Stays active between 0.22 and 0.28 (hysteresis)
    state = advanceGuidedLock(state, lockReadySample('coin', { luma: 0.25, sharpness: 0.7 }), 'coin');
    expect(state.suggestTorch).toBe(true);
    // Clears once luma reaches >= 0.28
    state = advanceGuidedLock(state, lockReadySample('coin', { luma: 0.30, sharpness: 0.7 }), 'coin');
    expect(state.suggestTorch).toBe(false);
  });

  it('smooths smoothedPreviewBox via EMA across consecutive frames', () => {
    let state = createInitialGuidedLockState();
    const first = lockReadySample('coin', {
      previewBox: { x: 0.2, y: 0.2, width: 0.5, height: 0.5 },
    });
    state = advanceGuidedLock(state, first, 'coin');
    expect(state.smoothedPreviewBox).toEqual({ x: 0.2, y: 0.2, width: 0.5, height: 0.5 });

    const jumped = lockReadySample('coin', {
      previewBox: { x: 0.3, y: 0.2, width: 0.5, height: 0.5 },
    });
    state = advanceGuidedLock(state, jumped, 'coin');
    // EMA alpha=0.28 moves x from 0.2 to 0.228 instead of jumping directly to 0.3
    expect(state.smoothedPreviewBox?.x).toBeCloseTo(0.228, 3);
  });
});
