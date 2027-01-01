import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Suspense, lazy, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Layout } from "./components/Layout";
import { PendingCheckoutBanner } from "./components/PendingCheckoutBanner";
import { SeoHead } from "./components/SeoHead";
import { ToastProvider } from "./components/ToastProvider";
import {
  api,
  authEvents,
  getActiveWorkspaceId,
  getAuthToken,
  setActiveWorkspaceId,
  setAuthToken,
  TOKEN_KEY,
  WORKSPACE_ID_KEY,
  type AuthUser,
} from "./lib/api";
import { clearOfflineCache, setActiveOfflineUserId } from "./lib/offlineCache";
import { syncOfflineReferenceBundle } from "./lib/offlineReferenceCascade";
import { normalizePathname } from "./lib/seo";
import { getSafeNextPath } from "./lib/urlSafety";
import { ComingSoonPage } from "./pages/ComingSoonPage";
import { HelpCenterPage } from "./pages/HelpCenterPage";
import { MarketingPage } from "./pages/MarketingPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { StatusPage } from "./pages/StatusPage";
import {
  GsrToolPage,
  JunkSilverToolPage,
  MeltToolPage,
  NewsletterActionPage,
} from "./pages/PublicToolsPages";

const AlbumsPage = lazy(() =>
  import("./pages/AlbumsPage").then((m) => ({ default: m.AlbumsPage }))
);
const WantListPage = lazy(() =>
  import("./pages/WantListPage").then((m) => ({ default: m.WantListPage }))
);
const DealerDeskPage = lazy(() =>
  import("./pages/DealerDeskPage").then((m) => ({ default: m.DealerDeskPage }))
);
const PosPage = lazy(() =>
  import("./pages/PosPage").then((m) => ({ default: m.PosPage }))
);
const TvBoardPage = lazy(() =>
  import("./pages/TvBoardPage").then((m) => ({ default: m.TvBoardPage }))
);
const AlertsPage = lazy(() =>
  import("./pages/AlertsPage").then((m) => ({ default: m.AlertsPage }))
);
const AdminPortalPage = lazy(() =>
  import("./pages/AdminPortalPage").then((m) => ({ default: m.AdminPortalPage }))
);
const AuthPage = lazy(() =>
  import("./pages/AuthPage").then((m) => ({ default: m.AuthPage }))
);
const CollectionPage = lazy(() =>
  import("./pages/CollectionPage").then((m) => ({ default: m.CollectionPage }))
);
const ContainersPage = lazy(() =>
  import("./pages/ContainersPage").then((m) => ({ default: m.ContainersPage }))
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const InviteAcceptPage = lazy(() =>
  import("./pages/InviteAcceptPage").then((m) => ({ default: m.InviteAcceptPage }))
);
const PublicShowcasePage = lazy(() =>
  import("./pages/PublicShowcasePage").then((m) => ({ default: m.PublicShowcasePage }))
);
const ResetPasswordPage = lazy(() =>
  import("./pages/ResetPasswordPage").then((m) => ({ default: m.ResetPasswordPage }))
);
const VerifyEmailPage = lazy(() =>
  import("./pages/VerifyEmailPage").then((m) => ({ default: m.VerifyEmailPage }))
);
const ItemDetailPage = lazy(() =>
  import("./pages/ItemDetailPage").then((m) => ({ default: m.ItemDetailPage }))
);
const ScanAddPage = lazy(() =>
  import("./pages/ScanAddPage").then((m) => ({ default: m.ScanAddPage }))
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);
const SpecificationsPage = lazy(() =>
  import("./pages/SpecificationsPage").then((m) => ({ default: m.SpecificationsPage }))
);
const ReportsPage = lazy(() =>
  import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage }))
);
const TaxCenterPage = lazy(() =>
  import("./pages/TaxCenterPage").then((m) => ({ default: m.TaxCenterPage }))
);
const DealFinderPage = lazy(() =>
  import("./pages/DealFinderPage").then((m) => ({ default: m.DealFinderPage }))
);
const ReleasesPage = lazy(() =>
  import("./pages/ReleasesPage").then((m) => ({ default: m.ReleasesPage }))
);
const SubmissionsPage = lazy(() =>
  import("./pages/SubmissionsPage").then((m) => ({ default: m.SubmissionsPage }))
);
const GroupGradingPage = lazy(() =>
  import("./pages/GroupGradingPage").then((m) => ({ default: m.GroupGradingPage }))
);
const InsuranceEstatePage = lazy(() =>
  import("./pages/InsuranceEstatePage").then((m) => ({ default: m.InsuranceEstatePage }))
);
const EmergencyAccessPage = lazy(() =>
  import("./pages/EmergencyAccessPage").then((m) => ({ default: m.EmergencyAccessPage }))
);
const VerificationLabPage = lazy(() =>
  import("./pages/VerificationLabPage").then((m) => ({ default: m.VerificationLabPage }))
);
const ContainerTagRedirectPage = lazy(() =>
  import("./pages/ContainerTagRedirectPage").then((m) => ({ default: m.ContainerTagRedirectPage }))
);

