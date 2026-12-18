import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bell,
  BookOpen,
  Briefcase,
  Camera,
  Check,
  CircleHelp,
  ChevronDown,
  ClipboardList,
  Coins,
  Download,
  Eye,
  EyeOff,
  FolderTree,
  Heart,
  KeyRound,
  LayoutDashboard,
  LayoutGrid,
  LogOut,
  MessageSquarePlus,
  Mic,
  PieChart,
  Receipt,
  Search,
  Settings,
  Shield,
  ShieldCheck,
  ShoppingCart,
  TrendingDown,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  api,
  canEditWorkspace,
  getWorkspaceRole,
  type AuthUser,
} from "../lib/api";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { PrivacyBlurProvider, usePrivacyBlur } from "../lib/privacyBlur";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { BrandLogo } from "./BrandLogo";
import { CommandPalette } from "./CommandPalette";
import { FeedbackDialog } from "./FeedbackDialog";
import { OfflineBanner } from "./OfflineBanner";
import { PwaInstallModal } from "./PwaInstallModal";
import { SiteFooter } from "./SiteFooter";
import { useToast } from "./ToastProvider";
import { VaultSwitcher } from "./VaultSwitcher";
import { WhatsNewDialog } from "./WhatsNewDialog";

interface LayoutProps {
  user: AuthUser;
  onLogout: () => void;
  onSwitchWorkspace?: (workspaceId: string) => Promise<void> | void;
}

const SIDEBAR_COLLAPSED_KEY = "stackers.sidebar.collapsed";

/** Secondary groups start closed so the sidebar opens on daily work, not every tool. */
const DEFAULT_COLLAPSED_SECTIONS = ["sets", "market", "grading", "estate"];

/** Primary 4 mobile route tabs matching the iOS app (plus the More sheet button as the 5th slot). */
const MOBILE_PRIMARY_PATHS = ["/collection", "/scan", "/alerts", "/", "/settings"] as const;

const ROUTE_TITLES: Array<{ match: (path: string) => boolean; title: string }> = [
  { match: (p) => p === "/", title: "Portfolio" },
  { match: (p) => p === "/collection", title: "My Vault" },
  { match: (p) => p.startsWith("/items/"), title: "Collectible" },
  { match: (p) => p === "/scan", title: "Scan & Add" },
  { match: (p) => p === "/containers" || p.startsWith("/container/"), title: "Containers" },
  { match: (p) => p === "/albums", title: "Albums" },
  { match: (p) => p === "/wantlist", title: "Want-List" },
  { match: (p) => p === "/alerts", title: "Alerts" },
  { match: (p) => p === "/deals", title: "Deal Finder" },
  { match: (p) => p === "/submissions", title: "Submissions" },
  { match: (p) => p === "/group-grading", title: "Group Grading" },
  { match: (p) => p === "/verification", title: "Verify Lab" },
  { match: (p) => p === "/reports", title: "Reports" },
  { match: (p) => p === "/tax", title: "Tax Center" },
  { match: (p) => p === "/insurance", title: "Insurance" },
  { match: (p) => p === "/emergency", title: "Emergency" },
  { match: (p) => p === "/dealer", title: "Dealer Desk" },
  { match: (p) => p === "/pos", title: "POS" },
  { match: (p) => p === "/settings", title: "Settings" },
  { match: (p) => p === "/docs", title: "Help" },
  { match: (p) => p === "/admin", title: "Admin" },
];

function getMobilePageTitle(pathname: string): string {
  const hit = ROUTE_TITLES.find((r) => r.match(pathname));
  return hit ? hit.title : "Stacker Stash";
}

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  requiresEdit?: boolean;
  requiresDealer?: boolean;
  requiresAdmin?: boolean;
}

