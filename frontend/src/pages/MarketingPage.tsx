import {
  ArrowRight,
  Camera,
  Check,
  ChevronDown,
  Coins,
  FileSpreadsheet,
  FolderTree,
  Lock,
  Mail,
  Server,
  Smartphone,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Users,
} from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { BrandLogo } from "../components/BrandLogo";
import { PublicHeader } from "../components/PublicHeader";
import { SeoHead } from "../components/SeoHead";
import { SiteFooter } from "../components/SiteFooter";
import {
  APP_STORE_URL,
  ASSET_CATEGORIES,
  ASSET_PILLS,
  BRAND_NAME,
  DEDICATED_INQUIRY_MAILTO,
  FAQ_ITEMS,
  FEATURE_PILLARS,
  GITHUB_RELEASES_URL,
  GITHUB_REPO_URL,
  GRADING_SERVICES,
  LEGAL_EFFECTIVE_DATE,
  LEGAL_ENTITY_DBA,
  LEGAL_ENTITY_NAME,
  LEGAL_GOVERNING_LAW,
  LEGAL_POLICY_VERSION,
  LEGAL_VENUE,
  NATIVE_APP_PLATFORMS,
  PLAY_STORE_URL,
  PRICING_TIERS,
  PRIVACY_EMAIL,
  SECURITY_EMAIL,
  SECURITY_HIGHLIGHTS,
  SELF_HOSTED_OPTION,
  SHOWCASE_TABS,
  SITE_ORIGIN,
  SUBPROCESSORS,
  SUPPORT_EMAIL,
  type PricingTier,
} from "../data/marketingCatalog";

export type MarketingSection =
  | "home"
  | "features"
  | "pricing"
  | "security"
  | "privacy"
  | "terms";

interface MarketingPageProps {
  section?: MarketingSection;
}

const PILLAR_ICONS: Record<string, typeof Camera> = {
  "capture-forensics": Camera,
  "local-first-ai": Sparkles,
  "multi-source-valuation": TrendingUp,
  "containers-migration": FolderTree,
  "multi-shared-vaults": Users,
  "offline-security-ops": ShieldCheck,
};

function tierCardStyles(accent: PricingTier["accent"]) {
  switch (accent) {
    case "sky":
      return {
        border: "border-slate-800",
        title: "text-sky-400",
        check: "text-sky-400",
        cta: "bg-sky-500/20 hover:bg-sky-500/30 border border-sky-500/40 text-sky-200",
      };
    case "gold":
      return {
        border: "border-amber-500/50",
        title: "text-amber-300",
        check: "text-amber-400",
        cta: "bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold",
      };
    case "violet":
      return {
        border: "border-violet-500/40",
        title: "text-violet-300",
        check: "text-violet-400",
        cta: "bg-violet-500/20 hover:bg-violet-500/30 border border-violet-500/40 text-violet-200",
      };
    case "emerald":
      return {
        border: "border-emerald-500/40",
        title: "text-emerald-300",
        check: "text-emerald-400",
        cta: "bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-emerald-200",
      };
    case "amber":
    default:
      return {
        border: "border-slate-800",
        title: "text-amber-400",
        check: "text-emerald-400",
        cta: "bg-slate-800 hover:bg-slate-700 text-slate-100",
      };
  }
}

