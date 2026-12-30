import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import App from "./App";
import "./index.css";
import { normalizePathname } from "./lib/seo";
import { initWebSentry } from "./lib/sentry";
import { initTheme } from "./lib/theme";

initTheme();
initWebSentry();

const rootElement = document.getElementById("root")!;
const app = (
  <StrictMode>
    <App />
  </StrictMode>
);

const prerenderRoute = document
  .querySelector('meta[name="x-prerender-route"]')
  ?.getAttribute("content");
const canHydrate =
  rootElement.hasChildNodes() &&
  prerenderRoute !== null &&
  prerenderRoute !== undefined &&
  normalizePathname(prerenderRoute) === normalizePathname(window.location.pathname);

if (canHydrate) {
  hydrateRoot(rootElement, app);
} else {
  if (rootElement.hasChildNodes()) {
    rootElement.replaceChildren();
  }
  createRoot(rootElement).render(app);
}