interface NavSection {
  id: string;
  label: string;
  items: NavItem[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    id: "collection",
    label: "Collection",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/collection", label: "Vault", icon: Coins },
      { to: "/scan", label: "Scan / Add", icon: Camera, requiresEdit: true },
      { to: "/containers", label: "Containers", icon: FolderTree },
    ],
  },
  {
    id: "sets",
    label: "Sets",
    items: [
      { to: "/albums", label: "Albums", icon: BookOpen },
      { to: "/wantlist", label: "Want-List", icon: Heart },
    ],
  },
  {
    id: "market",
    label: "Market",
    items: [
      { to: "/alerts", label: "Alerts", icon: Bell },
      { to: "/deals", label: "Deal Finder", icon: TrendingDown },
    ],
  },
  {
    id: "grading",
    label: "Grading",
    items: [
      { to: "/submissions", label: "Submissions", icon: ClipboardList },
      { to: "/group-grading", label: "Group Grading", icon: Users },
      { to: "/verification", label: "Verify Lab", icon: Mic },
    ],
  },
  {
    id: "estate",
    label: "Tax & Estate",
    items: [
      { to: "/reports", label: "Reports", icon: PieChart },
      { to: "/tax", label: "Tax Center", icon: Receipt },
      { to: "/insurance", label: "Insurance", icon: Shield },
      { to: "/emergency", label: "Emergency", icon: KeyRound },
    ],
  },
  {
    id: "dealer",
    label: "Dealer",
    items: [
      { to: "/dealer", label: "Dealer Desk", icon: Briefcase, requiresDealer: true },
      { to: "/pos", label: "POS", icon: ShoppingCart, requiresDealer: true },
    ],
  },
  {
    id: "account",
    label: "Account",
    items: [
      { to: "/settings", label: "Settings", icon: Settings },
      { to: "/docs", label: "Help", icon: CircleHelp },
      { to: "/admin", label: "Admin", icon: ShieldCheck, requiresAdmin: true },
    ],
  },
];

function readCollapsedSections(): Set<string> {
  try {
    const raw = localStorage.getItem(SIDEBAR_COLLAPSED_KEY);
    if (raw == null) return new Set(DEFAULT_COLLAPSED_SECTIONS);
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return new Set(DEFAULT_COLLAPSED_SECTIONS);
    return new Set(parsed.filter((id): id is string => typeof id === "string"));
  } catch {
    return new Set(DEFAULT_COLLAPSED_SECTIONS);
  }
}

function isNavItemActive(pathname: string, to: string): boolean {
  if (to === "/") return pathname === "/";
  if (to === "/containers") {
    return pathname === "/containers" || pathname.startsWith("/container/");
  }
  return pathname === to || pathname.startsWith(`${to}/`);
}

function useCollapsedSections(activeSectionId: string | null) {
  const [collapsed, setCollapsed] = useState<Set<string>>(() => {
    const initial = readCollapsedSections();
    if (activeSectionId) initial.delete(activeSectionId);
    return initial;
  });

  useEffect(() => {
    if (!activeSectionId) return;
    setCollapsed((prev) => {
      if (!prev.has(activeSectionId)) return prev;
      const next = new Set(prev);
      next.delete(activeSectionId);
      return next;
    });
  }, [activeSectionId]);

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_COLLAPSED_KEY, JSON.stringify([...collapsed]));
    } catch {
      /* Private browsing can reject storage writes. The menu still works for this visit. */
    }
  }, [collapsed]);

  function toggle(id: string) {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return { isOpen: (id: string) => !collapsed.has(id), toggle };
}

function useVisibleSections(user: AuthUser) {
  const canEdit = canEditWorkspace(user.workspace);
  const dealer = Boolean(user.plan?.dealer_suite);
  const admin = Boolean(user.is_staff || user.is_superuser);

  return useMemo(
    () =>
      NAV_SECTIONS.map((section) => ({
        ...section,
        items: section.items.filter((item) => {
          if (item.requiresEdit && !canEdit) return false;
          if (item.requiresDealer && !dealer) return false;
          if (item.requiresAdmin && !admin) return false;
          return true;
        }),
      })).filter((section) => section.items.length > 0),
    [canEdit, dealer, admin],
  );
}

function navLinkClass(isActive: boolean) {
  return [
    "group flex items-center gap-2.5 rounded-lg py-[7px] pl-7 pr-2.5 text-[13px] font-medium transition-colors",
    isActive
      ? "bg-amber-500/15 text-amber-100 ring-1 ring-inset ring-amber-500/30"
      : "text-slate-400 hover:bg-slate-800/80 hover:text-slate-100",
  ].join(" ");
}

