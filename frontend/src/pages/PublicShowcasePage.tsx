import { SignedImage } from "../components/SignedImage";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Mail, ShieldCheck, X } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { BrandLogo } from "../components/BrandLogo";
import { Modal } from "../components/Modal";
import { SiteFooter } from "../components/SiteFooter";
import {
  ApiError,
  api,
  type PublicShowcase,
  type PublicShowcaseItem,
  type PublicShowcasePhoto,
} from "../lib/api";
import { CATEGORY_LABELS, METAL_LABELS, formatUsd } from "../lib/format";
import { applySeoToDocument, resolveSeoConfig } from "../lib/seo";

function primaryPhoto(item: PublicShowcaseItem): PublicShowcasePhoto | undefined {
  return item.photos.find((p) => p.is_primary) ?? item.photos[0];
}

function itemSubtitle(item: PublicShowcaseItem): string {
  const parts = [item.year, item.mint_mark, item.denomination].filter(Boolean);
  return parts.join(" ");
}

function gradeLabel(item: PublicShowcaseItem): string {
  if (item.grading_service && item.grading_service !== "NONE") {
    return `${item.grading_service} ${item.grade}`.trim();
  }
  return item.grade || "Raw";
}

function CertDisplay({ item }: { item: PublicShowcaseItem }) {
  if (!item.cert_number) return null;
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-slate-400">Cert #</dt>
      <dd
        className="font-mono text-slate-100"
        data-testid="showcase-cert"
        title={item.cert_masked ? "Cert number masked by the collector" : undefined}
      >
        {item.cert_number}
      </dd>
    </div>
  );
}

