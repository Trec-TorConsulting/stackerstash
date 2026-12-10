import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react-native';
import { LoginScreen } from '../screens/auth/LoginScreen';
import { RegisterScreen } from '../screens/auth/RegisterScreen';

const mockLogin = jest.fn();
const mockRegister = jest.fn();

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({ login: mockLogin, register: mockRegister }),
}));

describe('LoginScreen', () => {
  beforeEach(() => jest.clearAllMocks());

  it('requires both email and password', async () => {
    await render(<LoginScreen navigation={{ navigate: jest.fn() }} />);
    expect(screen.getByText('STACKER STASH')).toBeTruthy();
    expect(screen.getByText('Welcome Back')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Sign in to vault'));
    expect(screen.getByTestId('auth-error')).toHaveTextContent('Please enter both email and password.');
    expect(mockLogin).not.toHaveBeenCalled();
  });

  it('trims the email, logs in, and clears the loading state', async () => {
    mockLogin.mockResolvedValueOnce(undefined);
    await render(<LoginScreen navigation={{ navigate: jest.fn() }} />);
    await fireEvent.changeText(screen.getByLabelText('Email address'), '  a@b.com ');
    await fireEvent.changeText(screen.getByLabelText('Password'), 'pw');
    await fireEvent.press(screen.getByLabelText('Sign in to vault'));
    await waitFor(() => expect(mockLogin).toHaveBeenCalledWith('a@b.com', 'pw'));
    await waitFor(() => expect(screen.queryByTestId('auth-error')).toBeNull());
  });

  it('shows the server error message, or a default message when none is provided', async () => {
    mockLogin.mockRejectedValueOnce(new Error('Bad credentials'));
    await render(<LoginScreen navigation={{ navigate: jest.fn() }} />);
    await fireEvent.changeText(screen.getByLabelText('Email address'), 'a@b.com');
    await fireEvent.changeText(screen.getByLabelText('Password'), 'pw');
    await fireEvent.press(screen.getByLabelText('Sign in to vault'));
    expect(await screen.findByText('Bad credentials')).toBeTruthy();

    mockLogin.mockRejectedValueOnce({});
    await fireEvent.press(screen.getByLabelText('Sign in to vault'));
    expect(await screen.findByText('Login failed. Please check your credentials.')).toBeTruthy();
  });

  it('navigates to registration', async () => {
    const navigate = jest.fn();
    await render(<LoginScreen navigation={{ navigate }} />);
    await fireEvent.press(screen.getByLabelText('Create account'));
    expect(navigate).toHaveBeenCalledWith('Register');
  });
});

describe('RegisterScreen', () => {
  beforeEach(() => jest.clearAllMocks());

  it('requires legal acceptance, email, and password', async () => {
    await render(<RegisterScreen navigation={{ navigate: jest.fn() }} />);
    const checkbox = screen.getByTestId('legal-accept-checkbox');
    expect(checkbox.props.accessibilityState.checked).toBe(false);
    expect(screen.getByLabelText('Create free vault').props.accessibilityState.disabled).toBe(true);

    await fireEvent.press(checkbox);
    expect(checkbox.props.accessibilityState.checked).toBe(true);
    await fireEvent.press(screen.getByLabelText('Create free vault'));
    expect(screen.getByTestId('auth-error')).toHaveTextContent('Email and password are required.');
  });

  it('registers with an optional display name (trimmed, or undefined when blank)', async () => {
    mockRegister.mockResolvedValue(undefined);
    await render(<RegisterScreen navigation={{ navigate: jest.fn() }} />);
    await fireEvent.press(screen.getByTestId('legal-accept-checkbox'));
    await fireEvent.changeText(screen.getByLabelText('Email address'), ' c@d.com ');
    await fireEvent.changeText(screen.getByLabelText('Password'), 'pw');
    await fireEvent.press(screen.getByLabelText('Create free vault'));
    await waitFor(() => expect(mockRegister).toHaveBeenCalledWith('c@d.com', 'pw', undefined, true));

    await fireEvent.changeText(screen.getByLabelText('Display name (optional)'), '  Coin Fan ');
    await fireEvent.press(screen.getByLabelText('Create free vault'));
    await waitFor(() => expect(mockRegister).toHaveBeenLastCalledWith('c@d.com', 'pw', 'Coin Fan', true));
  });

  it('shows registration failures and links back to sign in', async () => {
    const navigate = jest.fn();
    mockRegister.mockRejectedValueOnce(new Error('Email taken'));
    await render(<RegisterScreen navigation={{ navigate }} />);
    await fireEvent.press(screen.getByTestId('legal-accept-checkbox'));
    await fireEvent.changeText(screen.getByLabelText('Email address'), 'c@d.com');
    await fireEvent.changeText(screen.getByLabelText('Password'), 'pw');
    await fireEvent.press(screen.getByLabelText('Create free vault'));
    expect(await screen.findByText('Email taken')).toBeTruthy();

    mockRegister.mockRejectedValueOnce({});
    await fireEvent.press(screen.getByLabelText('Create free vault'));
    expect(await screen.findByText('Registration failed.')).toBeTruthy();

    await fireEvent.press(screen.getByLabelText('Sign in'));
    expect(navigate).toHaveBeenCalledWith('Login');
  });
});
