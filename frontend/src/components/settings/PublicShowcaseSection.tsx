import { Share2 } from "lucide-react";
import { useState } from "react";
import { ShowcaseManagerModal } from "../showcase/ShowcaseManagerModal";

interface PublicShowcaseSectionProps {
  canEdit: boolean;
}

export function PublicShowcaseSection({ canEdit }: PublicShowcaseSectionProps) {
  const [open, setOpen] = useState(false);
  return (
    <section
      aria-labelledby="public-showcase-heading"
      className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-3"
    >
      <div className="flex items-center gap-2">
        <Share2 className="h-4 w-4 text-amber-400" />
        <h2 id="public-showcase-heading" className="text-base font-semibold">
          Public Showcase Links
        </h2>
      </div>
      <p className="text-sm text-slate-400">
        Share an unlisted, read-only gallery of a vault, container, or tag on Reddit or Discord without
        granting vault access. Cost basis, storage locations, and your email are never exposed, and cert
        numbers are masked by default. Free plans include 1 active showcase; Plus adds unlimited
        showcases, custom links, and inquiries.
      </p>
      {canEdit ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold"
        >
          Manage showcases
        </button>
      ) : (
        <p className="text-xs text-slate-500">Only Owners and Editors can manage showcase links.</p>
      )}
      {canEdit && (
        <ShowcaseManagerModal open={open} onClose={() => setOpen(false)} canEdit={canEdit} />
      )}
    </section>
  );
}
