/* eslint-env jest */
const { Alert } = require('react-native');
jest.spyOn(Alert, 'alert').mockImplementation(() => {});

jest.mock('lucide-react-native', () => {
  const React = require('react');
  const { View } = require('react-native');
  return new Proxy(
    {},
    {
      get: (_target, prop) => {
        return function MockIcon(props) {
          return React.createElement(View, { testID: `icon-${String(prop)}`, ...props });
        };
      },
    }
  );
});

jest.mock('react-native-vision-camera', () => {
  const React = require('react');
  const { View } = require('react-native');
  const focusTo = jest.fn(async () => undefined);
  global.__visionCameraFocusTo = focusTo;
  return {
    Camera: React.forwardRef((props, ref) => {
      React.useImperativeHandle(ref, () => ({ focusTo }));
      return React.createElement(View, { testID: 'mock-camera-view', ...props });
    }),
    useCameraPermission: () => ({
      hasPermission: true,
      canRequestPermission: true,
      requestPermission: jest.fn(async () => true),
    }),
    useFrameOutput: () => ({ kind: 'frame' }),
    useObjectOutput: jest.fn((opts) => ({ kind: 'object', types: opts?.types })),
    usePhotoOutput: jest.fn(() => ({
      capturePhotoToFile: jest.fn(async () => ({
        filePath: '/tmp/mock_capture.jpg',
        width: 1600,
        height: 1600,
      })),
      prepareSettings: jest.fn(async () => undefined),
    })),
    CommonResolutions: { UHD_4_3: { width: 3024, height: 4032 } },
    useCameraDevice: jest.fn(() => ({ id: 'back' })),
  };
});

jest.mock('react-native-worklets', () => ({
  scheduleOnRN: (fn, ...args) => fn(...args),
}));

jest.mock('expo-image-manipulator', () => ({
  manipulateAsync: jest.fn(async (uri, _actions, _saveOptions) => ({
    uri: uri ? `${uri}_manipulated.jpg` : 'file:///mock_manipulated.jpg',
    width: 1600,
    height: 1600,
  })),
  FlipType: { Horizontal: 'horizontal', Vertical: 'vertical' },
  SaveFormat: {
    JPEG: 'jpeg',
    PNG: 'png',
    WEBP: 'webp',
  },
}));

// Image.getSize is used by normalizeImage for a single-pass resize path.
const RNImage = require('react-native').Image;
jest.spyOn(RNImage, 'getSize').mockImplementation((uri, success) => {
  success(1600, 1200);
});

jest.mock('expo-image-picker', () => ({
  requestMediaLibraryPermissionsAsync: jest.fn(async () => ({
    granted: true,
    status: 'granted',
  })),
  launchImageLibraryAsync: jest.fn(async () => ({
    canceled: false,
    assets: [
      { uri: 'file:///picked_photo_1.jpg' },
      { uri: 'file:///picked_photo_2.jpg' },
    ],
  })),
  MediaTypeOptions: {
    Images: 'Images',
  },
}));

jest.mock('expo-image', () => {
  const React = require('react');
  const { Image: RNImg } = require('react-native');
  const ExpoImage = React.forwardRef((props, ref) =>
    React.createElement(RNImg, { ref, ...props })
  );
  ExpoImage.prefetch = jest.fn(async () => true);
  ExpoImage.clearDiskCache = jest.fn(async () => true);
  ExpoImage.clearMemoryCache = jest.fn(async () => true);
  return { Image: ExpoImage };
});

jest.mock('expo-document-picker', () => ({
  getDocumentAsync: jest.fn(async () => ({
    canceled: false,
    assets: [
      {
        uri: 'file:///mock_collection.csv',
        name: 'mock_collection.csv',
        mimeType: 'text/csv',
        size: 1024,
      },
    ],
  })),
}));

jest.mock('react-native-safe-area-context', () =>
  require('react-native-safe-area-context/jest/mock').default
);

// Screens call useFocusEffect without a NavigationContainer in unit tests.
jest.mock('@react-navigation/native', () => {
  const React = require('react');
  const actual = jest.requireActual('@react-navigation/native');
  return {
    ...actual,
    useFocusEffect: (effect) => {
      React.useEffect(() => {
        const cleanup = effect();
        return typeof cleanup === 'function' ? cleanup : undefined;
      }, [effect]);
    },
    useIsFocused: () => true,
  };
});

