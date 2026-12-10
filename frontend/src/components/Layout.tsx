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
  Eye,
  EyeOff,
  FolderTree,
  Heart,
  KeyRound,
  LayoutDashboard,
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
import { PrivacyBlurProvider, usePrivacyBlur } from "../lib/privacyBlur";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { BrandLogo } from "./BrandLogo";
import { CommandPalette } from "./CommandPalette";
import { FeedbackDialog } from "./FeedbackDialog";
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

/** Bottom bar stays on the five everyday destinations. Alerts fills the fifth slot for view-only vaults. */
const MOBILE_NAV_ORDER = ["/", "/collection", "/scan", "/containers", "/settings", "/alerts"];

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

function PrivacyBlurToggle({ className = "" }: { className?: string }) {
  const { enabled, toggle } = usePrivacyBlur();
  const Icon = enabled ? EyeOff : Eye;
  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={enabled}
      aria-label={enabled ? "Privacy Blur on — show values" : "Privacy Blur off — hide values"}
      title={`Privacy Blur (Alt+Shift+P): ${enabled ? "values hidden" : "tap to hide totals & locations"}`}
      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition cursor-pointer ${
        enabled
          ? "border-amber-500/50 bg-amber-500/15 text-amber-300"
          : "border-slate-700 text-slate-400 hover:text-slate-100 hover:bg-slate-800/60"
      } ${className}`}
    >
      <Icon className="h-4 w-4" aria-hidden="true" />
      <span>{enabled ? "Privacy on" : "Privacy"}</span>
    </button>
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
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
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
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);
  const mobileItems = MOBILE_NAV_ORDER.flatMap((path) => {
    const item = visibleItems.find((candidate) => candidate.to === path);
    return item ? [item] : [];
  }).slice(0, 5);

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
      <header className="no-print md:hidden flex items-center justify-between gap-2 px-4 py-3 pt-[calc(0.75rem+env(safe-area-inset-top,0px))] border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-30">
        <BrandLogo size="sm" />
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            aria-label="Search"
            className="p-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-amber-300"
          >
            <Search className="h-4 w-4" />
          </button>
          <PrivacyBlurToggle />
          <VaultSwitcher user={user} onSwitchWorkspace={onSwitchWorkspace} compact />
          <button
            onClick={onLogout}
            className="text-xs text-slate-400 hover:text-rose-300 flex items-center gap-1 shrink-0"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </div>
      </header>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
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
        <div className="pb-[calc(4.5rem+env(safe-area-inset-bottom,0px))] md:pb-0">
          <SiteFooter compact />
        </div>
      </div>

      {/* Mobile Bottom Nav (capped at <= 5 items) */}
      <nav
        aria-label="Mobile navigation"
        className="no-print md:hidden fixed bottom-0 inset-x-0 bg-slate-900/95 backdrop-blur border-t border-slate-800 flex justify-around pt-2 pb-[calc(0.5rem+env(safe-area-inset-bottom,0px))] pl-[env(safe-area-inset-left,0px)] pr-[env(safe-area-inset-right,0px)] z-40 transform translate-z-0 will-change-transform"
        style={{ WebkitTransform: "translateZ(0)" }}
      >
        {mobileItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex flex-col items-center gap-0.5 px-2 py-1 rounded-lg text-[11px] font-medium ${
                isActive ? "text-amber-400" : "text-slate-400"
              }`
            }
          >
            <Icon className="h-5 w-5" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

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

