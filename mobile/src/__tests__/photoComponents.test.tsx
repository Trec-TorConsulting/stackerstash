import React from 'react';
import { Image } from 'react-native';
import { render, screen, fireEvent, cleanup, waitFor } from '@testing-library/react-native';
import { manipulateAsync } from 'expo-image-manipulator';
import { PhotoCropModal } from '../components/PhotoCropModal';
import { ZoomableImage } from '../components/ZoomableImage';

// Record gesture callbacks so worklets can be driven directly.
const mockHandlers: Record<string, any> = {};
jest.mock('react-native-gesture-handler', () => {
  const React = require('react');
  const { View } = require('react-native');
  const builder = (name: string) => () => {
    const b: any = {};
    for (const m of ['onUpdate', 'onEnd']) b[m] = (fn: any) => { (mockHandlers as any)[`${name}.${m}`] = fn; return b; };
    b.maxPointers = () => b;
    b.numberOfTaps = () => b;
    return b;
  };
  return {
    GestureHandlerRootView: ({ children, ...p }: any) => React.createElement(View, p, children),
    GestureDetector: ({ children }: any) => children,
    Gesture: { Pinch: builder('pinch'), Pan: builder('pan'), Tap: builder('tap'), Simultaneous: () => ({}) },
  };
});

// Persistent shared values so gesture effects can be observed through the animated style.
jest.mock('react-native-reanimated', () => {
  const React = require('react');
  const { View, Image } = require('react-native');
  return {
    __esModule: true,
    default: {
      View: React.forwardRef((props: any, ref: any) => React.createElement(View, { ...props, ref })),
      Image: React.forwardRef((props: any, ref: any) => React.createElement(Image, { ...props, ref })),
    },
    useSharedValue: (v: number) => React.useRef({ value: v }).current,
    useAnimatedStyle: (fn: () => unknown) => fn(),
    withTiming: (v: number) => v,
    withSpring: (v: number) => v,
    runOnJS: (fn: unknown) => fn,
  };
});

afterEach(async () => { await cleanup(); });

describe('PhotoCropModal', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.spyOn(Image, 'getSize').mockImplementation(((_u: string, ok: (w: number, h: number) => void) => ok(2000, 1000)) as never);
  });

  it('shows the preview once the image size is known and exercises every control', async () => {
    const onApply = jest.fn();
    const onCancel = jest.fn();
    await render(<PhotoCropModal visible uri="file:///a.jpg" title="Fix it" onCancel={onCancel} onApply={onApply} />);
    expect(await screen.findByTestId('crop-overlay')).toBeTruthy();
    expect(screen.getByText('Fix it')).toBeTruthy();
    for (const id of ['crop-rotate-left', 'crop-rotate-right', 'crop-flip', 'crop-zoom-in', 'crop-zoom-out', 'crop-up', 'crop-down', 'crop-left', 'crop-right']) {
      await fireEvent.press(screen.getByTestId(id));
    }
    for (let i = 0; i < 20; i++) await fireEvent.press(screen.getByTestId('crop-zoom-in')); // clamps at max
    for (let i = 0; i < 30; i++) await fireEvent.press(screen.getByTestId('crop-zoom-out')); // clamps at min
    for (let i = 0; i < 6; i++) await fireEvent.press(screen.getByTestId('crop-right'));
    await fireEvent.press(screen.getByTestId('crop-aspect-1:1'));
    await fireEvent.press(screen.getByTestId('crop-cancel-btn'));
    expect(onCancel).toHaveBeenCalled();
  });

  it('applies flips, rotations, and the crop rect, then hands back the processed uri', async () => {
    const onApply = jest.fn();
    await render(<PhotoCropModal visible uri="file:///a.jpg" onCancel={jest.fn()} onApply={onApply} />);
    await screen.findByTestId('crop-overlay');
    await fireEvent.press(screen.getByTestId('crop-flip'));
    await fireEvent.press(screen.getByTestId('crop-rotate-right'));
    await fireEvent.press(screen.getByTestId('crop-apply-btn'));
    await waitFor(() => expect(onApply).toHaveBeenCalledWith('file:///a.jpg_manipulated.jpg'));
    const actions = (manipulateAsync as jest.Mock).mock.calls[0][1];
    expect(actions[0]).toEqual({ flip: 'horizontal' });
    expect(actions[1]).toEqual({ rotate: 90 });
    expect(actions[2].crop).toMatchObject({ originX: expect.any(Number), width: expect.any(Number) });
  });

  it('applies without flip or rotation (crop only)', async () => {
    const onApply = jest.fn();
    await render(<PhotoCropModal visible uri="file:///a.jpg" onCancel={jest.fn()} onApply={onApply} />);
    await screen.findByTestId('crop-overlay');
    await fireEvent.press(screen.getByTestId('crop-apply-btn'));
    await waitFor(() => expect(onApply).toHaveBeenCalled());
    expect((manipulateAsync as jest.Mock).mock.calls[0][1]).toHaveLength(1);
  });

  it('reports processing failures and rotates left past zero', async () => {
    (manipulateAsync as jest.Mock).mockRejectedValueOnce(new Error('oom')).mockRejectedValueOnce({});
    await render(<PhotoCropModal visible uri="file:///a.jpg" onCancel={jest.fn()} onApply={jest.fn()} />);
    await screen.findByTestId('crop-overlay');
    await fireEvent.press(screen.getByTestId('crop-rotate-left'));
    await fireEvent.press(screen.getByTestId('crop-apply-btn'));
    expect(await screen.findByTestId('crop-error')).toHaveTextContent('oom');
    await fireEvent.press(screen.getByTestId('crop-apply-btn'));
    await waitFor(() => expect(screen.getByTestId('crop-error')).toHaveTextContent('Could not process this photo.'));
  });

  it('falls back to a default size when the image cannot be measured, and ignores apply without a size', async () => {
    jest.spyOn(Image, 'getSize').mockImplementation(((_u: string, _ok: unknown, fail: () => void) => fail()) as never);
    await render(<PhotoCropModal visible uri="file:///broken.jpg" onCancel={jest.fn()} onApply={jest.fn()} />);
    expect(await screen.findByTestId('crop-overlay')).toBeTruthy();
    await cleanup();
    jest.spyOn(Image, 'getSize').mockImplementation((() => undefined) as never);
    await render(<PhotoCropModal visible uri="file:///pending.jpg" onCancel={jest.fn()} onApply={jest.fn()} />);
    await fireEvent.press(screen.getByTestId('crop-apply-btn'));
    expect(manipulateAsync).not.toHaveBeenCalled();
    expect(screen.queryByTestId('crop-overlay')).toBeNull();
  });

  it('does nothing while hidden or without a uri', async () => {
    await render(<PhotoCropModal visible={false} uri={null} onCancel={jest.fn()} onApply={jest.fn()} />);
    expect(Image.getSize).not.toHaveBeenCalled();
  });
});

