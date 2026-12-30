import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PublicHeader } from "../components/PublicHeader";
import { SeoHead } from "../components/SeoHead";
import { SiteFooter } from "../components/SiteFooter";
import {
  ASSET_CATEGORIES,
  BRAND_NAME,
  FAQ_ITEMS,
  FEATURE_PILLARS,
  GITHUB_REPO_URL,
  GRADING_SERVICES,
  GRADING_SERVICES_COUNT,
  LEGAL_EFFECTIVE_DATE,
  LEGAL_ENTITY_NAME,
  LEGAL_GOVERNING_LAW,
  PRIVACY_EMAIL,
  PRICING_TIERS,
  SECURITY_EMAIL,
  SELF_HOSTED_OPTION,
  SHOWCASE_TABS,
  SUBPROCESSORS,
} from "../data/marketingCatalog";
import { GradingRoiCard } from "../components/specifications/GradingRoiCard";
import { MeltCalculatorCard } from "../components/specifications/MeltCalculatorCard";
import {
  GOLDBACK_AURUM_DENOMINATIONS,
  GRADING_SERVICES_CATALOG,
  METALS_CATALOG,
  VISION_PIPELINE_SPECS,
} from "../data/specificationsCatalog";
import {
  applySeoToDocument,
  buildHeadTagsHtml,
  isPrivateRoute,
  normalizePathname,
  resolveSeoConfig,
  serializeJsonLd,
} from "../lib/seo";
import { NotFoundPage } from "../pages/NotFoundPage";
import { SpecificationsPage } from "../pages/SpecificationsPage";
import { MarketingPage } from "../pages/MarketingPage";
import { PRERENDER_ROUTES, renderRouteHtml } from "../prerender";

// Resolve from this file (not process.cwd()) so the suite is CWD-independent.
const FRONTEND_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const ROOT_DIR = path.resolve(FRONTEND_DIR, "..");

describe("SEO & Social Metadata Engine", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.head.innerHTML = "";
    document.title = "";
  });

  it("normalizes paths, detects private routes, and builds route metadata & JSON-LD", () => {
    expect(normalizePathname("")).toBe("/");
    expect(normalizePathname("/")).toBe("/");
    expect(normalizePathname("/pricing/")).toBe("/pricing");

    expect(isPrivateRoute("/login")).toBe(true);
    expect(isPrivateRoute("/invite/token-123")).toBe(true);
    expect(isPrivateRoute("/items/abc")).toBe(true);
    expect(isPrivateRoute("/pricing")).toBe(false);

    for (const route of ["/", "/marketing", "/features", "/pricing", "/security", "/privacy", "/terms", "/coming-soon", "/specifications", "/specs"]) {
      const cfg = resolveSeoConfig(route);
      expect(cfg.title).toContain(BRAND_NAME);
      expect(cfg.ogImage).toBe("https://stackerstash.com/og-image.png");
      expect(cfg.twitterCard).toBe("summary_large_image");
      expect(cfg.jsonLd.length).toBeGreaterThanOrEqual(1);
    }

    const priv = resolveSeoConfig("/register");
    expect(priv.robots).toBe("noindex, nofollow");
    expect(priv.jsonLd).toEqual([]);

    const html = buildHeadTagsHtml(resolveSeoConfig("/"));
    expect(html).toContain('<meta property="og:image:width" content="1200" />');
    expect(html).toContain('<meta name="twitter:card" content="summary_large_image" />');
    expect(html).toContain('"@type":"SoftwareApplication"');
  });

  it("updates document head tags on SeoHead mount and route transitions", () => {
    applySeoToDocument(resolveSeoConfig("/pricing"));
    expect(document.title).toContain("Pricing");
    expect(document.head.querySelector('link[rel="canonical"]')?.getAttribute("href")).toBe(
      "https://stackerstash.com/pricing",
    );
    expect(document.head.querySelectorAll('script[data-seo-ld="true"]').length).toBe(3);

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <SeoHead />
      </MemoryRouter>,
    );
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute("content")).toBe(
      "noindex, nofollow",
    );
  });
});

