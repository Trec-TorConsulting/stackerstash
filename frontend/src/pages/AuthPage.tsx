import { startAuthentication } from "@simplewebauthn/browser";
import { Eye, EyeOff, KeyRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { BrandLogo } from "../components/BrandLogo";
import { SiteFooter } from "../components/SiteFooter";
import { PRICING_TIERS } from "../data/marketingCatalog";
import { api, getAuthToken, setAuthToken, type AuthUser } from "../lib/api";
import { getSafeNextPath } from "../lib/urlSafety";

interface AuthPageProps {
  onAuth: (user: AuthUser) => void;
  initialMode?: "login" | "register";
}

export function AuthPage({ onAuth, initialMode = "login" }: AuthPageProps) {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const stateEmail =
    typeof (location.state as { email?: unknown } | null)?.email === "string"
      ? (location.state as { email: string }).email
      : "";
  const prefilledEmail = stateEmail || searchParams.get("email") || "";
  const safeNext = getSafeNextPath(searchParams.get("next"));
  const selectedPlan = PRICING_TIERS.find((tier) => tier.id === searchParams.get("plan"));

  const [mode, setMode] = useState<"login" | "register" | "forgot">(initialMode);
  useEffect(() => {
    setMode(initialMode);
    setError(null);
    setInfo(null);
  }, [initialMode]);
  const [email, setEmail] = useState(prefilledEmail);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [displayName, setDisplayName] = useState("");
  const [legalAccepted, setLegalAccepted] = useState(false);
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [providers, setProviders] = useState<{
    google_client_id: string;
    apple_client_id: string;
    passkeys_enabled: boolean;
  }>({ google_client_id: "", apple_client_id: "", passkeys_enabled: true });

  useEffect(() => {
    let active = true;
    api
      .getAuthProviders()
      .then((cfg) => {
        if (active && cfg) setProviders(cfg);
      })
      .catch(() => {
        /* keep defaults */
      });
    return () => {
      active = false;
    };
  }, []);

  async function completeAuth(res: { access_token?: string; user?: AuthUser } | undefined) {
    if (res?.access_token) {
      setAuthToken(res.access_token);
    }
    let nextUser = res?.user;
    if (!nextUser?.id && (res?.access_token || getAuthToken())) {
      nextUser = await api.me();
    }
    if (!nextUser?.id) {
      throw new Error("Sign-in succeeded, but user profile could not be loaded.");
    }
    onAuth(nextUser);
  }

  async function handlePasskeySignIn() {
    setError(null);
    setLoading(true);
    try {
      const { challenge_id, options } = await api.passkeyLoginOptions(email.trim() || undefined);
      const assertion = await startAuthentication({
        optionsJSON: options as unknown as Parameters<typeof startAuthentication>[0]["optionsJSON"],
      });
      const res = await api.passkeyLoginVerify({ challenge_id, credential: assertion });
      if (res?.mfa_required && res.mfa_token) {
        setMfaToken(res.mfa_token);
        setMfaCode("");
        return;
      }
      await completeAuth(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Passkey sign-in failed.");
    } finally {
      setLoading(false);
    }
  }
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    if (mode === "register" && password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    if (mode === "register" && !legalAccepted) {
      setError("You must agree to the Terms of Service and Privacy Policy.");
      return;
    }
    setLoading(true);
    try {
      if (mode === "forgot") {
        const res = await api.forgotPassword({ email });
        setInfo(res.detail || "If that account exists, a reset link has been sent.");
        return;
      }
      if (mfaToken) {
        const res = await api.mfaVerify({ mfa_token: mfaToken, code: mfaCode.trim() });
        await completeAuth(res);
        if (safeNext) {
          navigate(safeNext, { replace: true });
        }
        return;
      }
      const res =
        mode === "register"
          ? await api.register({
              email,
              password,
              display_name: displayName,
              terms_accepted: true,
              privacy_accepted: true,
              plan: searchParams.get("plan") || undefined,
            })
          : await api.login({ email, password });
      if (res && "mfa_required" in res && res.mfa_required && res.mfa_token) {
        setMfaToken(res.mfa_token);
        setMfaCode("");
        return;
      }
      await completeAuth(res);
      if (safeNext) {
        navigate(safeNext, { replace: true });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-950/90 px-4 md:px-8 h-16 flex items-center justify-between">
        <Link to="/">
          <BrandLogo size="sm" />
        </Link>
        <Link to="/" className="text-xs text-slate-400 hover:text-amber-400 transition">
          Back to Home
        </Link>
      </header>
      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 md:p-8 shadow-2xl">
          <div className="mb-6">
            <BrandLogo size="lg" subtitle="Coins, Paper Currency, Slabs & Bullion" />
          </div>

        {mode !== "forgot" && (
          <div className="grid grid-cols-2 gap-2 p-1 bg-slate-950 rounded-xl mb-6 border border-slate-800">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
                setInfo(null);
              }}
              className={`py-2 text-sm font-medium rounded-lg transition ${
                mode === "login" ? "bg-slate-800 text-amber-300" : "text-slate-400"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
                setInfo(null);
              }}
              className={`py-2 text-sm font-medium rounded-lg transition ${
                mode === "register" ? "bg-slate-800 text-amber-300" : "text-slate-400"
              }`}
            >
              Create Vault
            </button>
          </div>
        )}

        {mode === "forgot" && (
          <div className="mb-6">
            <h1 className="text-lg font-semibold text-slate-100">Reset password</h1>
            <p className="mt-1 text-xs text-slate-400">
              Enter your account email and we will send a reset link if it exists.
            </p>
          </div>
        )}

        {mode === "register" && selectedPlan && selectedPlan.id !== "free" && (
          <div className="mb-4 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs leading-relaxed">
            Selected plan: <strong>{selectedPlan.name}</strong> ({selectedPlan.price}
            {selectedPlan.cadence}). Create your vault now, then upgrade from Settings → Billing.
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mb-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm"
          >
            {error}
          </div>
        )}
        {info && (
          <div className="mb-4 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 text-sm">
            {info}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mfaToken ? (
            <div className="space-y-3">
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
                Enter the 6-digit code from your authenticator app (or a recovery code) to finish signing in.
              </div>
              <div>
                <label htmlFor="auth-mfa-code" className="block text-xs font-medium text-slate-400 mb-1">
                  Two-Factor Authentication Code
                </label>
                <input
                  id="auth-mfa-code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  required
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  placeholder="123456"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-slate-100 text-sm font-mono tracking-widest focus:outline-none focus:border-amber-500"
                />
              </div>
              <button
                type="button"
                onClick={() => {
                  setMfaToken(null);
                  setMfaCode("");
                  setError(null);
                }}
                className="text-xs text-slate-400 hover:text-amber-300 transition"
              >
                ← Back to sign in
              </button>
            </div>
          ) : (
          <>
          {mode === "register" && (
            <div>
              <label htmlFor="auth-display-name" className="block text-xs font-medium text-slate-400 mb-1">
                Display Name
              </label>
              <input
                id="auth-display-name"
                type="text"
                autoComplete="name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="e.g. Alex"
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-slate-100 text-sm focus:outline-none focus:border-amber-500"
              />
            </div>
          )}
          <div>
            <label htmlFor="auth-email" className="block text-xs font-medium text-slate-400 mb-1">
              Email
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="collector@example.com"
              className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-slate-100 text-sm focus:outline-none focus:border-amber-500"
            />
          </div>
          {mode !== "forgot" && (
            <div>
              <label htmlFor="auth-password" className="block text-xs font-medium text-slate-400 mb-1">
                Password
              </label>
              <div className="relative">
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={mode === "register" ? 8 : undefined}
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full px-3.5 py-2.5 pr-10 rounded-xl bg-slate-950 border border-slate-800 text-slate-100 text-sm focus:outline-none focus:border-amber-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 p-1"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>
          )}
          {mode === "register" && (
            <div>
              <label htmlFor="auth-confirm-password" className="block text-xs font-medium text-slate-400 mb-1">
                Confirm Password
              </label>
              <input
                id="auth-confirm-password"
                type={showPassword ? "text" : "password"}
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-slate-100 text-sm focus:outline-none focus:border-amber-500"
              />
            </div>
          )}
          {mode === "register" && (
            <label
              htmlFor="auth-legal-accept"
              className="flex items-start gap-2.5 text-xs text-slate-300 leading-relaxed cursor-pointer"
            >
              <input
                id="auth-legal-accept"
                type="checkbox"
                checked={legalAccepted}
                onChange={(e) => setLegalAccepted(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-700 bg-slate-950 text-amber-500 focus:ring-amber-500"
              />
              <span>
                I agree to the{" "}
                <Link to="/terms" className="text-amber-400 hover:underline">
                  Terms of Service
                </Link>{" "}
                and{" "}
                <Link to="/privacy" className="text-amber-400 hover:underline">
                  Privacy Policy
                </Link>
                .
              </span>
            </label>
          )}
          </>
          )}
          <button
            type="submit"
            disabled={loading || (mode === "register" && !legalAccepted)}
            className="w-full py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm transition disabled:opacity-50"
          >
            {loading
              ? "Please wait..."
              : mode === "login"
                ? "Sign In"
                : mode === "forgot"
                  ? "Send reset link"
                  : "Create Account"}
          </button>
          {mode === "login" && (
            <>
              <div className="pt-2 space-y-2 border-t border-slate-800/80">
                <button
                  type="button"
                  disabled={loading}
                  onClick={handlePasskeySignIn}
                  className="w-full inline-flex items-center justify-center gap-2 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 font-medium text-xs transition disabled:opacity-50"
                >
                  <KeyRound className="h-4 w-4 text-amber-400" />
                  Sign in with Passkey
                </button>
                {providers.google_client_id && (
                  <button
                    type="button"
                    data-testid="google-signin-btn"
                    className="w-full py-2.5 rounded-xl bg-slate-950 border border-slate-700 hover:border-slate-500 text-slate-100 font-medium text-xs transition"
                  >
                    Continue with Google
                  </button>
                )}
                {providers.apple_client_id && (
                  <button
                    type="button"
                    data-testid="apple-signin-btn"
                    className="w-full py-2.5 rounded-xl bg-slate-950 border border-slate-700 hover:border-slate-500 text-slate-100 font-medium text-xs transition"
                  >
                    Continue with Apple
                  </button>
                )}
              </div>
              <button
              type="button"
              onClick={() => {
                setMode("forgot");
                setError(null);
                setInfo(null);
                setPassword("");
              }}
              className="w-full text-center text-xs text-slate-400 hover:text-amber-400 transition"
            >
              Forgot password?
            </button>
            </>
          )}
          {mode === "forgot" && (
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
                setInfo(null);
              }}
              className="w-full text-center text-xs text-slate-400 hover:text-amber-400 transition"
            >
              Back to sign in
            </button>
          )}
        </form>
        </div>
      </div>
      <SiteFooter compact />
    </div>
  );
}