describe('ZoomableImage', () => {
  beforeEach(() => { for (const k of Object.keys(mockHandlers)) delete mockHandlers[k]; });

  it('renders an accessible image with a default or custom label', async () => {
    await render(<ZoomableImage uri="https://x.test/a.jpg" width={300} height={200} testID="zi" />);
    expect(screen.getByLabelText('Zoomable photo. Pinch or double tap to zoom.')).toBeTruthy();
    await cleanup();
    await render(<ZoomableImage uri="https://x.test/a.jpg" width={300} height={200} accessibilityLabel="Custom" />);
    expect(screen.getByLabelText('Custom')).toBeTruthy();
  });

  it('clamps pinch scale, pans within bounds, resets, and double-taps to zoom', async () => {
    const make = () => <ZoomableImage uri="https://x.test/a.jpg" width={300} height={200} maxScale={3} testID="zi" />;
    const view = await render(make());
    const { 'pinch.onUpdate': pinchUpdate, 'pinch.onEnd': pinchEnd, 'pan.onUpdate': panUpdate, 'pan.onEnd': panEnd, 'tap.onEnd': tapEnd } = mockHandlers;
    const transform = async () => {
      await view.rerender(make()); // new element so React re-renders and re-reads the shared values
      const style = [screen.getByTestId('zi').props.style].flat(5).filter(Boolean).find((x: any) => x.transform) as any;
      return Object.assign({}, ...style.transform) as { translateX: number; translateY: number; scale: number };
    };

    expect(await transform()).toEqual({ translateX: 0, translateY: 0, scale: 1 });

    panUpdate({ translationX: 50, translationY: 50 }); // ignored while not zoomed
    panEnd();
    expect(await transform()).toEqual({ translateX: 0, translateY: 0, scale: 1 });

    pinchUpdate({ scale: 10 }); // clamped to maxScale
    pinchEnd();
    expect((await transform()).scale).toBe(3);

    panUpdate({ translationX: 1000, translationY: -1000 }); // clamped to ±(size*(scale-1)/2)
    panEnd();
    expect(await transform()).toMatchObject({ translateX: 300, translateY: -200, scale: 3 });

    pinchUpdate({ scale: 0.01 }); // clamped to 1, then translation resets on end
    pinchEnd();
    expect(await transform()).toEqual({ translateX: 0, translateY: 0, scale: 1 });

    tapEnd(); // double tap zooms in to 2
    expect((await transform()).scale).toBe(2);
    panUpdate({ translationX: -50, translationY: 20 });
    panEnd();
    tapEnd(); // double tap again resets
    expect(await transform()).toEqual({ translateX: 0, translateY: 0, scale: 1 });
  });
});