describe("Static Crawler Assets & Edge Config", () => {
  it("verifies 1200x630 PNG og-image, robots.txt, sitemap.xml, and index.html", () => {
    const ogBuf: Uint8Array = fs.readFileSync(path.join(FRONTEND_DIR, "public/og-image.png"));
    // PNG magic bytes: 89 50 4E 47 0D 0A 1A 0A
    expect(Array.from(ogBuf.subarray(0, 8))).toEqual([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    // PNG IHDR width/height at offsets 16..24 (big-endian uint32)
    const view = new DataView(ogBuf.buffer, ogBuf.byteOffset, ogBuf.byteLength);
    expect(view.getUint32(16, false)).toBe(1200);
    expect(view.getUint32(20, false)).toBe(630);

    const robots = fs.readFileSync(path.join(FRONTEND_DIR, "public/robots.txt"), "utf8");
    expect(robots).toContain("Sitemap: https://stackerstash.com/sitemap.xml");
    expect(robots).toContain("Disallow: /api/");
    expect(robots).toContain("Disallow: /super-admin/");
    expect(robots).toContain("Disallow: /settings");

    const sitemap = fs.readFileSync(path.join(FRONTEND_DIR, "public/sitemap.xml"), "utf8");
    for (const loc of ["/", "/features", "/pricing", "/security", "/privacy", "/terms", "/specifications"]) {
      expect(sitemap).toContain(`<loc>https://stackerstash.com${loc}</loc>`);
    }

    const indexHtml = fs.readFileSync(path.join(FRONTEND_DIR, "index.html"), "utf8");
    expect(indexHtml).toContain('property="og:image" content="https://stackerstash.com/og-image.png"');
    expect(indexHtml).toContain('name="twitter:card" content="summary_large_image"');
    expect(indexHtml).toContain('rel="canonical" href="https://stackerstash.com/"');
  });

  it("verifies hardened nginx.conf, security headers snippet, and Workbox denylist", () => {
    const nginxConf = fs.readFileSync(path.join(FRONTEND_DIR, "nginx.conf"), "utf8");
    expect(nginxConf).toContain("server_tokens off;");
    expect(nginxConf).toContain("gzip on;");
    expect(nginxConf).toContain("try_files $uri $uri/index.html /index.html;");
    expect(nginxConf).toContain('add_header Cache-Control "public, max-age=31536000, immutable";');
    expect(nginxConf).toContain('add_header Cache-Control "no-cache, must-revalidate";');
    expect(nginxConf).toContain("include /tmp/security-headers.conf;");
    expect(nginxConf).toContain("listen 8080;");
    expect(nginxConf).toContain("proxy_set_header X-Real-IP $remote_addr;");
    expect(nginxConf).toContain("proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;");
    expect(nginxConf).toContain("proxy_set_header X-Forwarded-Proto $scheme;");

    const headersConf = fs.readFileSync(
      path.join(FRONTEND_DIR, "nginx-security-headers.conf"),
      "utf8",
    );
    expect(headersConf).toContain("Strict-Transport-Security");
    expect(headersConf).toContain("Cross-Origin-Opener-Policy");
    expect(headersConf).toContain("Cross-Origin-Resource-Policy");
    expect(headersConf).toContain("X-Content-Type-Options");
    expect(headersConf).toContain("X-Frame-Options");
    expect(headersConf).toContain("Referrer-Policy");
    expect(headersConf).toContain("Permissions-Policy");
    expect(headersConf).toContain('microphone=(self)');
    expect(headersConf).toContain("Content-Security-Policy");
    expect(headersConf).toContain("img-src 'self' data: blob: ${MEDIA_IMG_ORIGINS}");
    expect(headersConf).not.toMatch(/Permissions-Policy[^"]*microphone=\(\)/);

    const apiPy = fs.readFileSync(path.join(ROOT_DIR, "backend/config/api.py"), "utf8");
    expect(apiPy).toContain('microphone=()');
    expect(apiPy).not.toContain("microphone=(self)");

    const cspScript = fs.readFileSync(
      path.join(FRONTEND_DIR, "docker-entrypoint.d/30-media-csp.sh"),
      "utf8",
    );
    expect(cspScript).toContain("MEDIA_IMG_ORIGINS");

    const viteConf = fs.readFileSync(path.join(FRONTEND_DIR, "vite.config.ts"), "utf8");
    expect(viteConf).toContain("navigateFallbackDenylist");
    expect(viteConf).toContain("robots\\.txt");
    expect(viteConf).toContain("sitemap\\.xml");
    expect(viteConf).toContain("well-known");

    expect(nginxConf).toContain("location ^~ /.well-known/");
    expect(nginxConf).toContain("default_type text/plain");
    expect(nginxConf).toContain("location /_internal_media/");
    expect(nginxConf).toMatch(/location \/_internal_media\/\s*\{[^}]*\binternal\b/s);
  });

  it("enforces HSTS and Nginx proxy forwarding headers on every proxied location", () => {
    const nginxConf = fs.readFileSync(path.join(FRONTEND_DIR, "nginx.conf"), "utf8");
    const headersConf = fs.readFileSync(path.join(FRONTEND_DIR, "nginx-security-headers.conf"), "utf8");

    const hsts = /add_header\s+Strict-Transport-Security\s+"max-age=(\d+);\s*includeSubDomains"\s+always;/.exec(
      headersConf,
    );
    expect(hsts).not.toBeNull();
    expect(Number(hsts?.[1])).toBeGreaterThanOrEqual(31536000);

    // Every `location` block that proxies upstream must forward Host + client-IP + proto headers.
    const proxyBlocks = nginxConf.split(/location\s/).filter((block) => block.includes("proxy_pass"));
    expect(proxyBlocks.length).toBeGreaterThanOrEqual(1);
    for (const block of proxyBlocks) {
      expect(block).toContain("proxy_set_header Host $host;");
      expect(block).toContain("proxy_set_header X-Real-IP $remote_addr;");
      expect(block).toContain("proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;");
      expect(block).toContain("proxy_set_header X-Forwarded-Proto $scheme;");
      // Never trust a client-supplied X-Forwarded-For verbatim.
      expect(block).not.toMatch(/proxy_set_header\s+X-Forwarded-For\s+\$http_x_forwarded_for/);
    }

    // The og-image location overrides inherited add_header directives, so it must re-emit HSTS.
    const ogBlock = nginxConf.slice(nginxConf.indexOf("location = /og-image.png"));
    expect(ogBlock.slice(0, ogBlock.indexOf("}"))).toContain("Strict-Transport-Security");
  });

  it("emits JSON-LD that parses as valid, escaped JSON", () => {
    const html = buildHeadTagsHtml(resolveSeoConfig("/pricing"));
    const matches = [...html.matchAll(/<script type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/g)];
    expect(matches.length).toBeGreaterThan(0);
    for (const match of matches) {
      const parsed = JSON.parse(match[1]) as Record<string, unknown>;
      expect(parsed["@context"]).toBe("https://schema.org");
    }
  });

  it("serves RFC 9116 /.well-known/security.txt with required fields", () => {
    const securityTxt = fs.readFileSync(
      path.join(FRONTEND_DIR, "public/.well-known/security.txt"),
      "utf8",
    );
    expect(securityTxt).toContain(`Contact: mailto:${SECURITY_EMAIL}`);
    expect(securityTxt).toMatch(/Expires:\s*\d{4}-\d{2}-\d{2}T/);
    expect(securityTxt).toContain("Preferred-Languages: en");
    expect(securityTxt).toContain("Canonical: https://stackerstash.com/.well-known/security.txt");
    expect(securityTxt).toContain("Policy: https://stackerstash.com/security");
  });

  it("synchronizes certPatterns with backend URL templates and preserves hyphens", async () => {
    const { buildCertVerificationUrl, parseSlabBarcode } = await import("../lib/certPatterns");
    expect(buildCertVerificationUrl("NGC", "6023912-001")).toBe(
      "https://www.ngccoin.com/certlookup/6023912-001/",
    );
    expect(buildCertVerificationUrl("PCGS_BANKNOTE", "44556677")).toBe(
      "https://www.pcgs.com/banknote/cert/44556677",
    );
    expect(parseSlabBarcode("https://my.taggrading.com/card/TAG12345")).toEqual({
      grading_service: "TAG",
      cert_number: "TAG12345",
      barcode_format: "URL",
      candidate_services: ["TAG"],
      verification_url: "https://my.taggrading.com/card/TAG12345",
    });
    expect(parseSlabBarcode("1234567")).toEqual({
      grading_service: null,
      cert_number: "1234567",
      barcode_format: "NUMERIC_AMBIGUOUS",
      candidate_services: ["PCGS", "PSA", "CACG", "ANACS", "ICG", "BGS", "CGC", "SGC"],
      verification_url: "",
    });
  });
});

describe("Public Header, Footer, Marketing Catalog & Prerender", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("validates catalog completeness across assets, grading services, tiers, and FAQs", () => {
    expect(ASSET_CATEGORIES.length).toBe(4);
    expect(FEATURE_PILLARS.length).toBe(6);
    expect(PRICING_TIERS.map((t) => t.name)).toEqual([
      "Collector Vault (Free)",
      "Plus",
      "Unlimited",
      "Dealer Pro",
    ]);
    expect(SELF_HOSTED_OPTION.name).toBe("Self-Hosted / Open Source");
    expect(GRADING_SERVICES.numismatic).toContain("PCGS Banknote");
    expect(GRADING_SERVICES.cards).toContain("TAG");
    expect(FAQ_ITEMS.length).toBeGreaterThanOrEqual(4);
  });

  it("keeps marketing copy current for platform scans, 2×2 flips, and graded-slab dual photos", () => {
    const catalogBlob = JSON.stringify({
      ASSET_CATEGORIES,
      FEATURE_PILLARS,
      SHOWCASE_TABS,
      FAQ_ITEMS,
      PRICING_TIERS,
    });
    expect(catalogBlob).toMatch(/2×2|2x2/i);
    expect(catalogBlob).toMatch(/graded.?slab|holder \+ coin|dual/i);
    expect(catalogBlob).toMatch(/platform scan/i);
    expect(FAQ_ITEMS.some((f) => /without.*vision key|platform scan/i.test(`${f.question} ${f.answer}`))).toBe(
      true,
    );
    expect(PRICING_TIERS.every((t) => t.features.some((f) => /platform scans/i.test(f)))).toBe(true);
    expect(FEATURE_PILLARS.find((p) => p.id === "local-first-ai")?.summary).toMatch(/platform/i);
    expect(SHOWCASE_TABS.find((t) => t.id === "scan")?.summary).not.toMatch(/BYOK Gemini or self-hosted Ollama\.?$/);
  });

  it("exercises PublicHeader mobile drawer, Escape key, Share API & clipboard fallback", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    const shareMock = vi
      .fn()
      .mockResolvedValueOnce(undefined)
      .mockRejectedValueOnce(new Error("cancelled"));
    vi.stubGlobal("navigator", { share: shareMock, clipboard: { writeText } });

    render(
      <MemoryRouter initialEntries={["/features"]}>
        <PublicHeader />
        <SiteFooter compact />
      </MemoryRouter>,
    );

    expect(screen.getByText("Skip to content")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "GitHub" })).toHaveAttribute("href", GITHUB_REPO_URL);

    // Web Share success
    fireEvent.click(screen.getByRole("button", { name: "Share Stacker Stash" }));
    expect(await screen.findByText("Shared")).toBeInTheDocument();

    // Web Share rejection -> clipboard fallback
    fireEvent.click(screen.getByRole("button", { name: "Share Stacker Stash" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("https://stackerstash.com/features"));
    expect(await screen.findByText("Link copied")).toBeInTheDocument();

    // Mobile drawer toggle + Escape close
    const menuBtn = screen.getByRole("button", { name: "Open navigation menu" });
    fireEvent.click(menuBtn);
    expect(screen.getByRole("navigation", { name: "Mobile navigation" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("navigation", { name: "Mobile navigation" })).not.toBeInTheDocument();
  });

  it("renders MarketingPage home tabs/FAQs and all dedicated sections + prerender output", () => {
    const { rerender } = render(
      <MemoryRouter initialEntries={["/"]}>
        <MarketingPage />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Track Every Coin, Note & Bar/i)).toBeInTheDocument();
    expect(screen.getByText("Collector Vault (Free)")).toBeInTheDocument();
    expect(screen.getByText("Dealer Pro")).toBeInTheDocument();
    expect(screen.getByText("Self-Hosted / Open Source")).toBeInTheDocument();

    // Switch showcase tab
    fireEvent.click(screen.getByRole("tab", { name: "Multi-Source Appraisal" }));
    expect(screen.getByText("Transparent melt floors, comps, and grading ROI")).toBeInTheDocument();

    // Toggle FAQ item open and closed
    const faqBtn = screen.getByRole("button", { name: FAQ_ITEMS[1].question });
    fireEvent.click(faqBtn);
    expect(faqBtn).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(faqBtn);
    expect(faqBtn).toHaveAttribute("aria-expanded", "false");

    // Dedicated sub-sections
    for (const section of ["features", "pricing", "security", "privacy", "terms"] as const) {
      rerender(
        <MemoryRouter initialEntries={[`/${section}`]}>
          <MarketingPage section={section} />
        </MemoryRouter>,
      );
      expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    }

    // SSR prerender helper
    expect(PRERENDER_ROUTES).toContain("/features");
    expect(PRERENDER_ROUTES).toContain("/specifications");
    const rendered = renderRouteHtml("/security");
    expect(rendered.appHtml).toContain("Enterprise Vault Security");
    expect(rendered.headHtml).toContain("https://stackerstash.com/security");

    const specRendered = renderRouteHtml("/specifications");
    expect(specRendered.appHtml).toContain("Technical Specifications");
    expect(specRendered.headHtml).toContain("https://stackerstash.com/specifications");
  });

  it("renders complete privacy, terms, and security legal disclosures", () => {
    expect(LEGAL_ENTITY_NAME.length).toBeGreaterThan(0);
    expect(PRIVACY_EMAIL).toBe("privacy@stackerstash.com");
    expect(SECURITY_EMAIL).toBe("security@stackerstash.com");
    expect(SUBPROCESSORS.length).toBeGreaterThanOrEqual(4);
    expect(SUBPROCESSORS.some((s) => /HomeLab/i.test(s.name))).toBe(false);
    expect(SUBPROCESSORS.some((s) => s.name === "Resend")).toBe(true);
    expect(SUBPROCESSORS.some((s) => /OpenAI/.test(s.name))).toBe(true);
    expect(SUBPROCESSORS.some((s) => /Anthropic/.test(s.name))).toBe(true);
    expect(SUBPROCESSORS.some((s) => /platform identification/i.test(s.name))).toBe(true);
    expect(SUBPROCESSORS.some((s) => /BYOK/.test(s.name) && /Gemini/.test(s.name))).toBe(true);
    expect(SUBPROCESSORS.some((s) => /Cloudflare Web Analytics/.test(s.name))).toBe(true);
    expect(SUBPROCESSORS.some((s) => /Sentry/.test(s.name))).toBe(true);
    expect(SUBPROCESSORS.some((s) => /S3-compatible object storage/.test(s.name))).toBe(true);
    expect(PRICING_TIERS.find((t) => t.id === "free")?.features.some((f) => /\b10\b/.test(f))).toBe(
      true,
    );

    const privacy = renderRouteHtml("/privacy");
    expect(privacy.appHtml).toContain(LEGAL_ENTITY_NAME);
    expect(privacy.appHtml).toContain(LEGAL_EFFECTIVE_DATE);
    expect(privacy.appHtml).toContain(PRIVACY_EMAIL);
    expect(privacy.appHtml).toContain("GDPR");
    expect(privacy.appHtml).toContain("CCPA");
    expect(privacy.appHtml).toContain("Sub-Processor");
    expect(privacy.appHtml).not.toContain("HomeLab");
    expect(privacy.appHtml).toContain("Resend");
    expect(privacy.appHtml).toContain("Gemini");
    expect(privacy.appHtml).toContain("OpenAI");
    expect(privacy.appHtml).toContain("Anthropic");
    expect(privacy.appHtml).toContain("Ollama");
    expect(privacy.appHtml).toContain("localStorage");
    expect(privacy.appHtml).toContain("IndexedDB");
    expect(privacy.appHtml).toContain("Workbox");

    const terms = renderRouteHtml("/terms");
    expect(terms.appHtml).toContain(LEGAL_ENTITY_NAME);
    expect(terms.appHtml).toContain(LEGAL_EFFECTIVE_DATE);
    expect(terms.appHtml).toContain("$9.99");
    expect(terms.appHtml).toContain("Acceptable Use");
    expect(terms.appHtml).toContain("AS IS");
    expect(terms.appHtml).toContain(LEGAL_GOVERNING_LAW);
    expect(terms.appHtml).toContain("indemnify");

    const security = renderRouteHtml("/security");
    expect(security.appHtml).toContain(SECURITY_EMAIL);
    expect(security.appHtml).toContain("Coordinated Vulnerability Disclosure");
    expect(security.appHtml).toContain("3 business days");
    expect(security.appHtml).toContain("/.well-known/security.txt");

    render(
      <MemoryRouter initialEntries={["/"]}>
        <SiteFooter />
      </MemoryRouter>,
    );
    expect(screen.getByText(new RegExp(`${LEGAL_ENTITY_NAME} d/b/a ${BRAND_NAME}`))).toBeInTheDocument();
  });
});


describe("Marketing & Specifications Uplift", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
    document.head.innerHTML = "";
  });

  it("states copper mass per avoirdupois pound and RapidOCR server-side OCR accurately", () => {
    const copper = METALS_CATALOG.find((m) => m.symbol === "COPPER");
    expect(copper?.conversionToGrams).toBe(453.59237);
    expect(copper?.unit).toMatch(/Pound/);
    expect(copper?.secondaryConversionToGrams).toBe(28.349523125);

    const ocr = VISION_PIPELINE_SPECS.find((p) => /OCR/.test(p.step));
    expect(ocr?.spec).toContain("RapidOCR (ONNX Runtime)");
    expect(JSON.stringify(VISION_PIPELINE_SPECS)).not.toContain("Tesseract");

    render(
      <MemoryRouter initialEntries={["/specifications"]}>
        <SpecificationsPage />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("tab", { name: /Bullion & Spot Math/i }));
    expect(screen.getByText(/1 Avoirdupois Pound \(lb\) = 453\.59237 g/)).toBeInTheDocument();
    expect(screen.getByText(/1 Avoirdupois Ounce \(oz avdp\) = 28\.349523125 g/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /Valuation & AI Pipeline/i }));
    expect(screen.getByText("RapidOCR (ONNX Runtime) + Deterministic Regex")).toBeInTheDocument();
    expect(screen.queryByText(/Tesseract/)).not.toBeInTheDocument();
  });

  it("keeps marketing and specifications catalogs in parity (14 services, 1/4-100 Goldbacks, native apps)", () => {
    expect(GRADING_SERVICES_CATALOG.length).toBe(14);
    expect(GRADING_SERVICES_COUNT).toBe(14);
    expect(GRADING_SERVICES.numismatic.length + GRADING_SERVICES.cards.length).toBe(14);
    const denoms = GOLDBACK_AURUM_DENOMINATIONS.map((d) => d.denomination);
    expect(denoms).toEqual(expect.arrayContaining(["1/4", "1/2", "2", "100"]));

    const home = renderRouteHtml("/").appHtml;
    expect(home).toContain("Native iOS &amp; Android Apps");
    expect(home).not.toContain("Launching Soon");
  });

  it("formats sub-dollar spot to 3 decimals, supports lb, and syncs initialMetal", () => {
    const { rerender } = render(<MeltCalculatorCard initialMetal="COPPER" />);
    expect(screen.getByText("$0.288/oz t")).toBeInTheDocument();
    expect(screen.getByText("Benchmark Reference Rate")).toBeInTheDocument();

    // 1 lb avdp of .999 copper = 453.59237 g -> 14.5833 oz t
    fireEvent.click(screen.getByRole("button", { name: /Pound \(lb avdp\)/i }));
    expect(screen.getByText(/14\.5688 oz t/)).toBeInTheDocument();

    rerender(<MeltCalculatorCard initialMetal="SILVER" spotPrices={{ SILVER: "40" }} />);
    expect(screen.getByLabelText("Metal")).toHaveValue("SILVER");
    expect(screen.getByText("Live Spot")).toBeInTheDocument();
  });

  it("exposes WCAG semantics: unit group + aria-pressed and category tablist/aria-selected/aria-controls", () => {
    render(<MeltCalculatorCard />);
    const group = screen.getByRole("group", { name: "Unit of Measure" });
    expect(group).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Troy Ounce/i })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /Grams/i })).toHaveAttribute("aria-pressed", "false");
    document.body.innerHTML = "";

    render(
      <MemoryRouter initialEntries={["/specifications"]}>
        <SpecificationsPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole("tablist", { name: "Specification categories" })).toBeInTheDocument();
    const servicesTab = screen.getByRole("tab", { name: /13 Grading Services/i });
    expect(servicesTab).toHaveAttribute("aria-selected", "true");
    expect(servicesTab).toHaveAttribute("aria-controls", "spec-tabpanel");
    expect(document.getElementById("spec-tabpanel")).toHaveAttribute("role", "tabpanel");

    fireEvent.click(screen.getByRole("tab", { name: /Bullion & Spot Math/i }));
    expect(screen.getByRole("tab", { name: /Bullion & Spot Math/i })).toHaveAttribute("aria-selected", "true");
    expect(servicesTab).toHaveAttribute("aria-selected", "false");
  });

  it("renders each calculator once on the All Specifications tab", () => {
    render(
      <MemoryRouter initialEntries={["/specifications"]}>
        <SpecificationsPage />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("tab", { name: /All Specifications/i }));
    expect(screen.getAllByText("Live Scrap Melt Floor Calculator")).toHaveLength(1);
    expect(screen.getAllByText("Grading ROI & Break-Even Simulator")).toHaveLength(1);
  });

  it("supports a custom grading fee in GradingRoiCard", () => {
    render(<GradingRoiCard />);
    fireEvent.change(screen.getByLabelText(/Service & Submission Tier/i), { target: { value: "custom" } });
    fireEvent.change(screen.getByLabelText(/Custom Total Grading Fee/i), { target: { value: "200" } });
    // raw 120 + custom 200 = 320 basis
    expect(screen.getAllByText("$320.00").length).toBeGreaterThanOrEqual(2);
  });

  it("passes plan context from pricing CTAs and routes Dedicated to an inquiry", () => {
    render(
      <MemoryRouter initialEntries={["/pricing"]}>
        <MarketingPage section="pricing" />
      </MemoryRouter>,
    );
    const freeCtas = screen.getAllByRole("link", { name: /Create Free Vault/ });
    expect(freeCtas.map((a) => a.getAttribute("href"))).toContain("/register?plan=free");
    expect(screen.getByRole("link", { name: "Start Plus" })).toHaveAttribute("href", "/register?plan=plus");
    expect(screen.getByRole("link", { name: "Choose Unlimited" })).toHaveAttribute(
      "href",
      "/register?plan=unlimited",
    );
    expect(screen.getByRole("link", { name: "Start Dealer Pro" })).toHaveAttribute(
      "href",
      "/register?plan=dealer_pro",
    );
    expect(screen.getByRole("link", { name: /GitHub releases/i })).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("replaces the stale coming-soon copy with a PublicHeader roadmap and footer link", () => {
    const html = renderRouteHtml("/coming-soon").appHtml;
    expect(html).not.toContain("Launching Soon");
    expect(html).not.toContain("Built in Dev");
    expect(html).not.toContain('href="/marketing"');
    expect(html).toContain("Skip to content");
    expect(html).toContain("Roadmap");

    render(
      <MemoryRouter>
        <SiteFooter />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Roadmap" })).toHaveAttribute("href", "/coming-soon");
    expect(screen.queryByRole("link", { name: "Coming Soon" })).not.toBeInTheDocument();
  });

  it("resets share feedback after 2500ms and survives clipboard failure", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("navigator", { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    render(
      <MemoryRouter initialEntries={["/pricing"]}>
        <PublicHeader />
      </MemoryRouter>,
    );
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Share Stacker Stash" }));
    });
    expect(screen.getByText("Copy failed")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(2500);
    });
    expect(screen.queryByText("Copy failed")).not.toBeInTheDocument();
  });

  it("escapes < in JSON-LD and keeps prerender.mjs replacers function-based", () => {
    const hostile = { "@type": "Thing", name: "</script><script>alert(1)</script>" };
    expect(serializeJsonLd(hostile)).not.toContain("<");
    expect(serializeJsonLd(hostile)).toContain("\\u003c/script>");
    expect(JSON.parse(serializeJsonLd(hostile)).name).toBe(hostile.name);

    const html = buildHeadTagsHtml({ ...resolveSeoConfig("/pricing"), jsonLd: [hostile] });
    expect(html).not.toContain("</script><script>");

    applySeoToDocument({ ...resolveSeoConfig("/pricing"), jsonLd: [hostile] });
    const ld = document.head.querySelector('script[data-seo-ld="true"]');
    expect(ld?.textContent).not.toContain("<");

    const prerender = fs.readFileSync(path.join(FRONTEND_DIR, "scripts/prerender.mjs"), "utf8");
    expect(prerender).toContain('replace("</head>", () =>');
    expect(prerender).toContain("x-prerender-route");
    expect(prerender).toContain("() => `<div id=\"root\">");
    const prerenderEntry = fs.readFileSync(path.join(FRONTEND_DIR, "src/prerender.tsx"), "utf8");
    expect(prerenderEntry).toContain("VITE_SITE_MODE");
    const mainTsx = fs.readFileSync(path.join(FRONTEND_DIR, "src/main.tsx"), "utf8");
    expect(mainTsx).toContain("hydrateRoot");
    expect(mainTsx).toContain("x-prerender-route");
  });

  it("serves a noindex NotFoundPage for unknown routes and drops /specs from prerender", () => {
    expect(resolveSeoConfig("/nonexistent-page").robots).toBe("noindex, nofollow");
    expect(resolveSeoConfig("/pricing").robots).toBe("index, follow");
    expect(PRERENDER_ROUTES).not.toContain("/specs" as never);

    render(
      <MemoryRouter initialEntries={["/nonexistent-page"]}>
        <SeoHead />
        <NotFoundPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute("content")).toBe(
      "noindex, nofollow",
    );

    const app = fs.readFileSync(path.join(FRONTEND_DIR, "src/App.tsx"), "utf8");
    expect(app).toContain('<Route path="*" element={<NotFoundPage />} />');
  });

  it("ships sitemap lastmod, robots disallows, pinch-zoom viewport, and hardened edge headers", () => {
    const sitemap = fs.readFileSync(path.join(FRONTEND_DIR, "public/sitemap.xml"), "utf8");
    const locCount = (sitemap.match(/<loc>/g) ?? []).length;
    const lastmods = sitemap.match(/<lastmod>\d{4}-\d{2}-\d{2}<\/lastmod>/g) ?? [];
    expect(lastmods.length).toBe(locCount);
    expect(sitemap).not.toContain("/specs<");
    expect(sitemap).toContain("<loc>https://stackerstash.com/docs</loc>");
    expect(sitemap).toContain("<loc>https://stackerstash.com/docs/import-csv</loc>");
    expect(renderRouteHtml("/docs/import-csv").appHtml).toContain("Import a CSV");

    const robots = fs.readFileSync(path.join(FRONTEND_DIR, "public/robots.txt"), "utf8");
    expect(robots).toContain("Disallow: /login");
    expect(robots).toContain("Disallow: /register");

    const indexHtml = fs.readFileSync(path.join(FRONTEND_DIR, "index.html"), "utf8");
    expect(indexHtml).not.toContain("user-scalable=no");
    expect(indexHtml).not.toContain("maximum-scale");

    const headersConf = fs.readFileSync(path.join(FRONTEND_DIR, "nginx-security-headers.conf"), "utf8");
    expect(headersConf).toContain('Strict-Transport-Security "max-age=31536000; includeSubDomains"');
    expect(headersConf).toContain('Cross-Origin-Opener-Policy "same-origin"');
    expect(headersConf).toContain('Cross-Origin-Resource-Policy "same-origin"');
    expect(headersConf).toContain('X-Permitted-Cross-Domain-Policies "none"');
    expect(headersConf).toContain("style-src 'self'; style-src-attr 'unsafe-inline';");
    expect(headersConf).not.toContain("style-src 'self' 'unsafe-inline'");

    const nginxConf = fs.readFileSync(path.join(FRONTEND_DIR, "nginx.conf"), "utf8");
    expect(nginxConf).toContain("gzip_proxied any;");
    const ogBlock = nginxConf.slice(nginxConf.indexOf("location = /og-image.png"));
    expect(ogBlock.slice(0, ogBlock.indexOf("}"))).toContain(
      'Cross-Origin-Resource-Policy "cross-origin"',
    );
    const iconBlock = nginxConf.slice(nginxConf.indexOf("location = /icon-192.png"));
    expect(iconBlock.slice(0, iconBlock.indexOf("}"))).toContain(
      'Cross-Origin-Resource-Policy "cross-origin"',
    );
  });
});
