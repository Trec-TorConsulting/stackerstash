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
    CameraView: React.forwardRef((props, ref) =>
      React.createElement(View, { testID: 'mock-camera-view', ref, ...props })
    ),
    useCameraPermissions: () => [{ granted: true }, jest.fn()],
  };
});
