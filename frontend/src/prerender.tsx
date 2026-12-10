import { renderToString } from "react-dom/server";
import { Route, Routes, StaticRouter } from "react-router-dom";
import { HELP_ARTICLES } from "./content/helpCatalog";
import { buildHeadTagsHtml, resolveSeoConfig } from "./lib/seo";
import { ComingSoonPage } from "./pages/ComingSoonPage";
import { HelpCenterPage } from "./pages/HelpCenterPage";
import { MarketingPage } from "./pages/MarketingPage";
import { SpecificationsPage } from "./pages/SpecificationsPage";
import { StatusPage } from "./pages/StatusPage";
import { GsrToolPage, JunkSilverToolPage, MeltToolPage } from "./pages/PublicToolsPages";

const MARKETING_ROUTES = [
  "/",
  "/marketing",
  "/features",
  "/pricing",
  "/security",
  "/privacy",
  "/terms",
  "/coming-soon",
  "/specifications",
  "/status",
  "/tools/melt",
  "/tools/junk-silver",
  "/tools/gsr",
];

export const PRERENDER_ROUTES = [
  ...MARKETING_ROUTES,
  "/docs",
  ...HELP_ARTICLES.map((article) => `/docs/${article.slug}`),
];

const SITE_MODE = import.meta.env.VITE_SITE_MODE || "marketing";

export function renderRouteHtml(url: string): { appHtml: string; headHtml: string } {
  const appHtml = renderToString(
    <StaticRouter location={url}>
      <Routes>
        <Route path="/" element={SITE_MODE === "marketing" ? <MarketingPage /> : <ComingSoonPage />} />
        <Route path="/marketing" element={<MarketingPage />} />
        <Route path="/features" element={<MarketingPage section="features" />} />
        <Route path="/pricing" element={<MarketingPage section="pricing" />} />
        <Route path="/security" element={<MarketingPage section="security" />} />
        <Route path="/privacy" element={<MarketingPage section="privacy" />} />
        <Route path="/terms" element={<MarketingPage section="terms" />} />
        <Route path="/coming-soon" element={<ComingSoonPage />} />
        <Route path="/specifications" element={<SpecificationsPage />} />
        <Route path="/specs" element={<SpecificationsPage />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="/tools/melt" element={<MeltToolPage />} />
        <Route path="/tools/junk-silver" element={<JunkSilverToolPage />} />
        <Route path="/tools/gsr" element={<GsrToolPage />} />
        <Route path="/docs" element={<HelpCenterPage />} />
        <Route path="/docs/:slug" element={<HelpCenterPage />} />
      </Routes>
    </StaticRouter>,
  );

  const headHtml = buildHeadTagsHtml(resolveSeoConfig(url));
  return { appHtml, headHtml };
}