function NativeAppsSection() {
  return (
    <section
      id="native-apps"
      aria-labelledby="native-apps-heading"
      className="max-w-7xl mx-auto px-4 md:px-8 py-14 border-b border-slate-800/70"
    >
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
        <div>
          <h2 id="native-apps-heading" className="text-2xl md:text-3xl font-bold tracking-tight text-slate-50">
            Native iOS &amp; Android Apps, Plus the Web PWA
          </h2>
          <p className="mt-1.5 text-sm text-slate-400 max-w-2xl">
            Scan at the bench, price at the show, and review at home—every client shares the same
            vaults, BYOK keys, and live spot engine.
          </p>
        </div>
        <Link
          to="/docs/iphone-scan"
          className="text-xs font-semibold text-amber-400 hover:text-amber-300 shrink-0"
        >
          Mobile capture guide →
        </Link>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {NATIVE_APP_PLATFORMS.map((platform) => {
          const storeUrl =
            platform.id === "ios"
              ? APP_STORE_URL
              : platform.id === "android"
                ? PLAY_STORE_URL
                : "";
          const fallbackTo = platform.id === "pwa" ? "/register" : "/docs/iphone-scan";
          const ctaLabel =
            platform.id === "ios"
              ? storeUrl
                ? "Download on the App Store"
                : "View iOS guide & web app"
              : platform.id === "android"
                ? storeUrl
                  ? "Get it on Google Play"
                  : "Open web app & docs"
                : "Launch Web PWA";
          return (
            <div
              key={platform.id}
              data-testid={`native-platform-${platform.id}`}
              className="rounded-2xl bg-slate-900/70 border border-slate-800 p-5 flex flex-col justify-between gap-4"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <div className="h-9 w-9 rounded-xl bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400">
                    <Smartphone className="h-5 w-5" />
                  </div>
                  <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                    {platform.badge}
                  </span>
                </div>
                <h3 className="text-base font-semibold text-slate-100">{platform.label}</h3>
                <p className="mt-2 text-xs text-slate-400 leading-relaxed">{platform.detail}</p>
              </div>
              {storeUrl ? (
                <a
                  href={storeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-400 hover:text-amber-300"
                >
                  {ctaLabel} <ArrowRight className="h-3.5 w-3.5" />
                </a>
              ) : (
                <Link
                  to={fallbackTo}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-400 hover:text-amber-300"
                >
                  {ctaLabel} <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function CommunityAndUpdatesSection() {
  return (
    <section
      id="community"
      aria-labelledby="community-heading"
      className="max-w-7xl mx-auto px-4 md:px-8 py-14 border-b border-slate-800/70"
    >
      <h2 id="community-heading" className="sr-only">
        Community, interactive demo and product updates
      </h2>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
            Try It Without Signing Up
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">
            Run the read-only melt calculator and grading ROI simulator with real catalog math—no
            account required.
          </p>
          <div className="flex flex-wrap gap-x-4 gap-y-1.5">
            <Link
              to="/tools/melt"
              className="inline-flex items-center gap-1 text-xs font-bold text-amber-400 hover:text-amber-300"
            >
              Melt calculator <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              to="/tools/junk-silver"
              className="inline-flex items-center gap-1 text-xs font-bold text-amber-400 hover:text-amber-300"
            >
              Junk silver <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              to="/tools/gsr"
              className="inline-flex items-center gap-1 text-xs font-bold text-amber-400 hover:text-amber-300"
            >
              GSR <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              to="/specifications"
              className="inline-flex items-center gap-1 text-xs font-bold text-slate-300 hover:text-amber-300"
            >
              Full specs
            </Link>
          </div>
        </div>
        <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
            Open &amp; Community Verified
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">
            Stacker Stash is open source: audit the code, file issues, or self-host. Collectors,
            stackers, and card hobbyists shape the roadmap in public.
          </p>
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs font-bold text-amber-400 hover:text-amber-300"
          >
            Star &amp; review on GitHub <ArrowRight className="h-3.5 w-3.5" />
          </a>
        </div>
        <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">
            Changelog &amp; Product Updates
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">
            Follow every release on GitHub, or confirm your email for occasional product update
            notes.
          </p>
          <NewsletterSubscribeForm />
          <a
            href={GITHUB_RELEASES_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs font-bold text-amber-400 hover:text-amber-300"
          >
            GitHub releases <ArrowRight className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>
    </section>
  );
}

function NewsletterSubscribeForm() {
  const [email, setEmail] = useState("");
  const [status, setStatus] = useState<"idle" | "submitting" | "done" | "error">("idle");
  const [feedback, setFeedback] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setStatus("submitting");
    setFeedback(null);
    try {
      const resp = await fetch("/api/v1/public/newsletter/subscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim() }),
      });
      const body = await resp.json().catch(() => ({}));
      if (resp.ok) {
        setStatus("done");
        setFeedback(
          body.detail ||
            "If this address is eligible, check your email for a confirmation link.",
        );
        setEmail("");
      } else {
        setStatus("error");
        setFeedback(body.detail || "Newsletter signup is temporarily unavailable.");
      }
    } catch {
      setStatus("error");
      setFeedback("Unable to submit newsletter signup right now.");
    }
  }

  return (
    <form onSubmit={handleSubmit} aria-label="Product updates newsletter" className="space-y-2">
      <div className="flex gap-2">
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@example.com"
          aria-label="Email address for product updates"
          className="flex-1 min-w-0 rounded-lg bg-slate-950 border border-slate-700 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500"
        />
        <button
          type="submit"
          disabled={status === "submitting"}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 text-xs font-semibold hover:bg-amber-400 disabled:opacity-60 shrink-0"
        >
          <Mail className="h-3.5 w-3.5" />
          {status === "submitting" ? "Sending…" : "Subscribe"}
        </button>
      </div>
      {feedback && (
        <p
          role="status"
          className={`text-xs ${status === "error" ? "text-amber-300" : "text-emerald-400"}`}
        >
          {feedback}
        </p>
      )}
    </form>
  );
}

function AssetsAndFeaturesSection() {
  const [activeTabId, setActiveTabId] = useState(SHOWCASE_TABS[0].id);
  const activeTab = SHOWCASE_TABS.find((t) => t.id === activeTabId) ?? SHOWCASE_TABS[0];

  return (
    <>
      <section id="assets" className="border-b border-slate-800/70 bg-slate-900/30">
        <div className="max-w-7xl mx-auto px-4 md:px-8 py-12 space-y-8">
          <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Coins className="h-4 w-4 text-amber-400 shrink-0" />
              One Vault for Every Asset Class &amp; Grading Service:
            </div>
            <div className="flex flex-wrap gap-2">
              {ASSET_PILLS.map((pill) => (
                <span
                  key={pill}
                  className="px-3 py-1 rounded-full text-xs bg-slate-900 border border-slate-800 text-slate-300"
                >
                  {pill}
                </span>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
            {ASSET_CATEGORIES.map((asset) => (
              <div
                key={asset.id}
                className="rounded-2xl bg-slate-900/70 border border-slate-800 p-5 flex flex-col justify-between"
              >
                <div>
                  <span className="inline-block text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-500/10 text-amber-300 border border-amber-500/25 mb-3">
                    {asset.badge}
                  </span>
                  <h3 className="text-base font-semibold text-slate-100">{asset.label}</h3>
                  <p className="mt-2 text-xs text-slate-400 leading-relaxed">{asset.summary}</p>
                </div>
                <ul className="mt-4 pt-3 border-t border-slate-800/80 space-y-1.5 text-xs text-slate-300">
                  {asset.highlights.map((h) => (
                    <li key={h} className="flex items-start gap-2">
                      <Check className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{h}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <div className="rounded-2xl bg-slate-900/60 border border-slate-800 p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 text-xs">
            <div>
              <span className="font-semibold text-slate-200">Supported Grading Slabs: </span>
              <span className="text-slate-400">
                Numismatic ({GRADING_SERVICES.numismatic.join(", ")}) &amp; Cards (
                {GRADING_SERVICES.cards.join(", ")})
              </span>
            </div>
            <Link to="/specifications" className="text-amber-400 hover:text-amber-300 font-semibold shrink-0">
              Explore full specifications →
            </Link>
          </div>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-4 md:px-8 py-14 border-b border-slate-800/70">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
          <div>
            <h2 className="text-2xl md:text-3xl font-bold tracking-tight text-slate-50">
              Inspect Real Platform Workflows
            </h2>
            <p className="mt-1.5 text-sm text-slate-400">
              Switch between capture, appraisal, and multi-vault collaboration flows.
            </p>
          </div>
          <div role="tablist" aria-label="Platform workflow showcase" className="flex flex-wrap gap-2">
            {SHOWCASE_TABS.map((tab) => {
              const selected = tab.id === activeTab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setActiveTabId(tab.id)}
                  className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition border ${
                    selected
                      ? "bg-amber-500 text-slate-950 border-amber-400"
                      : "bg-slate-900 text-slate-300 border-slate-800 hover:border-slate-700"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        <div
          role="tabpanel"
          className="rounded-2xl bg-slate-900/80 border border-slate-800 p-6 md:p-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center"
        >
          <div className="lg:col-span-7 space-y-4">
            <h3 className="text-xl font-bold text-slate-50">{activeTab.headline}</h3>
            <p className="text-sm text-slate-300 leading-relaxed">{activeTab.summary}</p>
            <ol className="space-y-2.5 text-sm text-slate-200">
              {activeTab.steps.map((step, idx) => (
                <li key={step} className="flex items-start gap-3">
                  <span className="h-6 w-6 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-300 text-xs font-bold flex items-center justify-center shrink-0">
                    {idx + 1}
                  </span>
                  <span>{step}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="lg:col-span-5 space-y-3">
            <img
              src={activeTab.screenshotSrc}
              alt={activeTab.screenshotAlt}
              loading="lazy"
              className="w-full rounded-xl border border-slate-800 bg-slate-950 object-cover shadow-lg"
            />
            <div className="grid grid-cols-1 gap-2.5">
              {activeTab.metrics.map((metric) => (
                <div
                  key={metric.label}
                  className="rounded-xl bg-slate-950/80 border border-slate-800 px-4 py-3 flex items-center justify-between"
                >
                  <span className="text-xs text-slate-400">{metric.label}</span>
                  <span className="text-xs font-semibold text-amber-300">{metric.value}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section id="features" className="max-w-7xl mx-auto px-4 md:px-8 py-16 md:py-20">
        <div className="text-center max-w-2xl mx-auto mb-12">
          <h2 className="text-3xl font-bold tracking-tight text-slate-50">
            Everything You Need to Manage Your Stack
          </h2>
          <p className="mt-2 text-sm text-slate-400">
            Engineered for collector accuracy, encrypted privacy, and offline coin-show speed.
          </p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {FEATURE_PILLARS.map((pillar) => {
            const Icon = PILLAR_ICONS[pillar.id] ?? FileSpreadsheet;
            return (
              <div
                key={pillar.id}
                className="rounded-2xl bg-slate-900/60 border border-slate-800 p-6 hover:border-amber-500/30 transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-4">
                    <div className="h-10 w-10 rounded-xl bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                      {pillar.badge}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-slate-100">{pillar.title}</h3>
                  <p className="mt-2 text-sm text-slate-400 leading-relaxed">{pillar.summary}</p>
                </div>
                <ul className="mt-4 pt-4 border-t border-slate-800/80 space-y-2 text-xs text-slate-300">
                  {pillar.bullets.map((bullet) => (
                    <li key={bullet} className="flex items-start gap-2">
                      <Check className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{bullet}</span>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </section>
    </>
  );
}

function PricingAndFaqSection() {
  const [openFaqId, setOpenFaqId] = useState<string | null>(FAQ_ITEMS[0].id);
  const [billingInterval, setBillingInterval] = useState<"monthly" | "annual">("monthly");

  return (
    <>
      <section id="tiers" className="border-t border-slate-800/80 bg-slate-900/40">
        <div className="max-w-7xl mx-auto px-4 md:px-8 py-16">
          <div className="text-center mb-10">
            <h2 className="text-2xl md:text-3xl font-bold text-slate-50">
              Simple, Collector-First Access
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              CSV import, encrypted BYOK AI, and Shared Vaults included on every plan.
            </p>
            <div
              role="group"
              aria-label="Billing interval"
              className="mt-5 inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 p-1 text-xs font-semibold"
            >
              {(
                [
                  ["monthly", "Monthly"],
                  ["annual", "Annual"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={billingInterval === key}
                  onClick={() => setBillingInterval(key)}
                  className={`px-4 py-1.5 rounded-full transition ${
                    billingInterval === key
                      ? "bg-amber-500 text-slate-950"
                      : "text-slate-300 hover:text-slate-100"
                  }`}
                >
                  {label}
                  {key === "annual" && (
                    <span className="ml-1.5 text-[10px] uppercase tracking-wide">Save 2 months</span>
                  )}
                </button>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-5">
            {PRICING_TIERS.map((tier) => {
              const styles = tierCardStyles(tier.accent);
              const showAnnual = billingInterval === "annual" && Boolean(tier.annualPrice);
              return (
                <div
                  key={tier.id}
                  className={`rounded-2xl bg-slate-900 border ${styles.border} p-6 flex flex-col justify-between`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <div className={`text-sm font-semibold ${styles.title}`}>{tier.name}</div>
                      {tier.badge && (
                        <span className="text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40">
                          {tier.badge}
                        </span>
                      )}
                    </div>
                    <div className="mt-2 text-3xl font-extrabold text-slate-50">
                      {showAnnual ? tier.annualPrice : tier.price}
                      {tier.price !== "$0" && (
                        <span className="text-sm font-normal text-slate-400">
                          {showAnnual ? "/yr" : tier.cadence}
                        </span>
                      )}
                    </div>
                    <p className="mt-1.5 text-xs text-slate-400">{tier.summary}</p>
                    <ul className="mt-5 space-y-2.5 text-sm text-slate-300">
                      {tier.features.map((feat) => (
                        <li key={feat} className="flex items-center gap-2">
                          <Check className={`h-4 w-4 ${styles.check} shrink-0`} />
                          <span>{feat}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                  {tier.id === "dedicated" ? (
                    <a
                      href={DEDICATED_INQUIRY_MAILTO}
                      className={`mt-6 block text-center py-2.5 rounded-xl text-sm font-semibold transition ${styles.cta}`}
                    >
                      {tier.ctaLabel}
                    </a>
                  ) : (
                    <Link
                      to={`/register?plan=${tier.id}`}
                      className={`mt-6 block text-center py-2.5 rounded-xl text-sm font-semibold transition ${styles.cta}`}
                    >
                      {tier.ctaLabel}
                    </Link>
                  )}
                </div>
              );
            })}
          </div>

          <div className="mt-8 rounded-2xl bg-slate-900/90 border border-slate-800 p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400">
                <Server className="h-4 w-4" />
                {SELF_HOSTED_OPTION.name}
              </div>
              <p className="text-sm text-slate-300 max-w-2xl">{SELF_HOSTED_OPTION.summary}</p>
              <div className="flex flex-wrap gap-x-5 gap-y-1.5 pt-1 text-xs text-slate-400">
                {SELF_HOSTED_OPTION.highlights.map((item) => (
                  <span key={item} className="inline-flex items-center gap-1.5">
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                    {item}
                  </span>
                ))}
              </div>
            </div>
            <a
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-sm font-semibold transition shrink-0"
            >
              View Self-Hosting on GitHub <ArrowRight className="h-4 w-4" />
            </a>
          </div>
        </div>
      </section>

      <section id="faq" className="border-t border-slate-800/80 max-w-4xl mx-auto px-4 md:px-8 py-16">
        <div className="text-center mb-10">
          <h2 className="text-2xl md:text-3xl font-bold text-slate-50">Frequently Asked Questions</h2>
          <p className="mt-2 text-sm text-slate-400">
            Clear answers about BYOK security, offline mode, CSV migration, and self-hosting.
          </p>
        </div>
        <div className="space-y-3">
          {FAQ_ITEMS.map((faq) => {
            const expanded = openFaqId === faq.id;
            return (
              <div key={faq.id} className="rounded-2xl bg-slate-900/70 border border-slate-800 overflow-hidden">
                <button
                  type="button"
                  aria-expanded={expanded}
                  onClick={() => setOpenFaqId(expanded ? null : faq.id)}
                  className="w-full px-5 py-4 flex items-center justify-between gap-4 text-left text-sm font-semibold text-slate-100 hover:bg-slate-900 transition"
                >
                  <span>{faq.question}</span>
                  <ChevronDown
                    className={`h-4 w-4 text-slate-400 shrink-0 transition-transform ${
                      expanded ? "rotate-180" : ""
                    }`}
                  />
                </button>
                {expanded && (
                  <div className="px-5 pb-4 text-sm text-slate-300 leading-relaxed border-t border-slate-800/70 pt-3">
                    {faq.answer}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </>
  );
}

function LegalCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 space-y-3">
      <h2 className="text-lg font-semibold text-slate-100">{title}</h2>
      <div className="space-y-3 text-sm text-slate-300 leading-relaxed">{children}</div>
    </div>
  );
}

function SecurityTrustSection() {
  return (
    <section className="max-w-5xl mx-auto px-4 md:px-8 py-14 space-y-8">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {SECURITY_HIGHLIGHTS.map((item) => (
          <div key={item.id} className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6">
            <div className="flex items-center gap-2.5 text-amber-400 font-semibold text-sm mb-2">
              <Lock className="h-4 w-4" />
              <span>{item.title}</span>
            </div>
            <p className="text-sm text-slate-300 leading-relaxed">{item.detail}</p>
          </div>
        ))}
      </div>

      <LegalCard title="Transport, Session &amp; Backup Posture">
        <p>
          Hosted traffic is served over HTTPS/TLS. Session authentication uses short-lived JWTs with
          workspace-scoped API access (`X-Workspace-Id`). Application and media backups are retained
          for disaster recovery and are not used for advertising. Media objects are served through
          HMAC-signed URLs after Pillow sanitization.
        </p>
      </LegalCard>

      <LegalCard title="Coordinated Vulnerability Disclosure (CVD)">
        <p>
          We welcome good-faith security research against the hosted {BRAND_NAME} service and the
          public open-source repository. Please report suspected vulnerabilities exclusively to{" "}
          <a href={`mailto:${SECURITY_EMAIL}`} className="text-amber-400 hover:underline">
            {SECURITY_EMAIL}
          </a>
          . Do not exfiltrate personal data, disrupt production availability, or access accounts you
          do not own.
        </p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>
            <strong className="text-slate-100">Acknowledgement SLA:</strong> we aim to acknowledge
            valid reports within <strong className="text-slate-100">3 business days</strong>.
          </li>
          <li>
            <strong className="text-slate-100">Triage SLA:</strong> we aim to provide an initial
            severity assessment within <strong className="text-slate-100">7 business days</strong>.
          </li>
          <li>
            Preferred languages: English. Include steps to reproduce, affected URLs/versions, and
            impact.
          </li>
          <li>
            Machine-readable disclosure:{" "}
            <a
              href={`${SITE_ORIGIN}/.well-known/security.txt`}
              className="text-amber-400 hover:underline"
            >
              /.well-known/security.txt
            </a>{" "}
            (RFC 9116).
          </li>
        </ul>
      </LegalCard>

      <div className="rounded-2xl bg-slate-900 border border-slate-800 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-slate-100">Security Contact &amp; Verification</h2>
          <p className="text-xs text-slate-400 mt-1">
            Report vulnerabilities to {SECURITY_EMAIL}, or inspect our security tests on GitHub.
            General product questions remain at {SUPPORT_EMAIL}.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <a
            href={`mailto:${SECURITY_EMAIL}`}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
          >
            <Mail className="h-3.5 w-3.5" /> {SECURITY_EMAIL}
          </a>
          <a
            href={GITHUB_REPO_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
          >
            GitHub
          </a>
          <Link
            to="/register"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-xs font-bold text-slate-950"
          >
            Create Free Vault <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </section>
  );
}

function PrivacyPolicySection() {
  return (
    <section className="max-w-4xl mx-auto px-4 md:px-8 py-14 space-y-6 text-sm text-slate-300 leading-relaxed">
      <LegalCard title="Effective Date, Version &amp; Data Controller">
        <p>
          <strong className="text-slate-100">Effective date:</strong> {LEGAL_EFFECTIVE_DATE} ·{" "}
          <strong className="text-slate-100">Version:</strong> {LEGAL_POLICY_VERSION}
        </p>
        <p>
          The data controller for the hosted {BRAND_NAME} service at {SITE_ORIGIN} is{" "}
          <strong className="text-slate-100">
            {LEGAL_ENTITY_NAME} d/b/a {LEGAL_ENTITY_DBA}
          </strong>
          . Privacy inquiries and GDPR/CCPA requests:{" "}
          <a href={`mailto:${PRIVACY_EMAIL}`} className="text-amber-400 hover:underline">
            {PRIVACY_EMAIL}
          </a>
          .
        </p>
        <p>
          We do not sell personal information or run third-party advertising trackers on the product
          or marketing site.
        </p>
      </LegalCard>

      <LegalCard title="Information Collected &amp; GDPR Lawful Bases (Art. 6)">
        <p>Depending on how you use {BRAND_NAME}, we may process:</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>
            <strong className="text-slate-100">Account data</strong> — email, password hash, profile
            fields, workspace memberships (contract / Art. 6(1)(b)).
          </li>
          <li>
            <strong className="text-slate-100">Vault content</strong> — catalog items, photos,
            containers, notes, and valuations you save (contract / Art. 6(1)(b)).
          </li>
          <li>
            <strong className="text-slate-100">Billing data</strong> — Stripe customer/subscription
            identifiers and plan status; card details are handled by Stripe (contract / Art. 6(1)(b);
            legal obligation for tax records where applicable).
          </li>
          <li>
            <strong className="text-slate-100">Security &amp; diagnostic logs</strong> — IP address,
            user agent, request metadata, and error telemetry for abuse prevention and reliability
            (legitimate interests / Art. 6(1)(f)).
          </li>
          <li>
            <strong className="text-slate-100">Optional BYOK credentials</strong> — API keys you
            store for AI/market providers, encrypted at rest with Fernet (consent / contract for the
            features you enable).
          </li>
        </ul>
      </LegalCard>

      <LegalCard title="AI Vision &amp; BYOK Data Processing">
        <p>
          <strong className="text-slate-100">Local-first path:</strong> RapidOCR and optional
          self-hosted Ollama process images on infrastructure you control (or our workers configured
          for local inference) and do not require sending photos to Google Gemini.
        </p>
        <p>
          <strong className="text-slate-100">Cloud AI path:</strong> when Gemini, OpenRouter, Groq,
          or similar providers are enabled (platform default or your BYOK), selected capture images
          and/or extracted text may be transmitted to that provider solely to identify or describe
          collectibles. Shared-vault collaborators may trigger owner-backed BYOK inference without
          seeing plaintext keys.
        </p>
        <p>
          Market/grading APIs (PCGS, Greysheet, Numista, PriceCharting, PSA, TCGplayer, Collectr,
          etc.) receive only the query parameters needed for comps or verification—not your full
          vault dump.
        </p>
      </LegalCard>

      <LegalCard title="Sub-Processor Directory">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-700 text-slate-200">
                <th className="py-2 pr-3 font-semibold">Provider</th>
                <th className="py-2 pr-3 font-semibold">Category</th>
                <th className="py-2 pr-3 font-semibold">Purpose</th>
                <th className="py-2 pr-3 font-semibold">Location</th>
                <th className="py-2 font-semibold">Optional</th>
              </tr>
            </thead>
            <tbody>
              {SUBPROCESSORS.map((sp) => (
                <tr key={sp.id} className="border-b border-slate-800/80 align-top">
                  <td className="py-2 pr-3 text-slate-100">{sp.name}</td>
                  <td className="py-2 pr-3">{sp.category}</td>
                  <td className="py-2 pr-3">{sp.purpose}</td>
                  <td className="py-2 pr-3">{sp.location}</td>
                  <td className="py-2">{sp.optional ? "Yes" : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </LegalCard>

      <LegalCard title="Client-Side Storage &amp; Offline Caches">
        <p>
          The Progressive Web App stores operational state in browser storage—not advertising
          cookies:
        </p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>
            <strong className="text-slate-100">localStorage</strong> — JWT/session tokens and
            workspace selection for signed-in sessions.
          </li>
          <li>
            <strong className="text-slate-100">IndexedDB</strong> (e.g.{" "}
            <code className="text-amber-300/90">stackerstash-offline</code>) — offline drafts and
            cached vault snapshots for low-signal venues.
          </li>
          <li>
            <strong className="text-slate-100">Workbox Cache Storage</strong> — static assets and
            NetworkFirst API caches scoped per user/workspace where applicable.
          </li>
        </ul>
        <p>You can clear these stores via browser settings or by signing out / uninstalling the PWA.</p>
      </LegalCard>

      <LegalCard title="Retention, Backups, Export &amp; Account Deletion">
        <p>
          Account and vault data are retained while your account remains active. Backups supporting
          disaster recovery are retained on a rolling schedule and purged according to operational
          retention windows. Application/security logs are retained only as long as needed for
          reliability, abuse investigation, and legal compliance.
        </p>
        <p>
          Export your vault as CSV or JSON from the Collection page at any time. Permanently delete
          your account and owned vault data from Settings; Stripe subscriptions are canceled as part
          of hosted account deletion workflows. Contact{" "}
          <a href={`mailto:${PRIVACY_EMAIL}`} className="text-amber-400 hover:underline">
            {PRIVACY_EMAIL}
          </a>{" "}
          if you need assistance.
        </p>
      </LegalCard>

      <LegalCard title="GDPR &amp; CCPA/CPRA Rights">
        <p>
          Subject to applicable law, you may request access, correction, deletion, portability,
          restriction, or objection to certain processing. California residents may request to know,
          delete, or correct personal information and to opt out of “sale” or “sharing” as those
          terms are defined under CCPA/CPRA—we do not sell personal information and do not share it
          for cross-context behavioral advertising.
        </p>
        <p>
          Submit requests to{" "}
          <a href={`mailto:${PRIVACY_EMAIL}`} className="text-amber-400 hover:underline">
            {PRIVACY_EMAIL}
          </a>
          . We will verify identity reasonably and respond within the statutory timeframe. You may
          also contact{" "}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="text-amber-400 hover:underline">
            {SUPPORT_EMAIL}
          </a>{" "}
          for product help.
        </p>
      </LegalCard>
    </section>
  );
}

function TermsOfServiceSection() {
  return (
    <section className="max-w-4xl mx-auto px-4 md:px-8 py-14 space-y-6 text-sm text-slate-300 leading-relaxed">
      <LegalCard title="Contracting Entity, Effective Date &amp; Eligibility">
        <p>
          <strong className="text-slate-100">Effective date:</strong> {LEGAL_EFFECTIVE_DATE} ·{" "}
          <strong className="text-slate-100">Version:</strong> {LEGAL_POLICY_VERSION}
        </p>
        <p>
          These Terms of Service form a binding agreement between you and{" "}
          <strong className="text-slate-100">
            {LEGAL_ENTITY_NAME} d/b/a {LEGAL_ENTITY_DBA}
          </strong>{" "}
          for use of the hosted {BRAND_NAME} service at {SITE_ORIGIN}. You must be at least 18 years
          old (or the age of majority in your jurisdiction) and able to form a binding contract.
        </p>
      </LegalCard>

      <LegalCard title="Hosted Plans, Recurring Billing, Cancellation &amp; Refunds">
        <p>
          Hosted tiers include Collector Vault (Free), Plus ($9.99/mo or $99/yr), Unlimited
          ($19.99/mo or $199/yr), Dealer Pro ($59.99/mo or $599/yr), and Dedicated Server
          ($99.99/mo or $999/yr). Annual plans are billed once per year and renew automatically via
          Stripe until canceled. Cancel anytime through the billing portal or Settings; access continues through
          the end of the current paid period unless otherwise stated at checkout.
        </p>
        <p>
          Fees are generally non-refundable except where required by law or explicitly offered in
          writing. Failed payments may suspend paid features until resolved. Dedicated Server
          provisioning is subject to availability and acceptable-use review.
        </p>
      </LegalCard>

      <LegalCard title="Self-Hosted Deployment License Boundary">
        <p>
          Self-hosted / open-source deployments run on infrastructure you control under the project
          license published on GitHub. These Terms govern the hosted SaaS only; self-hosted operators
          are responsible for their own compliance, backups, secrets, and end-user privacy notices.
          Setting <code className="text-amber-300/90">BILLING_ENFORCE_TIERS=false</code> does not
          grant rights to resell the hosted service as {BRAND_NAME} without a separate agreement.
        </p>
      </LegalCard>

      <LegalCard title="Acceptable Use &amp; Appraisal Disclaimers">
        <p>
          You may not abuse the service: no unauthorized scanning of others&apos; systems, no malware
          uploads, no attempts to bypass quotas/RBAC/tenant isolation, and no unlawful content. Spot
          melt floors, estimated raw grades, grading ROI, and marketplace comps are informational
          portfolio tools—not insurance underwriting, investment advice, certified grading, or a
          guarantee of sale price.
        </p>
      </LegalCard>

      <LegalCard title="Intellectual Property, Warranties, Liability &amp; Indemnification">
        <p>
          {LEGAL_ENTITY_NAME} and its licensors retain all rights in the hosted software, branding,
          and documentation. You retain rights in your vault content and grant us a limited license
          to host, process, and display that content solely to operate the service.
        </p>
        <p>
          THE SERVICE IS PROVIDED &quot;AS IS&quot; WITHOUT WARRANTIES OF MERCHANTABILITY, FITNESS
          FOR A PARTICULAR PURPOSE, OR NON-INFRINGEMENT, TO THE MAXIMUM EXTENT PERMITTED BY LAW. TO
          THE MAXIMUM EXTENT PERMITTED BY LAW, {LEGAL_ENTITY_NAME.toUpperCase()}&apos;S TOTAL
          LIABILITY ARISING FROM THESE TERMS OR THE SERVICE SHALL NOT EXCEED THE AMOUNTS YOU PAID TO
          US FOR THE SERVICE IN THE TWELVE (12) MONTHS PRECEDING THE CLAIM (OR USD $100 IF YOU ARE ON
          THE FREE TIER).
        </p>
        <p>
          You agree to indemnify and hold harmless {LEGAL_ENTITY_NAME} from claims arising out of
          your vault content, misuse of the service, or violation of these Terms, except to the
          extent caused by our willful misconduct.
        </p>
      </LegalCard>

      <LegalCard title="Governing Law &amp; Contact">
        <p>
          These Terms are governed by the laws of the {LEGAL_GOVERNING_LAW}, without regard to
          conflict-of-law rules. Exclusive venue for disputes lies in the {LEGAL_VENUE}, except where
          prohibited by consumer-protection law.
        </p>
        <p>
          Questions:{" "}
          <a href={`mailto:${SUPPORT_EMAIL}`} className="text-amber-400 hover:underline">
            {SUPPORT_EMAIL}
          </a>
          . Privacy:{" "}
          <a href={`mailto:${PRIVACY_EMAIL}`} className="text-amber-400 hover:underline">
            {PRIVACY_EMAIL}
          </a>
          . Security:{" "}
          <a href={`mailto:${SECURITY_EMAIL}`} className="text-amber-400 hover:underline">
            {SECURITY_EMAIL}
          </a>
          .
        </p>
        <div className="pt-2">
          <Link to="/register" className="text-amber-400 hover:text-amber-300 font-semibold">
            Create a free vault →
          </Link>
        </div>
      </LegalCard>
    </section>
  );
}

function LegalDocumentSection({ kind }: { kind: "privacy" | "terms" }) {
  return kind === "privacy" ? <PrivacyPolicySection /> : <TermsOfServiceSection />;
}

export function MarketingPage({ section = "home" }: MarketingPageProps) {
  const isHome = section === "home";

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <SeoHead />
      <PublicHeader />

      <main id="main-content" className="flex-1">
        {isHome ? (
          <>
            <section className="relative overflow-hidden border-b border-slate-800/70">
              <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(245,158,11,0.14),transparent_55%)] pointer-events-none" />
              <div className="max-w-7xl mx-auto px-4 md:px-8 py-16 md:py-24 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
                <div className="lg:col-span-6">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs font-semibold mb-5">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Built for Collectors &amp; Precious-Metals Stackers
                  </div>
                  <h1 className="text-4xl md:text-5xl font-extrabold tracking-tight text-slate-50 leading-tight">
                    Track Every Coin, Note &amp; Bar with{" "}
                    <span className="text-amber-400">Live Melt &amp; Market</span> Precision.
                  </h1>
                  <p className="mt-5 text-base md:text-lg text-slate-400 leading-relaxed">
                    Replace spreadsheets with a unified vault—native iOS &amp; Android apps plus an
                    installable PWA—for coins (including 2×2 flips), paper banknotes, Goldbacks, bullion,
                    trading cards, and graded slabs with holder + coin photos, backed by local-first AI,
                    tiered platform scans without BYOK, and shared RBAC vaults.
                  </p>
                  <div className="mt-8 flex flex-wrap gap-3">
                    <Link
                      to="/register"
                      className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm transition"
                    >
                      Open Your Free Vault <ArrowRight className="h-4 w-4" />
                    </Link>
                    <Link
                      to="/login"
                      className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-slate-900 border border-slate-700 hover:border-slate-600 text-slate-200 font-semibold text-sm transition"
                    >
                      Sign In
                    </Link>
                  </div>
                </div>

                <div className="lg:col-span-6">
                  <div className="rounded-2xl bg-slate-900/90 border border-slate-800 p-6 shadow-2xl">
                    <div className="flex items-center justify-between border-b border-slate-800 pb-4 mb-5">
                      <BrandLogo size="sm" subtitle="Main Family Safe" />
                      <span className="text-[11px] px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-medium">
                        5-Metal Spot Synced
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-3 mb-4">
                      <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-4">
                        <div className="text-xs text-slate-400">Total Market Value</div>
                        <div className="mt-1 text-2xl font-bold text-slate-50">$48,920.00</div>
                        <div className="mt-1 text-xs text-emerald-400">+$6,410.00 unrealized</div>
                      </div>
                      <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-4">
                        <div className="text-xs text-slate-400">Total Melt Value</div>
                        <div className="mt-1 text-2xl font-bold text-amber-400">$39,150.00</div>
                        <div className="mt-1 text-xs text-slate-400">GSR 88.4:1 • 412.5 ozt</div>
                      </div>
                    </div>
                    <div className="space-y-2.5 text-xs">
                      <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-950/60 border border-slate-800/80">
                        <span className="font-medium text-slate-200">1921 Morgan Silver Dollar (MS64)</span>
                        <span className="text-amber-300 font-semibold">PCGS • $145.00</span>
                      </div>
                      <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-950/60 border border-slate-800/80">
                        <span className="font-medium text-slate-200">24K Utah 50 Goldback Note</span>
                        <span className="text-amber-300 font-semibold">Goldback • $275.00</span>
                      </div>
                      <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-950/60 border border-slate-800/80">
                        <span className="font-medium text-slate-200">1999 Base Set Charizard Holo (PSA 9)</span>
                        <span className="text-amber-300 font-semibold">PSA Pop • $1,840.00</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </section>

            <AssetsAndFeaturesSection />
            <NativeAppsSection />
            <PricingAndFaqSection />
            <CommunityAndUpdatesSection />
          </>
        ) : (
          <>
            <section className="border-b border-slate-800/80 bg-slate-900/30">
              <div className="max-w-5xl mx-auto px-4 md:px-8 py-12">
                <Link to="/" className="text-xs font-semibold text-amber-400 hover:text-amber-300">
                  ← Back to {BRAND_NAME} Home
                </Link>
                <h1 className="mt-3 text-3xl md:text-4xl font-extrabold text-slate-50">
                  {section === "features" && "Platform Features & Supported Collectibles"}
                  {section === "pricing" && "SaaS Vault Tiers & Self-Hosted Deployment"}
                  {section === "security" && "Enterprise Vault Security & Architecture"}
                  {section === "privacy" && `${BRAND_NAME} Privacy Policy`}
                  {section === "terms" && `${BRAND_NAME} Terms of Service`}
                </h1>
              </div>
            </section>

            {section === "features" && (
              <>
                <AssetsAndFeaturesSection />
                <NativeAppsSection />
              </>
            )}
            {section === "pricing" && (
              <>
                <PricingAndFaqSection />
                <CommunityAndUpdatesSection />
              </>
            )}
            {section === "security" && <SecurityTrustSection />}
            {(section === "privacy" || section === "terms") && (
              <LegalDocumentSection kind={section} />
            )}
          </>
        )}
      </main>

      <SiteFooter />
    </div>
  );
}
