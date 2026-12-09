import React from 'react';
import { StyleSheet } from 'react-native';
import { Gesture, GestureDetector, GestureHandlerRootView } from 'react-native-gesture-handler';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withTiming,
} from 'react-native-reanimated';
import { CachedMediaImage } from './CachedMediaImage';

interface ZoomableImageProps {
  uri: string;
  width: number;
  height: number;
  testID?: string;
  accessibilityLabel?: string;
  maxScale?: number;
  invalidateQueryKeys?: readonly (readonly unknown[])[];
}

/**
 * Cross-platform (iOS + Android) pinch-to-zoom, pan, and double-tap-to-zoom image.
 * RN's ScrollView `maximumZoomScale` only works on iOS, so this uses
 * react-native-gesture-handler + react-native-reanimated instead.
 * The photo itself renders through CachedMediaImage (expo-image disk/memory cache).
 */
export const ZoomableImage: React.FC<ZoomableImageProps> = ({
  uri,
  width,
  height,
  testID,
  accessibilityLabel,
  maxScale = 4,
  invalidateQueryKeys,
}) => {
  const scale = useSharedValue(1);
  const savedScale = useSharedValue(1);
  const translateX = useSharedValue(0);
  const translateY = useSharedValue(0);
  const savedX = useSharedValue(0);
  const savedY = useSharedValue(0);

  const pinch = Gesture.Pinch()
    .onUpdate((e) => {
      'worklet';
      const next = savedScale.value * e.scale;
      scale.value = Math.min(maxScale, Math.max(1, next));
    })
    .onEnd(() => {
      'worklet';
      savedScale.value = scale.value;
      if (scale.value <= 1) {
        translateX.value = withTiming(0);
        translateY.value = withTiming(0);
        savedX.value = 0;
        savedY.value = 0;
      }
    });

  const pan = Gesture.Pan()
    .maxPointers(2)
    .onUpdate((e) => {
      'worklet';
      if (scale.value <= 1) return;
      const maxX = (width * (scale.value - 1)) / 2;
      const maxY = (height * (scale.value - 1)) / 2;
      translateX.value = Math.min(maxX, Math.max(-maxX, savedX.value + e.translationX));
      translateY.value = Math.min(maxY, Math.max(-maxY, savedY.value + e.translationY));
    })
    .onEnd(() => {
      'worklet';
      savedX.value = translateX.value;
      savedY.value = translateY.value;
    });

  const doubleTap = Gesture.Tap()
    .numberOfTaps(2)
    .onEnd(() => {
      'worklet';
      if (scale.value > 1) {
        scale.value = withTiming(1);
        savedScale.value = 1;
        translateX.value = withTiming(0);
        translateY.value = withTiming(0);
        savedX.value = 0;
        savedY.value = 0;
      } else {
        scale.value = withTiming(2);
        savedScale.value = 2;
      }
    });

  const composed = Gesture.Simultaneous(pinch, pan, doubleTap);

  const animatedStyle = useAnimatedStyle(() => ({
    transform: [
      { translateX: translateX.value },
      { translateY: translateY.value },
      { scale: scale.value },
    ],
  }));

  return (
    <GestureHandlerRootView style={{ width, height }}>
      <GestureDetector gesture={composed}>
        <Animated.View
          testID={testID}
          accessible
          accessibilityRole="image"
          accessibilityLabel={accessibilityLabel || 'Zoomable photo. Pinch or double tap to zoom.'}
          style={[{ width, height }, styles.image, animatedStyle]}
        >
          <CachedMediaImage
            uri={uri}
            style={StyleSheet.absoluteFill}
            contentFit="contain"
            recyclingKey={uri}
            invalidateQueryKeys={invalidateQueryKeys}
          />
        </Animated.View>
      </GestureDetector>
    </GestureHandlerRootView>
  );
};

const styles = StyleSheet.create({
  image: { backgroundColor: 'transparent' },
});
