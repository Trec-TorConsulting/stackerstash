import fs from "node:fs";
import path from "node:path";
import * as Sentry from "@sentry/react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "../components/ErrorBoundary";
import {
  captureWebException,
  initWebSentry,
  isWebSentryInitialized,
  resetWebSentryForTest,
  scrubSentryEvent,
} from "../lib/sentry";
import { StatusPage } from "../pages/StatusPage";
import { PRERENDER_ROUTES, renderRouteHtml } from "../prerender";

vi.mock("@sentry/react", () => ({
  init: vi.fn(),
  captureException: vi.fn(),
}));

function Boom(): never {
  throw new Error("boom secret message");
}

describe("expand-production-observability", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetWebSentryForTest();
  });

  it("does not initialize or capture Sentry when DSN is empty", () => {
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(initWebSentry("")).toBe(false);
    expect(isWebSentryInitialized()).toBe(false);

    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>
    );
    expect(screen.getByText(/Something went wrong/i)).toBeInTheDocument();
    expect(Sentry.init).not.toHaveBeenCalled();
    expect(Sentry.captureException).not.toHaveBeenCalled();
    errSpy.mockRestore();
  });

  it("initializes Sentry, scrubs sensitive headers/cookies/data, and reports ErrorBoundary exceptions", () => {
    const errSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(initWebSentry("https://public@sentry.example.com/1")).toBe(true);
    expect(isWebSentryInitialized()).toBe(true);
    expect(Sentry.init).toHaveBeenCalledTimes(1);

    const scrubbed = scrubSentryEvent({
      request: {
        headers: {
          Authorization: "Bearer super-secret",
          Cookie: "stackerstash_refresh=secret",
          "X-Request-ID": "req-1",
        },
        cookies: { stackerstash_refresh: "secret" },
        data: { password: "secret" },
      },
    });
    const req = scrubbed.request as Record<string, unknown>;
    expect(req.headers).toEqual({ "X-Request-ID": "req-1" });
    expect(req.cookies).toBeUndefined();
    expect(req.data).toBeUndefined();

    // Also invoke beforeSend callback registered with Sentry.init
    const initCall = (Sentry.init as ReturnType<typeof vi.fn>).mock.calls[0][0];
    const filtered = initCall.beforeSend({
      request: { headers: { authorization: "Bearer x", accept: "application/json" } },
    });
    expect(filtered.request.headers).toEqual({ accept: "application/json" });

    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>
    );
    expect(Sentry.captureException).toHaveBeenCalledTimes(1);
    captureWebException(new Error("direct"));
    expect(Sentry.captureException).toHaveBeenCalledTimes(2);
    errSpy.mockRestore();
  });

  it("renders StatusPage with operational, degraded, and outage states and prerenders /status", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            status: "degraded",
            checked_at: "2026-12-10T17:00:00Z",
            components: [
              { id: "api", name: "API", status: "operational", message: "API is reachable." },
              {
                id: "spot_prices",
                name: "Spot Prices",
                status: "degraded",
                message: "Spot price updates are slightly delayed.",
              },
              {
                id: "background_jobs",
                name: "Background Jobs",
                status: "outage",
                message: "Background jobs unavailable.",
              },
            ],
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(new Response("err", { status: 503 }));
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/status"]}>
        <StatusPage />
      </MemoryRouter>
    );

    expect(screen.getByRole("heading", { name: /System Status/i })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText(/Partial service degradation/i)).toBeInTheDocument()
    );
    expect(screen.getByText("Spot Prices")).toBeInTheDocument();
    expect(screen.getByText("Background Jobs")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Refresh/i }));
    await waitFor(() =>
      expect(screen.getByText(/Service disruption detected/i)).toBeInTheDocument()
    );

    // Prerender, sitemap, and robots include /status
    expect(PRERENDER_ROUTES).toContain("/status");
    const { appHtml } = renderRouteHtml("/status");
    expect(appHtml).toContain("System Status");
    const frontendDir = path.resolve(__dirname, "../..");
    const sitemap = fs.readFileSync(path.join(frontendDir, "public/sitemap.xml"), "utf8");
    const robots = fs.readFileSync(path.join(frontendDir, "public/robots.txt"), "utf8");
    expect(sitemap).toContain("<loc>https://stackerstash.com/status</loc>");
    expect(robots).toContain("Allow: /status");
  });
});