function InquiryModal({
  open,
  onClose,
  slug,
  item,
}: {
  open: boolean;
  onClose: () => void;
  slug: string;
  item: PublicShowcaseItem | null;
}) {
  const uid = useId();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  useEffect(() => {
    if (open) {
      setError(null);
      setSent(false);
    }
  }, [open]);

  const sendMut = useMutation({
    mutationFn: () =>
      api.inquirePublicShowcase(slug, {
        item_id: item?.id ?? null,
        name: name.trim(),
        email: email.trim(),
        message: message.trim(),
      }),
    onSuccess: () => {
      setSent(true);
      setMessage("");
      setError(null);
    },
    onError: (err: Error) => {
      setError(
        err instanceof ApiError && err.status === 429
          ? "Too many messages. Please wait a while before trying again."
          : err.message || "Could not send your message.",
      );
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !message.trim()) {
      setError("Email and message are required.");
      return;
    }
    sendMut.mutate();
  }

  const inputCls =
    "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabel="Inquire about this item"
      portal
      backdropClassName="fixed inset-0 z-[60] bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <h2 className="text-lg font-bold">Inquire / Make Offer</h2>
          {item && <p className="text-xs text-slate-400">{item.title}</p>}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close inquiry"
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {sent ? (
        <div role="status" className="space-y-3 text-sm">
          <p className="text-emerald-300">
            Your message was sent to the collector. They can reply to the email you provided.
          </p>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sm font-semibold"
          >
            Close
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label htmlFor={`${uid}-name`} className="block text-xs text-slate-400 mb-1">
              Your name (optional)
            </label>
            <input
              id={`${uid}-name`}
              value={name}
              maxLength={80}
              onChange={(e) => setName(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor={`${uid}-email`} className="block text-xs text-slate-400 mb-1">
              Your email
            </label>
            <input
              id={`${uid}-email`}
              type="email"
              value={email}
              maxLength={254}
              onChange={(e) => setEmail(e.target.value)}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor={`${uid}-msg`} className="block text-xs text-slate-400 mb-1">
              Message or offer
            </label>
            <textarea
              id={`${uid}-msg`}
              rows={4}
              value={message}
              maxLength={2000}
              onChange={(e) => setMessage(e.target.value)}
              className={inputCls}
            />
          </div>
          <p className="text-[11px] text-slate-500">
            Your message is relayed by Stacker Stash. The collector&apos;s email address is never shown to you.
          </p>
          {error && (
            <div role="alert" className="text-xs text-rose-300">
              {error}
            </div>
          )}
          <button
            type="submit"
            disabled={sendMut.isPending}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold disabled:opacity-50"
          >
            {sendMut.isPending ? "Sending…" : "Send message"}
          </button>
        </form>
      )}
    </Modal>
  );
}

function Lightbox({
  item,
  showcase,
  onClose,
  onInquire,
}: {
  item: PublicShowcaseItem;
  showcase: PublicShowcase;
  onClose: () => void;
  onInquire: () => void;
}) {
  const [photoIndex, setPhotoIndex] = useState(0);
  const photo = item.photos[photoIndex];
  const hasMultiple = item.photos.length > 1;
  const metal = item.metal_type && item.metal_type !== "NONE" ? METAL_LABELS[item.metal_type] : null;

  return (
    <Modal
      open
      onClose={onClose}
      ariaLabel={`${item.title} details`}
      portal
      backdropClassName="fixed inset-0 z-50 bg-slate-950/90 backdrop-blur-sm flex items-center justify-center p-4"
      panelClassName="w-full max-w-4xl max-h-[92vh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-4 md:p-5 shadow-2xl"
    >
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="min-w-0">
          <h2 className="text-lg font-bold truncate">{item.title}</h2>
          <p className="text-xs text-slate-400">{itemSubtitle(item) || CATEGORY_LABELS[item.category]}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close item"
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <div className="space-y-2">
          <div className="relative rounded-xl bg-slate-950 border border-slate-800 aspect-square flex items-center justify-center overflow-hidden">
            {photo ? (
              <SignedImage
                src={photo.url}
                variants={photo.variants}
                placeholder={photo.placeholder}
                sizes="(min-width:768px) 50vw, 100vw"
                displayWidth={640}
                alt={`${item.title} — ${photo.label.toLowerCase().replace(/_/g, " ")}`}
                className="h-full w-full object-contain"
              />
            ) : (
              <span className="text-xs text-slate-500">No photo</span>
            )}
            {hasMultiple && (
              <>
                <button
                  type="button"
                  aria-label="Previous photo"
                  onClick={() => setPhotoIndex((i) => (i - 1 + item.photos.length) % item.photos.length)}
                  className="absolute left-2 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-slate-950/80 border border-slate-700"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  aria-label="Next photo"
                  onClick={() => setPhotoIndex((i) => (i + 1) % item.photos.length)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-slate-950/80 border border-slate-700"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </>
            )}
          </div>
          {hasMultiple && (
            <div className="text-center text-[11px] text-slate-500">
              Photo {photoIndex + 1} of {item.photos.length}
            </div>
          )}
        </div>
        <div className="space-y-3 text-sm">
          <dl className="space-y-1.5">
            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Category</dt>
              <dd>{CATEGORY_LABELS[item.category] || item.category}</dd>
            </div>
            {item.country && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Country</dt>
                <dd>{item.country}</dd>
              </div>
            )}
            {item.mint_or_refiner && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Mint / Refiner</dt>
                <dd>{item.mint_or_refiner}</dd>
              </div>
            )}
            {item.series && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Series</dt>
                <dd>{item.series}</dd>
              </div>
            )}
            {item.variety && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Variety</dt>
                <dd>{item.variety}</dd>
              </div>
            )}
            {metal && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Metal</dt>
                <dd>{metal}</dd>
              </div>
            )}
            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Grade</dt>
              <dd className="font-mono">{gradeLabel(item)}</dd>
            </div>
            <CertDisplay item={item} />
            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Quantity</dt>
              <dd className="font-mono">{item.quantity}</dd>
            </div>
            {item.total_market_value !== undefined && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Est. value</dt>
                <dd className="font-mono text-amber-300">{formatUsd(item.total_market_value)}</dd>
              </div>
            )}
            {item.purchase_price !== undefined && item.purchase_price !== null && (
              <div className="flex justify-between gap-3">
                <dt className="text-slate-400">Purchase price</dt>
                <dd className="font-mono">{formatUsd(item.purchase_price)}</dd>
              </div>
            )}
          </dl>
          {showcase.allow_inquiries && (
            <button
              type="button"
              onClick={onInquire}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
            >
              <Mail className="h-4 w-4" /> Inquire / Make Offer
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}

export function PublicShowcasePage() {
  const { slug = "" } = useParams<{ slug: string }>();
  const [selected, setSelected] = useState<PublicShowcaseItem | null>(null);
  const [inquiryOpen, setInquiryOpen] = useState(false);

  const showcaseQuery = useQuery({
    queryKey: ["public-showcase", slug],
    queryFn: () => api.getPublicShowcase(slug),
    enabled: Boolean(slug),
    retry: false,
  });
  const showcase = showcaseQuery.data;

  useEffect(() => {
    const base = resolveSeoConfig(`/s/${slug}`);
    applySeoToDocument({
      ...base,
      title: showcase ? `${showcase.title} — Stacker Stash Showcase` : "Stacker Stash Showcase",
      description: showcase?.description || "A collector's shared coin and currency showcase.",
      robots: "noindex, nofollow",
    });
  }, [slug, showcase]);

  const notFound = showcaseQuery.isError;

  return (
    <div className="min-h-screen min-h-dvh bg-slate-950 text-slate-100 flex flex-col">
      <header className="border-b border-slate-800 bg-slate-900/70">
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
          <Link to="/" aria-label="Stacker Stash home">
            <BrandLogo size="sm" />
          </Link>
          <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" /> Read-only showcase
          </span>
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 py-6 space-y-5">
        {showcaseQuery.isLoading && <p className="text-sm text-slate-400">Loading showcase…</p>}

        {notFound && (
          <div role="alert" className="rounded-2xl border border-slate-800 bg-slate-900 p-8 text-center space-y-2">
            <h1 className="text-xl font-bold">Showcase unavailable</h1>
            <p className="text-sm text-slate-400">
              This link may have expired, been paused, or never existed.
            </p>
          </div>
        )}

        {showcase && (
          <>
            <div>
              <h1 className="text-2xl font-bold tracking-tight">{showcase.title}</h1>
              {showcase.description && (
                <p className="text-sm text-slate-300 mt-1 whitespace-pre-line">{showcase.description}</p>
              )}
              <p className="text-xs text-slate-500 mt-1">
                {showcase.item_count} {showcase.item_count === 1 ? "item" : "items"}
              </p>
            </div>

            {showcase.items.length === 0 ? (
              <p className="text-sm text-slate-500">Nothing to show in this showcase yet.</p>
            ) : (
              <ul className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4" aria-label="Showcase items">
                {showcase.items.map((item) => {
                  const photo = primaryPhoto(item);
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        onClick={() => setSelected(item)}
                        aria-label={`View ${item.title}`}
                        className="w-full text-left rounded-2xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 transition overflow-hidden cursor-pointer"
                      >
                        <div className="aspect-square bg-slate-950 flex items-center justify-center overflow-hidden">
                          {photo ? (
                            <SignedImage
                              src={photo.thumbnail_url || photo.url}
                              variants={photo.variants}
                              placeholder={photo.placeholder}
                              sizes="(min-width:1024px) 25vw, (min-width:640px) 33vw, 50vw"
                              displayWidth={320}
                              alt={item.title}
                              loading="lazy"
                              decoding="async"
                              className="h-full w-full object-cover"
                            />
                          ) : (
                            <span className="text-xs text-slate-600">
                              {CATEGORY_LABELS[item.category]?.slice(0, 4) || "ITEM"}
                            </span>
                          )}
                        </div>
                        <div className="p-3 space-y-0.5">
                          <div className="text-sm font-medium text-slate-100 truncate">{item.title}</div>
                          <div className="text-xs text-slate-400 truncate">
                            {gradeLabel(item)}
                            {item.cert_number ? ` • ${item.cert_number}` : ""}
                          </div>
                          {item.total_market_value !== undefined && (
                            <div className="text-xs font-mono text-amber-300">
                              {formatUsd(item.total_market_value)}
                            </div>
                          )}
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </>
        )}
      </main>

      {selected && showcase && !inquiryOpen && (
        <Lightbox
          item={selected}
          showcase={showcase}
          onClose={() => setSelected(null)}
          onInquire={() => setInquiryOpen(true)}
        />
      )}
      {showcase?.allow_inquiries && (
        <InquiryModal
          open={inquiryOpen}
          onClose={() => setInquiryOpen(false)}
          slug={slug}
          item={selected}
        />
      )}
      <SiteFooter compact />
    </div>
  );
}
