import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react-native';
import { View, Text, TouchableOpacity } from 'react-native';
import { AuthProvider, useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import * as storage from '../services/storage';

jest.mock('../services/api');
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

const mockUser = {
  id: 'user_1',
  email: 'collector@test.com',
  display_name: 'Numismatist',
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: 'ws_default',
    name: 'Personal Vault',
    slug: 'personal-vault',
    default_currency: 'USD',
    role: 'OWNER' as const,
  },
  workspaces: [
    {
      id: 'ws_default',
      name: 'Personal Vault',
      slug: 'personal-vault',
      default_currency: 'USD',
      role: 'OWNER' as const,
    },
    {
      id: 'ws_secondary',
      name: 'Goldbacks & Notes',
      slug: 'goldbacks-notes',
      default_currency: 'USD',
      role: 'OWNER' as const,
    },
  ],
};

function TestAuthConsumer() {
  const { user, currentWorkspace, login, logout, switchWorkspace } = useAuth();

  return (
    <View>
      <Text testID="user-email">{user ? user.email : 'not-logged-in'}</Text>
      <Text testID="ws-name">{currentWorkspace ? currentWorkspace.name : 'no-workspace'}</Text>
      <TouchableOpacity
        testID="login-btn"
        onPress={() => login('collector@test.com', 'password123')}
      >
        <Text>Login</Text>
      </TouchableOpacity>
      <TouchableOpacity
        testID="switch-btn"
        onPress={() => switchWorkspace('ws_secondary')}
      >
        <Text>Switch</Text>
      </TouchableOpacity>
      <TouchableOpacity testID="logout-btn" onPress={() => logout()}>
        <Text>Logout</Text>
      </TouchableOpacity>
    </View>
  );
}

describe('AuthContext and Workspace Switching', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('logs in user, sets token, and initializes workspace', async () => {
    (api.login as jest.Mock).mockResolvedValue({
      access_token: 'valid_jwt_token',
      user: mockUser,
    });
    const setAuthTokenSpy = jest.spyOn(storage, 'setAuthToken').mockResolvedValue();
    const setActiveWsSpy = jest.spyOn(storage, 'setActiveWorkspaceId').mockResolvedValue();

    render(
      <AuthProvider>
        <TestAuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('login-btn')).toBeTruthy();
    });

    fireEvent.press(screen.getByTestId('login-btn'));

    await waitFor(() => {
      expect(setAuthTokenSpy).toHaveBeenCalledWith('valid_jwt_token');
      expect(screen.getByTestId('user-email').props.children).toBe('collector@test.com');
      expect(screen.getByTestId('ws-name').props.children).toBe('Personal Vault');
      expect(setActiveWsSpy).toHaveBeenCalledWith('ws_default');
    });
  });

  it('switches active workspace seamlessly', async () => {
    (api.login as jest.Mock).mockResolvedValue({
      access_token: 'valid_jwt_token',
      user: mockUser,
    });
    const setActiveWsSpy = jest.spyOn(storage, 'setActiveWorkspaceId').mockResolvedValue();

    render(
      <AuthProvider>
        <TestAuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('login-btn')).toBeTruthy();
    });

    fireEvent.press(screen.getByTestId('login-btn'));
    await waitFor(() => {
      expect(screen.getByTestId('user-email').props.children).toBe('collector@test.com');
    });

    fireEvent.press(screen.getByTestId('switch-btn'));
    await waitFor(() => {
      expect(screen.getByTestId('ws-name').props.children).toBe('Goldbacks & Notes');
      expect(setActiveWsSpy).toHaveBeenCalledWith('ws_secondary');
    });
  });

  it('logs out and clears all cached states', async () => {
    (api.login as jest.Mock).mockResolvedValue({
      access_token: 'valid_jwt_token',
      user: mockUser,
    });
    const setAuthTokenSpy = jest.spyOn(storage, 'setAuthToken').mockResolvedValue();
    const setActiveWsSpy = jest.spyOn(storage, 'setActiveWorkspaceId').mockResolvedValue();

    render(
      <AuthProvider>
        <TestAuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('login-btn')).toBeTruthy();
    });

    fireEvent.press(screen.getByTestId('login-btn'));
    await waitFor(() => {
      expect(screen.getByTestId('user-email').props.children).toBe('collector@test.com');
    });

    fireEvent.press(screen.getByTestId('logout-btn'));
    await waitFor(() => {
      expect(screen.getByTestId('user-email').props.children).toBe('not-logged-in');
      expect(screen.getByTestId('ws-name').props.children).toBe('no-workspace');
      expect(setAuthTokenSpy).toHaveBeenCalledWith(null);
      expect(setActiveWsSpy).toHaveBeenCalledWith(null);
    });
  });
});