const SITE_MODE = import.meta.env.VITE_SITE_MODE || "marketing";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

export const PRIVATE_ROUTE_PATHS = [
  "/collection",
  "/scan",
  "/containers",
  "/albums",
  "/wantlist",
  "/alerts",
  "/deals",
  "/submissions",
  "/group-grading",
  "/insurance",
  "/emergency",
  "/verification",
  "/reports",
  "/tax",
  "/dealer",
  "/pos",
  "/items/*",
  "/settings",
  "/admin",
] as const;

function isPrivateAppPath(pathname: string): boolean {
  const normalized = normalizePathname(pathname);
  return PRIVATE_ROUTE_PATHS.some((pattern) => {
    if (pattern.endsWith("/*")) {
      const prefix = pattern.slice(0, -2);
      return normalized === prefix || normalized.startsWith(`${prefix}/`);
    }
    return normalized === pattern;
  });
}

export function AppRoutes() {
  const navigate = useNavigate();
  const location = useLocation();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checking, setChecking] = useState(
    () => Boolean(getAuthToken()) || isPrivateAppPath(location.pathname),
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void syncOfflineReferenceBundle().catch(() => {});
    }, 1500);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    let active = true;
    if (getAuthToken()) {
      api
        .me()
        .then((u) => {
          if (!active || !u?.id) return;
          setActiveOfflineUserId(u.id);
          setActiveWorkspaceId(u.workspace?.id ?? null);
          setUser(u);
        })
        .catch(async () => {
          setAuthToken(null);
          setActiveWorkspaceId(null);
          setActiveOfflineUserId(null);
          queryClient.clear();
          await purgeClientVaultCaches();
        })
        .finally(() => {
          if (active) setChecking(false);
        });
    } else {
      api
        .refresh()
        .then((res) => {
          if (!active || !res?.access_token || !res?.user) return;
          setAuthToken(res.access_token);
          setActiveOfflineUserId(res.user.id);
          setActiveWorkspaceId(res.user.workspace.id);
          setUser(res.user);
        })
        .catch(() => {
          // No valid refresh cookie; stay signed out.
        })
        .finally(() => {
          if (active) setChecking(false);
        });
    }
    return () => {
      active = false;
    };
  }, []);

  async function purgeClientVaultCaches() {
    await clearOfflineCache();
    if (typeof caches !== "undefined") {
      try {
        await caches.delete("api-items-valuation-cache");
        await caches.delete("item-media-cache");
      } catch {
        // ignore cache API restrictions
      }
    }
  }

  async function refreshUserSession(nextWorkspaceId?: string) {
    if (nextWorkspaceId) {
      setActiveWorkspaceId(nextWorkspaceId);
    }
    await queryClient.cancelQueries();
    queryClient.clear();
    await purgeClientVaultCaches();
    const updatedUser = await api.me();
    if (!updatedUser?.id) {
      throw new Error("Unable to load user profile.");
    }
    setActiveOfflineUserId(updatedUser.id);
    setActiveWorkspaceId(updatedUser.workspace?.id ?? null);
    setUser(updatedUser);
    if (nextWorkspaceId && location.pathname.startsWith("/items/")) {
      navigate("/", { replace: true });
    }
  }

  async function handleAuthenticated(u?: AuthUser | null) {
    let resolvedUser = u;
    if (!resolvedUser?.id && getAuthToken()) {
      try {
        resolvedUser = await api.me();
      } catch {
        return;
      }
    }
    if (!resolvedUser?.id) return;
    setActiveOfflineUserId(resolvedUser.id);
    setActiveWorkspaceId(resolvedUser.workspace?.id ?? null);
    setUser(resolvedUser);
  }

  async function handleLogout() {
    if (getAuthToken()) {
      void api.logout().catch(() => {});
    }
    setAuthToken(null);
    setActiveWorkspaceId(null);
    setActiveOfflineUserId(null);
    queryClient.clear();
    await purgeClientVaultCaches();
    setUser(null);
  }

  useEffect(() => {
    const unsubscribe = authEvents.subscribe((event) => {
      if (event === "unauthorized") {
        handleLogout();
      } else if (event === "workspace_revoked") {
        void refreshUserSession().catch(() => handleLogout());
      }
    });

    function handleStorageSync(e: StorageEvent) {
      if (e.key === TOKEN_KEY && !e.newValue) {
        handleLogout();
      } else if (e.key === TOKEN_KEY && e.newValue && e.newValue !== e.oldValue) {
        void refreshUserSession().catch(() => handleLogout());
      } else if (e.key === WORKSPACE_ID_KEY && e.newValue !== e.oldValue) {
        void refreshUserSession(e.newValue || undefined).catch(() => {});
      }
    }

    window.addEventListener("storage", handleStorageSync);
    return () => {
      unsubscribe();
      window.removeEventListener("storage", handleStorageSync);
    };
  }, []);

  if (checking) {
    return (
      <div className="min-h-screen min-h-dvh bg-slate-950 flex items-center justify-center text-slate-400 text-sm">
        Unlocking vault...
      </div>
    );
  }

  if (!user) {
    const publicHome = SITE_MODE === "marketing" ? <MarketingPage /> : <ComingSoonPage />;
    return (
      <>
        <SeoHead />
        <Suspense
          fallback={
            <div className="min-h-screen min-h-dvh bg-slate-950 flex items-center justify-center text-slate-400 text-sm">
              Loading...
            </div>
          }
        >
          <Routes>
            <Route path="/" element={publicHome} />
            <Route path="/coming-soon" element={<ComingSoonPage />} />
            <Route path="/marketing" element={<MarketingPage />} />
            <Route path="/features" element={<MarketingPage section="features" />} />
            <Route path="/pricing" element={<MarketingPage section="pricing" />} />
            <Route path="/security" element={<MarketingPage section="security" />} />
            <Route path="/privacy" element={<MarketingPage section="privacy" />} />
            <Route path="/terms" element={<MarketingPage section="terms" />} />
            <Route path="/specifications" element={<SpecificationsPage />} />
            <Route path="/specs" element={<SpecificationsPage />} />
            <Route path="/status" element={<StatusPage />} />
            <Route path="/tools/melt" element={<MeltToolPage />} />
            <Route path="/tools/junk-silver" element={<JunkSilverToolPage />} />
            <Route path="/tools/gsr" element={<GsrToolPage />} />
            <Route path="/newsletter/confirm" element={<NewsletterActionPage mode="confirm" />} />
            <Route
              path="/newsletter/unsubscribe"
              element={<NewsletterActionPage mode="unsubscribe" />}
            />
            <Route path="/docs" element={<HelpCenterPage />} />
            <Route path="/docs/:slug" element={<HelpCenterPage />} />
            <Route
              path="/login"
              element={<AuthPage onAuth={handleAuthenticated} initialMode="login" />}
            />
            <Route
              path="/register"
              element={<AuthPage onAuth={handleAuthenticated} initialMode="register" />}
            />
            <Route
              path="/invite/:token"
              element={<InviteAcceptPage currentUser={null} />}
            />
            <Route path="/tv-board" element={<TvBoardPage />} />
            <Route path="/tv-board/:token" element={<TvBoardPage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/s/:slug" element={<PublicShowcasePage />} />
            {(() => {
              const loginRedirectTo = `/login?next=${encodeURIComponent(`${location.pathname}${location.search}`)}`;
              return PRIVATE_ROUTE_PATHS.map((privatePath) => (
                <Route
                  key={privatePath}
                  path={privatePath}
                  element={<Navigate to={loginRedirectTo} replace />}
                />
              ));
            })()}
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </Suspense>
      </>
    );
  }

  return (
    <>
      <SeoHead />
      <PendingCheckoutBanner user={user} />
      <Suspense
        fallback={
          <div className="min-h-screen min-h-dvh bg-slate-950 flex items-center justify-center text-slate-400 text-sm">
            Loading...
          </div>
        }
      >
        <Routes>
        <Route path="/coming-soon" element={<ComingSoonPage />} />
        <Route path="/marketing" element={<MarketingPage />} />
        <Route path="/features" element={<MarketingPage section="features" />} />
        <Route path="/pricing" element={<MarketingPage section="pricing" />} />
        <Route path="/security" element={<MarketingPage section="security" />} />
        <Route path="/privacy" element={<MarketingPage section="privacy" />} />
        <Route path="/terms" element={<MarketingPage section="terms" />} />
        <Route path="/specifications" element={<SpecificationsPage />} />
        <Route path="/specs" element={<SpecificationsPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/s/:slug" element={<PublicShowcasePage />} />
        <Route
          path="/login"
          element={
            <Navigate
              to={getSafeNextPath(new URLSearchParams(location.search).get("next")) || "/"}
              replace
            />
          }
        />
        <Route path="/tv-board" element={<TvBoardPage />} />
        <Route path="/tv-board/:token" element={<TvBoardPage />} />
      <Route
        element={
          <Layout
            user={user}
            onLogout={handleLogout}
            onSwitchWorkspace={(wsId) => refreshUserSession(wsId)}
          />
        }
      >
        <Route path="/" element={<DashboardPage currentUser={user} onUserUpdated={setUser} />} />
        <Route path="/collection" element={<CollectionPage />} />
        <Route path="/scan" element={<ScanAddPage />} />
        <Route path="/items/:id" element={<ItemDetailPage />} />
        <Route path="/containers" element={<ContainersPage />} />
        <Route path="/container/:tagId" element={<ContainerTagRedirectPage />} />
        <Route path="/albums" element={<AlbumsPage />} />
        <Route path="/wantlist" element={<WantListPage />} />
        <Route path="/releases" element={<ReleasesPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/deals" element={<DealFinderPage />} />
        <Route path="/submissions" element={<SubmissionsPage />} />
        <Route path="/group-grading" element={<GroupGradingPage />} />
        <Route path="/insurance" element={<InsuranceEstatePage />} />
        <Route path="/emergency" element={<EmergencyAccessPage />} />
        <Route path="/verification" element={<VerificationLabPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/tax" element={<TaxCenterPage />} />
        <Route path="/dealer" element={<DealerDeskPage plan={user.plan} />} />
        <Route path="/pos" element={<PosPage plan={user.plan} />} />
        <Route
          path="/settings"
          element={
            <SettingsPage
              currentUser={user}
              onUserUpdated={setUser}
              onAccountDeleted={handleLogout}
              onSwitchWorkspace={(wsId) => refreshUserSession(wsId)}
              onWorkspacesChanged={() => refreshUserSession(getActiveWorkspaceId() || undefined)}
            />
          }
        />
        <Route path="/admin" element={<AdminPortalPage currentUser={user} />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="/tools/melt" element={<MeltToolPage />} />
        <Route path="/tools/junk-silver" element={<JunkSilverToolPage />} />
        <Route path="/tools/gsr" element={<GsrToolPage />} />
        <Route path="/newsletter/confirm" element={<NewsletterActionPage mode="confirm" />} />
        <Route
          path="/newsletter/unsubscribe"
          element={<NewsletterActionPage mode="unsubscribe" />}
        />
        <Route path="/docs" element={<HelpCenterPage shell="app" />} />
        <Route path="/docs/:slug" element={<HelpCenterPage shell="app" />} />
        <Route
          path="/invite/:token"
          element={
            <InviteAcceptPage
              currentUser={user}
              onAccepted={(wsId) => refreshUserSession(wsId)}
              onSwitchAccount={handleLogout}
            />
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
      </Suspense>
    </>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </QueryClientProvider>
      </ToastProvider>
    </ErrorBoundary>
  );
}

