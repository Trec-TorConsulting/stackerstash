import { ArrowRight, BookOpen, Compass, Lightbulb, Search, X } from "lucide-react";
import { type FormEvent, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { PublicHeader } from "../components/PublicHeader";
import { SiteFooter } from "../components/SiteFooter";
import {
  HELP_ARTICLES,
  HELP_GROUPS,
  type HelpGroup,
  findHelpArticle,
  helpArticlePath,
  searchHelpArticles,
} from "../content/helpCatalog";

const QUICK_START_SLUGS = ["web-scan", "albums", "vault-reports", "dealer-desk"] as const;

interface HelpCenterPageProps {
  shell?: "public" | "app";
}

export function HelpCenterPage({ shell = "public" }: HelpCenterPageProps) {
  const { slug } = useParams();
  const body = slug ? <HelpArticleView slug={slug} shell={shell} /> : <HelpHome />;
  if (shell === "app") return body;
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <PublicHeader />
      <main id="main-content" className="flex-1">
        {body}
      </main>
      <SiteFooter />
    </div>
  );
}

function HelpHome() {
  const [query, setQuery] = useState("");
  const [activeGroup, setActiveGroup] = useState<"ALL" | HelpGroup>("ALL");

  const searchMatches = useMemo(() => searchHelpArticles(query), [query]);
  const matches = useMemo(
    () => (activeGroup === "ALL" ? searchMatches : searchMatches.filter((a) => a.group === activeGroup)),
    [searchMatches, activeGroup],
  );
  const grouped = HELP_GROUPS.map((group) => ({
    group,
    articles: matches.filter((article) => article.group === group),
  })).filter((entry) => entry.articles.length > 0);

  const quickStarts = useMemo(
    () => QUICK_START_SLUGS.map((s) => findHelpArticle(s)).filter((a): a is NonNullable<typeof a> => Boolean(a)),
    [],
  );

  function onSubmit(event: FormEvent) {
    event.preventDefault();
  }

  const showQuickStart = !query.trim() && activeGroup === "ALL";

  return (
    <div className="max-w-5xl mx-auto px-4 md:px-8 py-10 space-y-8">
      <div className="space-y-2">
        <h1 className="text-3xl md:text-4xl font-bold tracking-tight text-slate-50 flex items-center gap-2.5">
          <BookOpen className="h-8 w-8 text-amber-400" /> Help
        </h1>
        <p className="text-slate-300 max-w-2xl">
          Clear, up-to-date guides for scanning, vault reports, albums, grading submissions, emergency access, and
          dealer tools.
        </p>
      </div>

      <form onSubmit={onSubmit} className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <label htmlFor="help-search" className="block text-sm font-medium text-slate-200">
            Search help
          </label>
          <span className="text-xs text-slate-400 tabular-nums">
            {matches.length} of {HELP_ARTICLES.length} guides
          </span>
        </div>
        <div className="relative">
          <Search className="h-4 w-4 text-slate-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            id="help-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Try import, scan, consignor, resale, or billing"
            className="w-full rounded-xl border border-slate-700 bg-slate-900 pl-10 pr-16 py-3 text-slate-100 placeholder:text-slate-500 focus:border-amber-500/50 focus:outline-none"
          />
          {query.trim() && (
            <button
              type="button"
              onClick={() => setQuery("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-700"
            >
              <X className="h-3 w-3" /> Clear
            </button>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Help topic groups">
          {(["ALL", ...HELP_GROUPS] as Array<"ALL" | HelpGroup>).map((group) => (
            <button
              key={group}
              type="button"
              role="tab"
              aria-selected={activeGroup === group}
              onClick={() => setActiveGroup(group)}
              className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
                activeGroup === group
                  ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                  : "bg-slate-900 text-slate-400 border-slate-800 hover:text-slate-200"
              }`}
            >
              {group === "ALL" ? "All" : group}
            </button>
          ))}
        </div>
      </form>

      {showQuickStart && (
        <section className="space-y-3" aria-label="Popular guides">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400 flex items-center gap-1.5">
            <Compass className="h-4 w-4 text-amber-400" /> Quick Start
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {quickStarts.map((article) => (
              <Link
                key={article.slug}
                to={helpArticlePath(article.slug)}
                className="rounded-2xl border border-amber-500/25 bg-amber-500/5 p-3.5 hover:border-amber-400/50 transition-colors flex flex-col justify-between gap-2"
              >
                <div>
                  <span className="font-semibold text-sm text-amber-200 block">{article.title}</span>
                  <span className="mt-1 text-xs text-slate-400 line-clamp-2 block">{article.summary}</span>
                </div>
                <span className="text-[11px] font-medium text-amber-300 inline-flex items-center gap-1">
                  Read guide <ArrowRight className="h-3 w-3" />
                </span>
              </Link>
            ))}
          </div>
        </section>
      )}

      {matches.length === 0 ? (
        <p className="mt-8 text-slate-300 rounded-2xl border border-dashed border-slate-800 p-6 text-center" role="status">
          Nothing matched. Try another word, or clear the search to see every guide.
        </p>
      ) : (
        <div className="space-y-10">
          {grouped.map(({ group, articles }) => (
            <section key={group} aria-labelledby={`help-group-${group}`}>
              <h2 id={`help-group-${group}`} className="text-lg font-semibold text-amber-300">
                {group}
              </h2>
              <ul className="mt-3 grid gap-3 sm:grid-cols-2">
                {articles.map((article) => (
                  <li key={article.slug}>
                    <Link
                      to={helpArticlePath(article.slug)}
                      className="block h-full rounded-2xl border border-slate-800 bg-slate-900/70 p-4 hover:border-amber-500/40 transition-colors space-y-2"
                    >
                      <span className="font-semibold text-slate-50 block">{article.title}</span>
                      <span className="block text-sm text-slate-400">{article.summary}</span>
                      {article.whereToFind && (
                        <span className="inline-flex px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-800 text-slate-300 border border-slate-700">
                          {article.whereToFind}
                        </span>
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      <p className="sr-only">{HELP_ARTICLES.length} guides</p>
    </div>
  );
}

function HelpArticleView({ slug, shell }: { slug: string; shell: "public" | "app" }) {
  const article = findHelpArticle(slug);
  if (!article) {
    return (
      <div className="max-w-3xl mx-auto px-4 md:px-8 py-16">
        <h1 className="text-3xl font-bold text-slate-50">Article not found</h1>
        <p className="mt-3 text-slate-300">That guide is not in the help center.</p>
        <Link to="/docs" className="mt-6 inline-block font-semibold text-amber-400 hover:text-amber-300">
          Back to help
        </Link>
      </div>
    );
  }

  const related = HELP_ARTICLES.filter((a) => a.group === article.group && a.slug !== article.slug).slice(0, 4);

  return (
    <article className="max-w-3xl mx-auto px-4 md:px-8 py-10 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <Link to="/docs" className="font-semibold text-amber-400 hover:text-amber-300">
            All help
          </Link>
          <span className="text-slate-600">/</span>
          <span className="px-2 py-0.5 rounded-full text-xs bg-slate-800 text-slate-300 border border-slate-700">
            {article.group}
          </span>
          {article.whereToFind && (
            <span className="px-2 py-0.5 rounded-full text-xs bg-amber-500/15 text-amber-200 border border-amber-500/30">
              {article.whereToFind}
            </span>
          )}
        </div>
        {shell === "app" && article.openPath && (
          <Link
            to={article.openPath}
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
          >
            Open in app <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>

      <div className="space-y-2">
        <h1 className="text-3xl md:text-4xl font-bold tracking-tight text-slate-50">{article.title}</h1>
        <p className="text-lg text-slate-300">{article.summary}</p>
      </div>

      <img src={article.image} alt={article.alt} className="w-full rounded-2xl border border-slate-800" />

      {article.headings.map((heading) => (
        <h2 key={heading} className="sr-only">
          {heading}
        </h2>
      ))}

      <ol className="space-y-3">
        {article.steps.map((step, idx) => (
          <li
            key={step}
            className="flex items-start gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5 text-slate-200"
          >
            <span className="shrink-0 h-6 w-6 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40 text-xs font-bold flex items-center justify-center mt-0.5">
              {idx + 1}
            </span>
            <span className="text-sm leading-relaxed">{step}</span>
          </li>
        ))}
      </ol>

      {article.tips && article.tips.length > 0 && (
        <div className="rounded-2xl border border-sky-500/30 bg-sky-500/10 p-4 space-y-2">
          <p className="text-sm font-semibold text-sky-200 flex items-center gap-1.5">
            <Lightbulb className="h-4 w-4 text-sky-300" /> Good to know
          </p>
          <ul className="space-y-1.5 text-sm text-sky-100/90 list-disc pl-5">
            {article.tips.map((tip) => (
              <li key={tip}>{tip}</li>
            ))}
          </ul>
        </div>
      )}

      {related.length > 0 && (
        <section className="pt-4 border-t border-slate-800 space-y-3">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Related guides</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {related.map((item) => (
              <Link
                key={item.slug}
                to={helpArticlePath(item.slug)}
                className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 hover:border-amber-500/40 transition-colors"
              >
                <span className="text-sm font-semibold text-slate-100 block">{item.title}</span>
                <span className="text-xs text-slate-400 block mt-0.5">{item.summary}</span>
              </Link>
            ))}
          </div>
        </section>
      )}
    </article>
  );
}
