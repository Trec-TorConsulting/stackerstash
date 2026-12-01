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

jest.mock('expo-camera', () => {
  const React = require('react');
  const { View } = require('react-native');
  return {
    CameraView: React.forwardRef((props, ref) => {
      React.useImperativeHandle(ref, () => ({
        takePictureAsync: jest.fn(async () => ({
          uri: 'file:///mock_capture.jpg',
          width: 1600,
          height: 1600,
        })),
      }));
      return React.createElement(View, { testID: 'mock-camera-view', ...props });
    }),
    useCameraPermissions: () => [{ granted: true }, jest.fn()],
  };
});

jest.mock('expo-image-manipulator', () => ({
  manipulateAsync: jest.fn(async (uri, _actions, _saveOptions) => ({
    uri: uri ? `${uri}_manipulated.jpg` : 'file:///mock_manipulated.jpg',
    width: 1600,
    height: 1600,
  })),
  SaveFormat: {
    JPEG: 'jpeg',
    PNG: 'png',
    WEBP: 'webp',
  },
}));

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
