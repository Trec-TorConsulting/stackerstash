import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { useState } from "react";
import { Modal } from "../components/Modal";
import { VaultSwitcher } from "../components/VaultSwitcher";
import { ToastProvider, useToast } from "../components/ToastProvider";
import { Layout } from "../components/Layout";
import { PhotoCropRotateView } from "../components/PhotoCropRotateView";
import { CollectionItemCard } from "../components/collection/CollectionItemCard";
import type { AuthUser, CollectionItem } from "../lib/api";

const TEST_USER: AuthUser = {
  id: "u1",
  email: "owner@example.com",
  display_name: "Owner",
  is_staff: true,
  is_superuser: false,
  workspace: {
    id: "ws-1",
    name: "Primary Vault",
    slug: "primary",
    default_currency: "USD",
    role: "OWNER",
  },
  workspaces: [
    {
      id: "ws-1",
      name: "Primary Vault",
      slug: "primary",
      default_currency: "USD",
      role: "OWNER",
    },
    {
      id: "ws-2",
      name: "Bullion Vault",
      slug: "bullion",
      default_currency: "USD",
      role: "OWNER",
    },
  ],
};

function ModalHarness() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Open Dialog
      </button>
      <Modal open={open} onClose={() => setOpen(false)} ariaLabel="Test Dialog">
        <button type="button">First Action</button>
        <button type="button" onClick={() => setOpen(false)}>
          Last Action
        </button>
      </Modal>
    </div>
  );
}

