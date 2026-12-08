import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { ShowcaseManagerModal } from "../components/showcase/ShowcaseManagerModal";
import { PublicShowcaseSection } from "../components/settings/PublicShowcaseSection";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { ApiError } from "../lib/api";
import { isPrivateRoute } from "../lib/seo";
import { PublicShowcasePage } from "../pages/PublicShowcasePage";

function wrap(ui: React.ReactElement, route = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const SHOWCASE: apiModule.Showcase = {
  id: "sc-1",
  slug: "abc123def456",
  public_path: "/s/abc123def456",
  title: "Dansco 7070",
  description: "",
  scope_type: "CONTAINER",
  scope_id_or_tag: "c-1",
  scope_label: "Container: Dansco 7070",
  is_active: true,
  is_live: true,
  show_market_value: true,
  show_cost_basis: false,
  mask_cert_numbers: true,
  allow_inquiries: false,
  expires_at: null,
  view_count: 7,
  inquiry_count: 2,
  created_at: "2026-01-01T00:00:00Z",
};

const CONTAINERS: apiModule.ContainerNode[] = [
  {
    id: "c-1",
    name: "Dansco 7070",
    container_type: "BINDER",
    parent_id: null,
    location_notes: "",
    direct_item_count: 1,
    total_item_count: 1,
    total_market_value: "0",
    total_melt_value: "0",
    children: [],
  },
];

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ShowcaseManagerModal", () => {
  beforeEach(() => {
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue(CONTAINERS);
  });

  it("creates a container showcase with default privacy redaction and lists links", async () => {
    const listSpy = vi.spyOn(apiModule.api, "listShowcases").mockResolvedValue([SHOWCASE]);
    const createSpy = vi.spyOn(apiModule.api, "createShowcase").mockResolvedValue(SHOWCASE);

    wrap(
      <ShowcaseManagerModal
        open
        onClose={vi.fn()}
        canEdit
        defaultScope={{ scope_type: "CONTAINER", scope_id_or_tag: "c-1", title: "Dansco 7070" }}
      />,
    );

    expect(await screen.findByText(/7 views • 2 inquiries/)).toBeInTheDocument();
    expect(screen.getByText(/\/s\/abc123def456/)).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(listSpy).toHaveBeenCalled();

    // Defaults: market value on, cost basis OFF, cert masking ON, inquiries off.
    expect(screen.getByLabelText(/Show market value/)).toBeChecked();
    expect(screen.getByLabelText(/Show cost basis/)).not.toBeChecked();
    expect(screen.getByLabelText(/Mask cert numbers/)).toBeChecked();
    expect(screen.getByLabelText(/Allow inquiries/)).not.toBeChecked();
    expect(screen.getByLabelText("Title")).toHaveValue("Dansco 7070");
    await waitFor(() => expect(screen.getByLabelText("Container")).toHaveValue("c-1"));

    fireEvent.click(screen.getByRole("button", { name: "Create showcase link" }));
    await waitFor(() => expect(createSpy).toHaveBeenCalled());
    expect(createSpy.mock.calls[0][0]).toEqual({
      title: "Dansco 7070",
      description: "",
      scope_type: "CONTAINER",
      scope_id_or_tag: "c-1",
      slug: null,
      show_market_value: true,
      show_cost_basis: false,
      mask_cert_numbers: true,
      allow_inquiries: false,
    });
  });

  it("validates inputs and surfaces Free-tier quota with an upgrade link", async () => {
    vi.spyOn(apiModule.api, "listShowcases").mockResolvedValue([]);
    const createSpy = vi.spyOn(apiModule.api, "createShowcase").mockRejectedValue(
      new ApiError("Your Free plan includes 1 active public showcase.", {
        status: 402,
        code: "PLAN_LIMIT_REACHED",
        limit_type: "showcases",
      }),
    );
    wrap(<ShowcaseManagerModal open onClose={vi.fn()} canEdit />);
    expect(await screen.findByText("No showcase links yet.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create showcase link" }));
    expect(await screen.findByText("Give your showcase a title.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Tag set" } });
    fireEvent.change(screen.getByLabelText("What to share"), { target: { value: "CONTAINER" } });
    await waitFor(() => expect(screen.getByLabelText("Container")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Create showcase link" }));
    expect(await screen.findByText("Choose a container to showcase.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Container"), { target: { value: "c-1" } });

    fireEvent.change(screen.getByLabelText("What to share"), { target: { value: "TAG" } });
    fireEvent.click(screen.getByRole("button", { name: "Create showcase link" }));
    expect(await screen.findByText("Enter a tag to showcase.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Tag"), { target: { value: "lincoln" } });
    fireEvent.click(screen.getByLabelText(/Show cost basis/));
    fireEvent.click(screen.getByRole("button", { name: "Create showcase link" }));
    expect(await screen.findByText(/Free plan includes 1 active public showcase/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upgrade your plan" })).toBeInTheDocument();
    expect(createSpy).toHaveBeenCalledWith(
      expect.objectContaining({ scope_type: "TAG", scope_id_or_tag: "lincoln", show_cost_basis: true }),
    );
  });

  it("pauses, copies, and revokes a showcase", async () => {
    vi.spyOn(apiModule.api, "listShowcases").mockResolvedValue([SHOWCASE]);
    const updateSpy = vi
      .spyOn(apiModule.api, "updateShowcase")
      .mockResolvedValue({ ...SHOWCASE, is_active: false, is_live: false });
    const deleteSpy = vi.spyOn(apiModule.api, "deleteShowcase").mockResolvedValue(undefined);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    const realSetTimeout = window.setTimeout.bind(window);
    const timeoutSpy = vi.spyOn(window, "setTimeout").mockImplementation(
      (cb: TimerHandler, delay?: number, ...args: unknown[]) => {
        if (delay === 2000) {
          if (typeof cb === "function") cb();
          return 0 as unknown as ReturnType<typeof setTimeout>;
        }
        return realSetTimeout(cb, delay, ...args) as unknown as ReturnType<typeof setTimeout>;
      },
    );
    wrap(<ShowcaseManagerModal open onClose={vi.fn()} canEdit />);
    fireEvent.click(await screen.findByRole("button", { name: /Copy link for Dansco 7070/ }));
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/s/abc123def456`),
    );
    expect(screen.queryByText("Copied")).toBeNull();
    timeoutSpy.mockRestore();

    fireEvent.click(screen.getByRole("button", { name: "Pause Dansco 7070" }));
    await waitFor(() => expect(updateSpy).toHaveBeenCalledWith("sc-1", { is_active: false }));

    fireEvent.click(screen.getByRole("button", { name: /Revoke Dansco 7070/ }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm revoke" }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalled());
    expect(deleteSpy.mock.calls[0][0]).toBe("sc-1");
  });

  it("surfaces toggle/delete errors, copy failures, and resume paused showcases", async () => {
    vi.spyOn(apiModule.api, "listShowcases").mockResolvedValue([{ ...SHOWCASE, is_active: false, is_live: false }]);
    vi.spyOn(apiModule.api, "updateShowcase")
      .mockRejectedValueOnce(new ApiError("Quota", { status: 402 }))
      .mockResolvedValueOnce({ ...SHOWCASE, is_active: true, is_live: true });
    vi.spyOn(apiModule.api, "deleteShowcase").mockRejectedValue(new Error("revoke failed"));
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: vi.fn().mockRejectedValue(new Error("nope")) },
    });

    wrap(<ShowcaseManagerModal open onClose={vi.fn()} canEdit />);
    fireEvent.click(await screen.findByRole("button", { name: /Copy link for Dansco 7070/ }));
    expect(await screen.findByText(/Could not copy the link/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Resume Dansco 7070/ }));
    expect(await screen.findByText("Quota")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Revoke Dansco 7070/ }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: /Revoke Dansco 7070/ }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm revoke" }));
    expect(await screen.findByText("revoke failed")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Description (optional)"), { target: { value: "Notes" } });
    fireEvent.change(screen.getByLabelText(/Custom link name/), { target: { value: "my-set" } });
    fireEvent.click(screen.getByRole("button", { name: /Resume Dansco 7070/ }));
    await waitFor(() => expect(apiModule.api.updateShowcase).toHaveBeenCalledTimes(2));
  });

  it("shows read-only copy for viewers and does not fetch", () => {
    const listSpy = vi.spyOn(apiModule.api, "listShowcases").mockResolvedValue([]);
    wrap(<ShowcaseManagerModal open onClose={vi.fn()} canEdit={false} />);
    expect(screen.getByText(/Only vault Owners and Editors/)).toBeInTheDocument();
    expect(listSpy).not.toHaveBeenCalled();
  });

  it("Settings section opens the manager for editors and hides it for viewers", async () => {
    vi.spyOn(apiModule.api, "listShowcases").mockResolvedValue([]);
    const view = wrap(<PublicShowcaseSection canEdit />);
    fireEvent.click(screen.getByRole("button", { name: "Manage showcases" }));
    const dialog = await screen.findByRole("dialog", { name: "Public showcase links" });
    expect(dialog).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close showcase manager" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Public showcase links" })).toBeNull());
    view.unmount();
    wrap(<PublicShowcaseSection canEdit={false} />);
    expect(screen.queryByRole("button", { name: "Manage showcases" })).toBeNull();
  });
});

function publicPayload(overrides: Partial<apiModule.PublicShowcase> = {}): apiModule.PublicShowcase {
  return {
    slug: "abc123def456",
    title: "Lincoln Cents",
    description: "My key dates",
    item_count: 2,
    show_market_value: false,
    show_cost_basis: false,
    mask_cert_numbers: true,
    allow_inquiries: true,
    items: [
      {
        id: "i1",
        title: "1909-S VDB Lincoln Cent",
        category: "COIN",
        status: "IN_COLLECTION",
        country: "United States",
        year: "1909",
        mint_or_refiner: "San Francisco",
        denomination: "1C",
        series: "Lincoln",
        quantity: 1,
        metal_type: "NONE",
        weight_value: "0",
        weight_unit: "G",
        grading_service: "PCGS",
        grade: "MS64",
        cert_number: "****1048",
        cert_masked: true,
        mint_mark: "S",
        variety: "VDB",
        photos: [
          {
            url: "/media/s/1/sig/a.png",
            thumbnail_url: "/media/s/1/sig/a_t.png",
            label: "OBVERSE",
            is_primary: true,
          },
          { url: "/media/s/1/sig/b.png", thumbnail_url: null, label: "REVERSE", is_primary: false },
        ],
      },
      {
        id: "i2",
        title: "Loose Round",
        category: "ROUND",
        status: "FOR_SALE",
        country: "",
        year: "",
        mint_or_refiner: "",
        denomination: "",
        series: "",
        quantity: 3,
        metal_type: "SILVER",
        weight_value: "1",
        weight_unit: "OZ_T",
        grading_service: "NONE",
        grade: "",
        cert_number: "",
        cert_masked: false,
        mint_mark: "",
        variety: "",
        photos: [],
      },
    ],
    ...overrides,
  };
}

function renderPublic(slug = "abc123def456") {
  return wrap(
    <Routes>
      <Route path="/s/:slug" element={<PublicShowcasePage />} />
    </Routes>,
    `/s/${slug}`,
  );
}

describe("PublicShowcasePage (/s/:slug)", () => {
  it("renders the gallery with masked certs, no cost/value fields, and noindex SEO", async () => {
    const spy = vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(publicPayload());
    renderPublic();

    expect(await screen.findByRole("heading", { name: "Lincoln Cents" })).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith("abc123def456");
    expect(screen.getByText("My key dates")).toBeInTheDocument();
    expect(screen.getByText("2 items")).toBeInTheDocument();
    expect(screen.getByText(/PCGS MS64 • \*\*\*\*1048/)).toBeInTheDocument();
    expect(screen.queryByText(/\$/)).toBeNull();
    expect(document.querySelector('meta[name="robots"]')).toHaveAttribute("content", "noindex, nofollow");
    expect(document.title).toContain("Lincoln Cents");
    const thumb = screen.getByAltText("1909-S VDB Lincoln Cent") as HTMLImageElement;
    expect(thumb.getAttribute("src")).toBe("/media/s/1/sig/a_t.png");
  });

  it("shows market value only when the API included it", async () => {
    const payload = publicPayload({ show_market_value: true });
    payload.items[0] = { ...payload.items[0], total_market_value: "2500.00", market_value_unit: "2500.00" };
    vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(payload);
    renderPublic();
    expect(await screen.findByText("$2,500.00")).toBeInTheDocument();
  });

  it("opens a lightbox with masked cert, photo carousel, and closes", async () => {
    vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(publicPayload());
    renderPublic();
    fireEvent.click(await screen.findByRole("button", { name: "View 1909-S VDB Lincoln Cent" }));

    const dialog = await screen.findByRole("dialog", { name: /1909-S VDB Lincoln Cent details/ });
    expect(within(dialog).getByTestId("showcase-cert")).toHaveTextContent("****1048");
    expect(within(dialog).queryByText("Purchase price")).toBeNull();
    expect(within(dialog).getByText("Photo 1 of 2")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Next photo" }));
    expect(within(dialog).getByText("Photo 2 of 2")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Previous photo" }));
    expect(within(dialog).getByText("Photo 1 of 2")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Close item" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("omits cert rows when the item has no cert number", async () => {
    vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(publicPayload());
    renderPublic();
    fireEvent.click(await screen.findByRole("button", { name: "View Loose Round" }));
    const dialog = await screen.findByRole("dialog", { name: /Loose Round details/ });
    expect(within(dialog).queryByTestId("showcase-cert")).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Close item" }));
  });

  it("shows cost basis only when included by the API", async () => {
    const payload = publicPayload({ show_cost_basis: true, allow_inquiries: false });
    payload.items[0] = { ...payload.items[0], purchase_price: "1234.56" };
    vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(payload);
    renderPublic();
    fireEvent.click(await screen.findByRole("button", { name: "View 1909-S VDB Lincoln Cent" }));
    expect(await screen.findByText("$1,234.56")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Inquire/ })).toBeNull();
  });

  it("sends an inquiry through the relay modal and handles rate limits", async () => {
    vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(publicPayload());
    const inquireSpy = vi
      .spyOn(apiModule.api, "inquirePublicShowcase")
      .mockRejectedValueOnce(new ApiError("Too many attempts.", { status: 429 }))
      .mockResolvedValueOnce({ detail: "ok" });
    renderPublic();
    fireEvent.click(await screen.findByRole("button", { name: "View 1909-S VDB Lincoln Cent" }));
    fireEvent.click(await screen.findByRole("button", { name: /Inquire \/ Make Offer/ }));

    const dialog = await screen.findByRole("dialog", { name: "Inquire about this item" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Send message" }));
    expect(await within(dialog).findByText("Email and message are required.")).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Your name (optional)"), { target: { value: "Bob" } });
    fireEvent.change(within(dialog).getByLabelText("Your email"), { target: { value: "bob@example.org" } });
    fireEvent.change(within(dialog).getByLabelText("Message or offer"), { target: { value: "Offer $50" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Send message" }));
    expect(await within(dialog).findByText(/Too many messages/)).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Send message" }));
    expect(await within(dialog).findByText(/Your message was sent to the collector/)).toBeInTheDocument();
    expect(inquireSpy).toHaveBeenLastCalledWith("abc123def456", {
      item_id: "i1",
      name: "Bob",
      email: "bob@example.org",
      message: "Offer $50",
    });
    expect(screen.queryByText(/owner@/)).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Inquire about this item" })).toBeNull());
  });

  it("renders an unavailable state for missing/expired links and empty showcases", async () => {
    vi.spyOn(apiModule.api, "getPublicShowcase").mockRejectedValueOnce(
      new ApiError("Showcase not found.", { status: 404 }),
    );
    const view = renderPublic("nope-nope-nope");
    expect(await screen.findByText("Showcase unavailable")).toBeInTheDocument();
    view.unmount();

    vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValueOnce(
      publicPayload({ items: [], item_count: 0 }),
    );
    renderPublic();
    expect(await screen.findByText(/Nothing to show/)).toBeInTheDocument();
  });
});

describe("/s/:slug routing", () => {
  it("is reachable for signed-out visitors and flagged as a noindex private route", async () => {
    expect(isPrivateRoute("/s/abc123def456")).toBe(true);
    expect(isPrivateRoute("/specs")).toBe(false);
    localStorage.removeItem(apiModule.TOKEN_KEY);
    const spy = vi.spyOn(apiModule.api, "getPublicShowcase").mockResolvedValue(publicPayload());
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/s/abc123def456"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Lincoln Cents" })).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith("abc123def456");
  });
});

describe("public showcase API client", () => {
  it("calls public endpoints without auth or workspace headers and manage endpoints with them", async () => {
    apiModule.setAuthToken("tok");
    apiModule.setActiveWorkspaceId("ws-9");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(JSON.stringify({ detail: "ok" }), { status: 200 }));

    await apiModule.api.getPublicShowcase("slug-1");
    await apiModule.api.inquirePublicShowcase("slug-1", { email: "a@b.co", message: "hi" });
    await apiModule.api.listShowcases();

    const [pubUrl, pubInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(pubUrl).toBe("/api/v1/public/showcases/slug-1");
    const pubHeaders = new Headers(pubInit.headers);
    expect(pubHeaders.get("Authorization")).toBeNull();
    expect(pubHeaders.get("X-Workspace-Id")).toBeNull();

    const [inqUrl, inqInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(inqUrl).toBe("/api/v1/public/showcases/slug-1/inquire");
    expect(inqInit.method).toBe("POST");
    expect(new Headers(inqInit.headers).get("Authorization")).toBeNull();

    const [listUrl, listInit] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(listUrl).toBe("/api/v1/catalog/showcases/");
    expect(new Headers(listInit.headers).get("Authorization")).toBe("Bearer tok");
    expect(new Headers(listInit.headers).get("X-Workspace-Id")).toBe("ws-9");

    apiModule.setAuthToken(null);
    apiModule.setActiveWorkspaceId(null);
  });
});
