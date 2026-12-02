import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BrandLogo } from "../components/BrandLogo";
import { SiteFooter } from "../components/SiteFooter";
import { api } from "../lib/api";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const token = (searchParams.get("token") || "").trim();
  const [status, setStatus] = useState<"loading" | "ok" | "error">(
    token ? "loading" : "error"
  );
  const [message, setMessage] = useState(
    token ? "Verifying your email…" : "Missing verification token."
  );

  useEffect(() => {
    if (!token) return;
    let active = true;
    api
      .verifyEmail(token)
      .then((res) => {
        if (!active) return;
        setStatus("ok");
        setMessage(res.detail || "Email verified. You can sign in.");
      })
      .catch((err: unknown) => {
        if (!active) return;
        setStatus("error");
        setMessage(err instanceof Error ? err.message : "Verification failed.");
      });
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-950/90 px-4 md:px-8 h-16 flex items-center justify-between">
        <Link to="/">
          <BrandLogo size="sm" />
        </Link>
        <Link to="/login" className="text-xs text-slate-400 hover:text-amber-400 transition">
          Sign In
        </Link>
      </header>
      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl p-6 md:p-8 shadow-2xl">
          <BrandLogo size="lg" subtitle="Email verification" />
          <p
            role={status === "error" ? "alert" : undefined}
            className={`mt-6 text-sm leading-relaxed ${
              status === "ok"
                ? "text-emerald-300"
                : status === "error"
                  ? "text-rose-300"
                  : "text-slate-300"
            }`}
          >
            {message}
          </p>
          <Link
            to="/login"
            className="mt-6 inline-flex text-sm font-medium text-amber-400 hover:text-amber-300"
          >
            Continue to sign in
          </Link>
        </div>
      </div>
      <SiteFooter compact />
    </div>
  );
}
