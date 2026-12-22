import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as apiModule from "../lib/api";
import { AuthPage } from "../pages/AuthPage";
import { ResetPasswordPage } from "../pages/ResetPasswordPage";
import { VerifyEmailPage } from "../pages/VerifyEmailPage";

describe("email auth pages", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("VerifyEmailPage verifies token from query string", async () => {
    const verify = vi.spyOn(apiModule.api, "verifyEmail").mockResolvedValue({
      detail: "Email verified.",
      email_verified: true,
    });
    render(
      <MemoryRouter initialEntries={["/verify-email?token=abc123"]}>
        <Routes>
          <Route path="/verify-email" element={<VerifyEmailPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText(/Email verified/i)).toBeInTheDocument();
    expect(verify).toHaveBeenCalledWith("abc123");
  });

  it("VerifyEmailPage shows error without token", () => {
    render(
      <MemoryRouter initialEntries={["/verify-email"]}>
        <Routes>
          <Route path="/verify-email" element={<VerifyEmailPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/Missing verification token/i);
  });

  it("ResetPasswordPage submits new password", async () => {
    const reset = vi.spyOn(apiModule.api, "resetPassword").mockResolvedValue({ detail: "ok" });
    render(
      <MemoryRouter initialEntries={["/reset-password?token=rst"]}>
        <Routes>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/login" element={<div>Login page</div>} />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "NewPass123!" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "NewPass123!" } });
    fireEvent.click(screen.getByRole("button", { name: /Update password/i }));
    await waitFor(() => expect(reset).toHaveBeenCalledWith({ token: "rst", new_password: "NewPass123!" }));
    expect(await screen.findByText(/Password updated/i)).toBeInTheDocument();
  });

  it("AuthPage forgot-password mode calls forgotPassword", async () => {
    const forgot = vi.spyOn(apiModule.api, "forgotPassword").mockResolvedValue({
      detail: "If an account exists for that email, a password reset link has been sent.",
    });
    render(
      <MemoryRouter>
        <AuthPage onAuth={vi.fn()} />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: /Forgot password/i }));
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: /Send reset link/i }));
    expect(await screen.findByText(/password reset link has been sent/i)).toBeInTheDocument();
    expect(forgot).toHaveBeenCalledWith({ email: "a@example.com" });
  });

  it("AuthPage falls back to api.me() when mfaVerify omits user", async () => {
    vi.spyOn(apiModule.api, "getAuthProviders").mockResolvedValue({
      google_client_id: "",
      apple_client_id: "",
      passkeys_enabled: false,
    });
    vi.spyOn(apiModule.api, "login").mockResolvedValue({
      mfa_required: true,
      mfa_token: "mfa-tok",
    });
    vi.spyOn(apiModule.api, "mfaVerify").mockResolvedValue({
      access_token: "tok-123",
    } as unknown as { access_token: string; user: apiModule.AuthUser });
    const mockUser: apiModule.AuthUser = {
      id: "u-1",
      email: "a@example.com",
      display_name: "Alex",
      is_staff: false,
      is_superuser: false,
      workspace: {
        id: "ws-1",
        name: "Primary",
        slug: "primary",
        default_currency: "USD",
        role: "OWNER",
      },
    };
    const meSpy = vi.spyOn(apiModule.api, "me").mockResolvedValue(mockUser);
    const onAuth = vi.fn();

    render(
      <MemoryRouter>
        <AuthPage onAuth={onAuth} />
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Secret123!" } });
    const form = screen.getByLabelText("Email").closest("form")!;
    fireEvent.submit(form);

    const mfaInput = await screen.findByLabelText("Two-Factor Authentication Code");
    fireEvent.change(mfaInput, { target: { value: "123456" } });
    fireEvent.submit(form);

    await waitFor(() => expect(meSpy).toHaveBeenCalled());
    await waitFor(() => expect(onAuth).toHaveBeenCalledWith(mockUser));
  });

  it("AuthPage shows error instead of calling onAuth(undefined) when user profile is unavailable", async () => {
    vi.spyOn(apiModule.api, "getAuthProviders").mockResolvedValue({
      google_client_id: "",
      apple_client_id: "",
      passkeys_enabled: false,
    });
    vi.spyOn(apiModule.api, "login").mockResolvedValue({
      access_token: "tok-123",
    });
    vi.spyOn(apiModule.api, "me").mockResolvedValue(undefined as unknown as apiModule.AuthUser);
    const onAuth = vi.fn();

    render(
      <MemoryRouter>
        <AuthPage onAuth={onAuth} />
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Secret123!" } });
    fireEvent.submit(screen.getByLabelText("Email").closest("form")!);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Sign-in succeeded, but user profile could not be loaded\./i,
    );
    expect(onAuth).not.toHaveBeenCalled();
  });
});
