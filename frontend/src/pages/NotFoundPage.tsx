import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { PublicHeader } from "../components/PublicHeader";
import { SiteFooter } from "../components/SiteFooter";

export function NotFoundPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <PublicHeader />
      <main id="main-content" className="flex-1 flex items-center justify-center px-4 py-20">
        <div className="max-w-md text-center space-y-4">
          <p className="text-xs font-bold uppercase tracking-wider text-amber-400">Error 404</p>
          <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight text-slate-50">
            Page not found
          </h1>
          <p className="text-sm text-slate-400 leading-relaxed">
            The page you are looking for does not exist or has moved. Head back to the home page or
            sign in to your vault.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
            <Link
              to="/"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-bold transition"
            >
              Back to Home <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-200 border border-slate-700 text-sm font-semibold transition"
            >
              Vault Sign In
            </Link>
          </div>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