describe("Change 5: WCAG 2.1 AA Accessibility Remediation", () => {
  it("Modal traps focus, locks body scroll, closes on Escape, and restores trigger focus", async () => {
    render(<ModalHarness />);
    const trigger = screen.getByRole("button", { name: "Open Dialog" });
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = screen.getByRole("dialog", { name: "Test Dialog" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(document.body.style.overflow).toBe("hidden");

    const firstBtn = screen.getByRole("button", { name: "First Action" });
    const lastBtn = screen.getByRole("button", { name: "Last Action" });
    await waitFor(() => expect(document.activeElement).toBe(firstBtn));

    // Shift+Tab from first wraps to last
    fireEvent.keyDown(window, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(lastBtn);

    // Tab from last wraps to first
    fireEvent.keyDown(window, { key: "Tab" });
    expect(document.activeElement).toBe(firstBtn);

    // Escape closes and restores focus
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.body.style.overflow).toBe("");
    expect(document.activeElement).toBe(trigger);
  });

  it("VaultSwitcher separates listbox options from New Vault form and supports Arrow/Escape keys", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ToastProvider>
            <VaultSwitcher user={TEST_USER} />
          </ToastProvider>
        </MemoryRouter>
      </QueryClientProvider>
    );

    const trigger = screen.getByRole("button", { name: "Switch active vault" });
    fireEvent.click(trigger);

    const listbox = screen.getByRole("listbox", { name: "Available vaults" });
    expect(listbox.querySelector("form")).toBeNull();
    const options = screen.getAllByRole("option");
    expect(options).toHaveLength(2);

    fireEvent.keyDown(listbox, { key: "ArrowDown" });
    expect(document.activeElement).toBe(options[0]);
    fireEvent.keyDown(listbox, { key: "ArrowDown" });
    expect(document.activeElement).toBe(options[1]);
    fireEvent.keyDown(listbox, { key: "Escape" });
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("ToastProvider keeps polite and assertive live regions permanently mounted", () => {
    function Trigger() {
      const toast = useToast();
      return (
        <button type="button" onClick={() => toast.error("Failed save")}>
          Trigger Error
        </button>
      );
    }
    const { container } = render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>
    );
    const polite = container.querySelector('[aria-live="polite"]');
    const assertive = container.querySelector('[aria-live="assertive"]');
    expect(polite).not.toBeNull();
    expect(assertive).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Trigger Error" }));
    expect(assertive?.querySelector('[role="alert"]')).not.toBeNull();
    expect(polite?.querySelector('[role="alert"]')).toBeNull();
  });

  it("Layout provides skip-to-main link, distinct nav landmarks, and caps mobile bottom nav at <= 5 items", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Layout user={TEST_USER} onLogout={vi.fn()} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const skip = screen.getByRole("link", { name: "Skip to main content" });
    expect(skip).toHaveAttribute("href", "#main-content");
    expect(document.getElementById("main-content")).not.toBeNull();

    const desktopNav = screen.getByRole("navigation", { name: "Primary navigation" });
    const mobileNav = screen.getByRole("navigation", { name: "Mobile navigation" });
    expect(desktopNav).toBeInTheDocument();
    expect(mobileNav.querySelectorAll("a").length).toBeLessThanOrEqual(5);
  });

  it("groups the sidebar into closeable sections and remembers which are closed", () => {
    localStorage.clear();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const ui = (
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <Layout user={TEST_USER} onLogout={vi.fn()} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const first = render(ui);
    const desktopNav = screen.getByRole("navigation", { name: "Primary navigation" });
    expect(within(desktopNav).getByRole("link", { name: "Vault" })).toBeInTheDocument();
    expect(within(desktopNav).getByRole("link", { name: "Settings" })).toBeInTheDocument();
    expect(within(desktopNav).queryByRole("link", { name: "Albums" })).not.toBeInTheDocument();
    expect(within(desktopNav).queryByRole("link", { name: "Deal Finder" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dealer" })).not.toBeInTheDocument();

    const sets = within(desktopNav).getByRole("button", { name: "Tools" });
    expect(sets).toHaveAttribute("aria-expanded", "false");
    expect(sets).toHaveAttribute("aria-controls", "nav-section-tools");
    fireEvent.click(sets);
    expect(sets).toHaveAttribute("aria-expanded", "true");
    expect(within(desktopNav).getByRole("link", { name: "Albums" })).toHaveAttribute("href", "/albums");
    first.unmount();

    const second = render(ui);
    const reopened = screen.getByRole("navigation", { name: "Primary navigation" });
    expect(within(reopened).getByRole("button", { name: "Tools" })).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(within(reopened).getByRole("button", { name: "Tools" }));
    expect(within(reopened).queryByRole("link", { name: "Albums" })).not.toBeInTheDocument();
    second.unmount();

    render(ui);
    expect(
      within(screen.getByRole("navigation", { name: "Primary navigation" })).getByRole("button", {
        name: "Tools",
      }),
    ).toHaveAttribute("aria-expanded", "false");
    localStorage.clear();
  });

  it("CollectionItemCard renders selection button as sibling of Link (no nested button inside a)", () => {
    const item = {
      id: "item-1",
      title: "1921 Morgan Dollar",
      category: "COIN",
      metal_type: "SILVER",
      quantity: 1,
      grading_service: "NONE",
      grade: "",
      total_market_value: "45.00",
      total_melt_value: "24.00",
    } as CollectionItem;

    const { container } = render(
      <MemoryRouter>
        <CollectionItemCard
          item={item}
          canEdit={true}
          isSelected={false}
          onToggleSelect={vi.fn()}
          onRefreshUrl={vi.fn()}
        />
      </MemoryRouter>
    );

    const link = container.querySelector("a");
    expect(link).not.toBeNull();
    expect(link?.querySelector("button")).toBeNull();
    const selectBtn = screen.getByRole("button", { name: "Select 1921 Morgan Dollar" });
    expect(selectBtn).toHaveAttribute("aria-pressed", "false");
  });

  it("PhotoCropRotateView announces rotation updates via aria-live", () => {
    const file = new File(["img"], "coin.jpg", { type: "image/jpeg" });
    URL.createObjectURL = vi.fn(() => "blob:crop");
    URL.revokeObjectURL = vi.fn();

    render(<PhotoCropRotateView imageFile={file} onConfirm={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.getByText("Rotation 0 degrees")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Rotate right 90 degrees" }));
    expect(screen.getByText("Rotation 90 degrees")).toBeInTheDocument();
  });
});