jest.mock('@react-native-async-storage/async-storage', () =>
  require('@react-native-async-storage/async-storage/jest/async-storage-mock')
);

jest.mock('@react-native-community/netinfo', () => {
  const state = { isConnected: true, isInternetReachable: true, type: 'wifi' };
  return {
    __esModule: true,
    default: {
      fetch: jest.fn(async () => state),
      addEventListener: jest.fn((cb) => {
        if (typeof cb === 'function') cb(state);
        return jest.fn();
      }),
    },
    useNetInfo: jest.fn(() => state),
    addEventListener: jest.fn(() => jest.fn()),
    fetch: jest.fn(async () => state),
  };
});

jest.mock('@sentry/react-native', () => ({
  init: jest.fn(),
  captureException: jest.fn(),
  wrap: (component) => component,
}));

jest.mock('expo-clipboard', () => ({
  setStringAsync: jest.fn(async () => true),
}));

jest.mock('expo-print', () => ({
  printToFileAsync: jest.fn(async () => ({ uri: 'file:///mock_report.pdf' })),
}));

jest.mock('expo-sharing', () => ({
  isAvailableAsync: jest.fn(async () => true),
  shareAsync: jest.fn(async () => undefined),
}));

jest.mock('expo-file-system/legacy', () => ({
  documentDirectory: 'file:///docs/',
  copyAsync: jest.fn(async () => undefined),
  makeDirectoryAsync: jest.fn(async () => undefined),
  deleteAsync: jest.fn(async () => undefined),
}));

jest.mock('react-native-gesture-handler', () => {
  const React = require('react');
  const { View } = require('react-native');
  const chain = () => {
    const g = new Proxy(
      {},
      {
        get: (_t, prop) => (prop === 'then' ? undefined : () => g),
      }
    );
    return g;
  };
  return {
    GestureHandlerRootView: ({ children, ...props }) =>
      React.createElement(View, props, children),
    GestureDetector: ({ children }) => children,
    Gesture: {
      Pinch: chain,
      Pan: chain,
      Tap: chain,
      Simultaneous: chain,
      Exclusive: chain,
      Race: chain,
    },
  };
});

jest.mock('react-native-reanimated', () => {
  const React = require('react');
  const { View, Image } = require('react-native');
  const noopAnim = (v) => v;
  return {
    __esModule: true,
    default: {
      View: React.forwardRef((props, ref) => React.createElement(View, { ...props, ref })),
      Image: React.forwardRef((props, ref) => React.createElement(Image, { ...props, ref })),
    },
    useSharedValue: (v) => ({ value: v }),
    useAnimatedStyle: (fn) => fn(),
    withTiming: noopAnim,
    withSpring: noopAnim,
    runOnJS: (fn) => fn,
  };
});

jest.mock('expo-apple-authentication', () => ({
  isAvailableAsync: jest.fn(async () => true),
  signInAsync: jest.fn(async () => ({
    identityToken: 'apple-id-token-mock',
    fullName: { givenName: 'Tobey', familyName: 'Collector' },
    email: 'tobey@example.com',
  })),
  AppleAuthenticationScope: { FULL_NAME: 0, EMAIL: 1 },
}));

jest.mock('expo-local-authentication', () => ({
  hasHardwareAsync: jest.fn(async () => true),
  isEnrolledAsync: jest.fn(async () => true),
  authenticateAsync: jest.fn(async () => ({ success: true })),
}));

jest.mock('expo-sensors', () => ({
  DeviceMotion: {
    isAvailableAsync: jest.fn(async () => false),
    setUpdateInterval: jest.fn(),
    addListener: jest.fn(() => ({ remove: jest.fn() })),
  },
  Magnetometer: {
    isAvailableAsync: jest.fn(async () => false),
    setUpdateInterval: jest.fn(),
    addListener: jest.fn(() => ({ remove: jest.fn() })),
  },
}));

jest.mock('expo-store-review', () => ({
  isAvailableAsync: jest.fn(async () => true),
  requestReview: jest.fn(async () => undefined),
}));

jest.mock('expo-crypto', () => ({
  getRandomBytes: jest.fn((len) => {
    const arr = new Uint8Array(len);
    for (let i = 0; i < len; i++) arr[i] = (i * 17 + 42) & 0xff;
    return arr;
  }),
}));

jest.mock('stackers-ios-native', () => ({
  __esModule: true,
  default: null,
}));