function SidebarNav({ sections }: { sections: NavSection[] }) {
  const location = useLocation();
  const activeSectionId =
    sections.find((section) =>
      section.items.some((item) => isNavItemActive(location.pathname, item.to)),
    )?.id ?? null;
  const { isOpen, toggle } = useCollapsedSections(activeSectionId);

  return (
    <nav aria-label="Primary navigation" className="min-h-0 flex-1 overflow-y-auto px-3 pb-4">
      <div className="space-y-3">
        {sections.map((section) => {
          const open = isOpen(section.id);
          const buttonId = `nav-section-${section.id}-label`;
          const panelId = `nav-section-${section.id}`;
          const containsActive = section.id === activeSectionId;
          return (
            <div key={section.id}>
              <button
                id={buttonId}
                type="button"
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => toggle(section.id)}
                className={`flex w-full cursor-pointer items-center gap-1.5 rounded-md px-1.5 py-1.5 text-left text-xs font-semibold transition-colors ${
                  containsActive
                    ? "text-amber-200/90 hover:bg-slate-800/60"
                    : "text-slate-500 hover:bg-slate-800/50 hover:text-slate-300"
                }`}
              >
                <ChevronDown
                  className={`h-3.5 w-3.5 shrink-0 transition-transform ${open ? "" : "-rotate-90"}`}
                  aria-hidden="true"
                />
                <span className="min-w-0 flex-1 truncate">{section.label}</span>
                {containsActive && !open && (
                  <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
                )}
                {containsActive && !open && <span className="sr-only">, current page</span>}
              </button>
              <div id={panelId} role="group" aria-labelledby={buttonId} hidden={!open} className="mt-0.5 space-y-0.5">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  const aliasActive =
                    item.to === "/containers" && location.pathname.startsWith("/container/");
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === "/"}
                      className={({ isActive }) => navLinkClass(isActive || aliasActive)}
                    >
                      {({ isActive }) => (
                        <>
                          <Icon
                            className={`h-4 w-4 shrink-0 ${
                              isActive || aliasActive
                                ? "text-amber-300"
                                : "text-slate-500 group-hover:text-slate-300"
                            }`}
                            aria-hidden="true"
                          />
                          <span className="truncate">{item.label}</span>
                        </>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </nav>
  );
}

function userInitials(user: AuthUser) {
  const source = user.display_name?.trim() || user.email;
  const parts = source.split(/[\s@._-]+/).filter(Boolean);
  const letters = `${parts[0]?.[0] ?? ""}${parts[1]?.[0] ?? ""}`;
  return (letters || "?").toUpperCase();
}

function AccountFooter({ user, onLogout }: { user: AuthUser; onLogout: () => void }) {
  const name = user.display_name?.trim() || user.email;
  const showEmail = Boolean(user.display_name?.trim());
  return (
    <div className="shrink-0 border-t border-slate-800/80 p-3">
      <div className="mb-1 flex items-center gap-2.5 px-1.5 py-1.5">
        <div
          aria-hidden="true"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-800 text-[11px] font-semibold tracking-wide text-slate-200"
        >
          {userInitials(user)}
        </div>
        <div className="min-w-0">
          <div className="truncate text-sm font-medium text-slate-100">{name}</div>
          {showEmail && (
            <div className="truncate text-[11px] text-slate-500" title={user.email}>
              {user.email}
            </div>
          )}
        </div>
      </div>
      <button
        type="button"
        onClick={onLogout}
        className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-sm font-medium text-slate-400 transition-colors hover:bg-rose-500/10 hover:text-rose-300"
      >
        <LogOut className="h-4 w-4" aria-hidden="true" />
        Sign out
      </button>
    </div>
  );
}

function PrivacyBlurToggle({
  className = "",
  compact = false,
}: {
  className?: string;
  compact?: boolean;
}) {
  const { enabled, toggle } = usePrivacyBlur();
  const Icon = enabled ? EyeOff : Eye;
  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={enabled}
      aria-label={enabled ? "Privacy Blur on — show values" : "Privacy Blur off — hide values"}
      title={`Privacy Blur (Alt+Shift+P): ${enabled ? "values hidden" : "tap to hide totals & locations"}`}
      className={`inline-flex items-center justify-center gap-1.5 rounded-xl border text-xs font-semibold transition cursor-pointer ${
        compact ? "h-10 w-10 p-0" : "px-2.5 py-1.5"
      } ${
        enabled
          ? "border-amber-500/50 bg-amber-500/15 text-amber-300"
          : "border-slate-700 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
      } ${className}`}
    >
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
      {!compact && <span>{enabled ? "Privacy on" : "Privacy"}</span>}
    </button>
  );
}

interface MobileMoreSheetProps {
  open: boolean;
  onClose: () => void;
  sections: NavSection[];
  pathname: string;
  user: AuthUser;
  onLogout: () => void;
  onOpenFeedback: () => void;
  onOpenSearch: () => void;
  showInstallApp: boolean;
  onInstallApp: () => void;
}

function MobileMoreSheet({
  open,
  onClose,
  sections,
  pathname,
  user,
  onLogout,
  onOpenFeedback,
  onOpenSearch,
  showInstallApp,
  onInstallApp,
}: MobileMoreSheetProps) {
  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const secondarySections = sections
    .map((section) => ({
      ...section,
      items: section.items.filter(
        (item) =>
          item.to !== "/" &&
          item.to !== "/collection" &&
          item.to !== "/scan" &&
          item.to !== "/settings"
      ),
    }))
    .filter((section) => section.items.length > 0);

  const name = user.display_name?.trim() || user.email;

  return (
    <div
      id="mobile-more-sheet"
      role="dialog"
      aria-modal="true"
      aria-label="More tools and account"
      className="no-print md:hidden fixed inset-0 z-50 flex flex-col justify-end bg-slate-950/75 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-h-[85dvh] rounded-t-3xl border-t border-slate-800 bg-slate-900 shadow-2xl flex flex-col overflow-hidden pb-[calc(0.75rem+env(safe-area-inset-bottom,0px))] pl-[env(safe-area-inset-left,0px)] pr-[env(safe-area-inset-right,0px)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mx-auto mt-2.5 h-1 w-10 rounded-full bg-slate-700" aria-hidden="true" />
        <div className="flex items-center justify-between px-5 py-3 border-b border-slate-800/80">
          <div>
            <h2 className="text-base font-bold text-slate-100">More</h2>
            <p className="text-xs text-slate-400 truncate max-w-[240px]">{user.workspace.name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close More menu"
            className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-800/80 text-slate-300 hover:text-slate-100 transition"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-5">
          {secondarySections.map((section) => (
            <div key={section.id} className="space-y-2">
              <div className="px-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {section.label}
              </div>
              <div className="grid grid-cols-2 gap-2">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  const active = isNavItemActive(pathname, item.to);
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      onClick={onClose}
                      className={`flex items-center gap-2.5 rounded-2xl border px-3 py-3 text-sm font-medium transition active:scale-[0.98] ${
                        active
                          ? "border-amber-500/40 bg-amber-500/15 text-amber-200"
                          : "border-slate-800 bg-slate-950/60 text-slate-200 hover:border-slate-700"
                      }`}
                    >
                      <Icon
                        className={`h-4 w-4 shrink-0 ${active ? "text-amber-300" : "text-slate-400"}`}
                        aria-hidden="true"
                      />
                      <span className="truncate">{item.label}</span>
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}

          <div className="grid grid-cols-2 gap-2 pt-1">
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenSearch();
              }}
              className="flex items-center justify-center gap-2 rounded-2xl border border-slate-800 bg-slate-950/60 px-3 py-3 text-xs font-semibold text-slate-200 hover:border-slate-700 transition"
            >
              <Search className="h-4 w-4 text-slate-400" aria-hidden="true" />
              Quick Search
            </button>
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenFeedback();
              }}
              className="flex items-center justify-center gap-2 rounded-2xl border border-slate-800 bg-slate-950/60 px-3 py-3 text-xs font-semibold text-slate-200 hover:border-slate-700 transition"
            >
              <MessageSquarePlus className="h-4 w-4 text-slate-400" aria-hidden="true" />
              Send Feedback
            </button>
          </div>

          {showInstallApp && (
            <button
              type="button"
              onClick={() => {
                onClose();
                onInstallApp();
              }}
              className="w-full flex items-center justify-center gap-2 rounded-2xl border border-amber-500/35 bg-amber-500/10 px-3 py-3 text-xs font-semibold text-amber-300 hover:bg-amber-500/20 transition"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Install App (PWA)
            </button>
          )}

          <div className="rounded-2xl border border-slate-800 bg-slate-950/60 p-3 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <div
                aria-hidden="true"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-800 text-xs font-semibold text-slate-200"
              >
                {userInitials(user)}
              </div>
              <div className="min-w-0">
                <div className="truncate text-sm font-medium text-slate-100">{name}</div>
                {user.display_name?.trim() && (
                  <div className="truncate text-[11px] text-slate-400">{user.email}</div>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => {
                onClose();
                onLogout();
              }}
              className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/20 transition shrink-0"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              Sign out
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function Layout(props: LayoutProps) {
  return (
    <PrivacyBlurProvider>
      <LayoutShell {...props} />
    </PrivacyBlurProvider>
  );
}

function LayoutShell({ user, onLogout, onSwitchWorkspace }: LayoutProps) {
  const qc = useQueryClient();
  const toast = useToast();
  const location = useLocation();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [installModalOpen, setInstallModalOpen] = useState(false);
  const { canInstall, installed, platform, promptInstall } = usePwaInstall();
  const activeRole = getWorkspaceRole(user.workspace);
  const sections = useVisibleSections(user);
  const visibleItems = sections.flatMap((section) => section.items);
  const paletteDestinations = useMemo(
    () =>
      sections.flatMap((section) =>
        section.items.map((item) => ({
          to: item.to,
          label: item.label,
          section: section.label,
        }))
      ),
    [sections]
  );

  useEffect(() => {
    setMoreOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const canEdit = canEditWorkspace(user.workspace);
  const mobileTabPaths = canEdit
    ? ["/collection", "/scan", "/", "/settings"]
    : ["/collection", "/alerts", "/", "/settings"];
  const mobileTabs = mobileTabPaths.flatMap((path) => {
    const item = visibleItems.find((candidate) => candidate.to === path);
    if (!item) return [];
    return [
      {
        ...item,
        label: item.to === "/" ? "Portfolio" : item.to === "/scan" ? "Scan" : item.label,
      },
    ];
  });
  const isSecondaryRoute =
    !MOBILE_PRIMARY_PATHS.some((p) => isNavItemActive(location.pathname, p)) &&
    !location.pathname.startsWith("/items/");
  const mobileTitle = getMobilePageTitle(location.pathname);

  const pendingInvitesQuery = useQuery({
    queryKey: ["pendingInvites", user.id],
    queryFn: () =>
      typeof api.listPendingInvites === "function"
        ? api.listPendingInvites()
        : Promise.resolve([]),
  });

  const acceptInviteMut = useMutation({
    mutationFn: (token: string) => api.acceptInvite(token),
    onSuccess: async (ws) => {
      toast.success(`Joined shared vault "${ws.name}".`);
      qc.invalidateQueries({ queryKey: ["pendingInvites"] });
      qc.invalidateQueries({ queryKey: ["workspaces"] });
      await onSwitchWorkspace?.(ws.id);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to accept invitation.");
    },
  });

  const declineInviteMut = useMutation({
    mutationFn: (token: string) => api.declineInvite(token),
    onSuccess: () => {
      toast.info("Vault invitation declined.");
      qc.invalidateQueries({ queryKey: ["pendingInvites"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to decline invitation.");
    },
  });

  const pendingInvites = pendingInvitesQuery.data ?? [];

  return (
    <div className="min-h-screen min-h-dvh bg-slate-950 text-slate-100 flex flex-col md:flex-row">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:px-4 focus:py-2 focus:rounded-lg focus:bg-amber-500 focus:text-slate-950 focus:font-semibold focus:text-sm"
      >
        Skip to main content
      </a>
      {/* Desktop Sidebar */}
      <aside className="no-print hidden md:flex md:w-64 md:sticky md:top-0 md:h-screen md:flex-col md:border-r md:border-slate-800/80 md:bg-slate-900">
        <div className="shrink-0 px-4 pb-3 pt-4">
          <div className="mb-3 px-1 py-1">
            <BrandLogo size="md" subtitle={user.workspace.name} />
          </div>
          <div className="space-y-1.5">
            <VaultSwitcher user={user} onSwitchWorkspace={onSwitchWorkspace} />
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              aria-label="Open command palette"
              className="w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 hover:border-amber-500/40 text-xs text-slate-400 hover:text-slate-200 transition"
            >
              <span className="inline-flex items-center gap-1.5">
                <Search className="h-3.5 w-3.5" />
                Search...
              </span>
              <kbd className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-400">
                ⌘K
              </kbd>
            </button>
            <PrivacyBlurToggle className="w-full justify-center" />
            <button
              type="button"
              onClick={() => setFeedbackOpen(true)}
              className="w-full flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-slate-800 hover:bg-slate-800/60 text-xs text-slate-400 hover:text-slate-200 transition"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              Send Feedback
            </button>
            {user.workspace.is_shared && (
              <div className="flex items-center justify-between gap-1 px-2 text-[11px] text-sky-300">
                <span>Shared ({activeRole === "EDITOR" ? "Editor" : "Viewer"})</span>
                {user.workspace.owner_email && (
                  <span className="max-w-[115px] truncate text-slate-400">{user.workspace.owner_email}</span>
                )}
              </div>
            )}
          </div>
        </div>

        <SidebarNav sections={sections} />
        <AccountFooter user={user} onLogout={onLogout} />
      </aside>

      {/* Mobile Top Bar */}
      <header className="no-print md:hidden pwa-no-callout flex items-center justify-between gap-2 px-4 py-2.5 pt-[calc(0.625rem+env(safe-area-inset-top,0px))] pl-[max(1rem,env(safe-area-inset-left,0px))] pr-[max(1rem,env(safe-area-inset-right,0px))] border-b border-slate-800/90 bg-slate-900/90 backdrop-blur-xl sticky top-0 z-30">
        <div className="flex items-center gap-2.5 min-w-0">
          <BrandLogo size="sm" showWordmark={false} />
          <span className="truncate text-base font-bold tracking-tight text-slate-100">
            {mobileTitle}
          </span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <VaultSwitcher user={user} onSwitchWorkspace={onSwitchWorkspace} compact />
          <PrivacyBlurToggle compact />
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            aria-label="Search"
            className="flex h-10 w-10 items-center justify-center rounded-xl border border-slate-700 bg-slate-900/80 text-slate-300 hover:text-amber-300 transition"
          >
            <Search className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <OfflineBanner />
        <main className="flex-1 pb-10 md:pb-8 px-4 py-5 md:px-8 md:py-7 max-w-7xl w-full mx-auto">
          {pendingInvites.length > 0 && (
            <section
              aria-label="Pending Vault Invitations"
              className="no-print mb-5 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 space-y-2.5"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
                <Users className="h-4 w-4 shrink-0" />
                Pending Vault Invitations ({pendingInvites.length})
              </div>
              <div className="space-y-2">
                {pendingInvites.map((inv) => (
                  <div
                    key={inv.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-900/90 border border-slate-800 px-3 py-2 text-xs"
                  >
                    <div className="min-w-0">
                      <span className="font-semibold text-slate-100">
                        {inv.workspace_name}
                      </span>
                      <span className="text-slate-400">
                        {" "}
                        • invited by {inv.invited_by_email} as{" "}
                      </span>
                      <span className="font-medium text-amber-300">
                        {inv.role === "EDITOR" ? "Editor" : "Viewer"}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={
                          acceptInviteMut.isPending || declineInviteMut.isPending
                        }
                        onClick={() => acceptInviteMut.mutate(inv.token)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" /> Accept
                      </button>
                      <button
                        type="button"
                        disabled={
                          acceptInviteMut.isPending || declineInviteMut.isPending
                        }
                        onClick={() => declineInviteMut.mutate(inv.token)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-700 hover:bg-slate-800 text-slate-300 disabled:opacity-50"
                      >
                        <X className="h-3.5 w-3.5" /> Decline
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
          <WorkspaceProvider value={user.workspace}>
            <div id="main-content" tabIndex={-1} className="outline-none">
              <Outlet />
            </div>
          </WorkspaceProvider>
        </main>
        <div className="hidden md:block">
          <SiteFooter compact />
        </div>
        <div className="md:hidden h-[calc(4.25rem+env(safe-area-inset-bottom,0px))]" aria-hidden="true" />
      </div>

      {/* Mobile Bottom Nav (iOS-aligned 5-tab bar: Vault, Scan/Alerts, Portfolio, More, Settings) */}
      <nav
        aria-label="Mobile navigation"
        className="no-print md:hidden pwa-no-callout fixed bottom-0 inset-x-0 bg-slate-900/95 backdrop-blur-xl border-t border-slate-800/90 grid grid-cols-5 pt-1.5 pb-[calc(0.5rem+env(safe-area-inset-bottom,0px))] pl-[env(safe-area-inset-left,0px)] pr-[env(safe-area-inset-right,0px)] z-40 transform translate-z-0 will-change-transform"
        style={{ WebkitTransform: "translateZ(0)" }}
      >
        {mobileTabs.slice(0, 3).map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center gap-0.5 min-h-[44px] px-1 py-1 rounded-xl text-[11px] font-medium transition active:scale-[0.96] ${
                isActive ? "text-amber-400" : "text-slate-400"
              }`
            }
          >
            <Icon className="h-5 w-5" aria-hidden="true" />
            <span className="truncate max-w-full">{label}</span>
          </NavLink>
        ))}
        <button
          type="button"
          onClick={() => setMoreOpen(true)}
          aria-expanded={moreOpen}
          aria-controls="mobile-more-sheet"
          className={`flex flex-col items-center justify-center gap-0.5 min-h-[44px] px-1 py-1 rounded-xl text-[11px] font-medium transition active:scale-[0.96] cursor-pointer ${
            moreOpen || isSecondaryRoute ? "text-amber-400" : "text-slate-400"
          }`}
        >
          <LayoutGrid className="h-5 w-5" aria-hidden="true" />
          <span>More</span>
        </button>
        {mobileTabs[3] && (() => {
          const SettingsTab = mobileTabs[3];
          const Icon = SettingsTab.icon;
          return (
            <NavLink
              key={SettingsTab.to}
              to={SettingsTab.to}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-0.5 min-h-[44px] px-1 py-1 rounded-xl text-[11px] font-medium transition active:scale-[0.96] ${
                  isActive ? "text-amber-400" : "text-slate-400"
                }`
              }
            >
              <Icon className="h-5 w-5" aria-hidden="true" />
              <span className="truncate max-w-full">{SettingsTab.label}</span>
            </NavLink>
          );
        })()}
      </nav>

      <MobileMoreSheet
        open={moreOpen}
        onClose={() => setMoreOpen(false)}
        sections={sections}
        pathname={location.pathname}
        user={user}
        onLogout={onLogout}
        onOpenFeedback={() => setFeedbackOpen(true)}
        onOpenSearch={() => setPaletteOpen(true)}
        showInstallApp={!installed}
        onInstallApp={() => {
          if (canInstall) {
            void promptInstall();
          } else {
            setInstallModalOpen(true);
          }
        }}
      />

      <PwaInstallModal
        open={installModalOpen}
        onClose={() => setInstallModalOpen(false)}
        platform={platform}
        canInstall={canInstall}
        installed={installed}
        onPromptInstall={promptInstall}
      />

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        destinations={paletteDestinations}
      />
      <FeedbackDialog
        open={feedbackOpen}
        onClose={() => setFeedbackOpen(false)}
        defaultEmail={user.email}
      />
      <WhatsNewDialog />
    </div>
  );
}

