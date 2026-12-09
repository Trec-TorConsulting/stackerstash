import { FormEvent, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { PublicHeader } from "../components/PublicHeader";
import { SiteFooter } from "../components/SiteFooter";
import {
  HELP_ARTICLES,
  HELP_GROUPS,
  findHelpArticle,
  helpArticlePath,
  searchHelpArticles,
} from "../content/helpCatalog";

interface HelpCenterPageProps {
  shell?: "public" | "app";
}

export function HelpCenterPage({ shell = "public" }: HelpCenterPageProps) {
  const { slug } = useParams();
  const body = slug ? <HelpArticleView slug={slug} /> : <HelpHome />;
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
  const matches = useMemo(() => searchHelpArticles(query), [query]);
  const grouped = HELP_GROUPS.map((group) => ({
    group,
    articles: matches.filter((article) => article.group === group),
  })).filter((entry) => entry.articles.length > 0);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
  }

  return (
    <div className="max-w-5xl mx-auto px-4 md:px-8 py-12">
      <h1 className="text-3xl md:text-4xl font-bold tracking-tight text-slate-50">Help</h1>
      <p className="mt-3 text-slate-300 max-w-2xl">
        Short guides for scanning, the vault, and the rest of Stacker Stash. Search by what you are trying to do.
      </p>
      <form onSubmit={onSubmit} className="mt-6">
        <label htmlFor="help-search" className="block text-sm font-medium text-slate-200">
          Search help
        </label>
        <input
          id="help-search"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Try import, scan, or billing"
          className="mt-2 w-full rounded-xl border border-slate-700 bg-slate-900 px-4 py-3 text-slate-100 placeholder:text-slate-500"
        />
      </form>
      {matches.length === 0 ? (
        <p className="mt-8 text-slate-300" role="status">
          Nothing matched. Try another word, or clear the search to see every guide.
        </p>
      ) : (
        <div className="mt-10 space-y-10">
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
                      className="block rounded-2xl border border-slate-800 bg-slate-900/70 p-4 hover:border-amber-500/40"
                    >
                      <span className="font-semibold text-slate-50">{article.title}</span>
                      <span className="mt-1 block text-sm text-slate-400">{article.summary}</span>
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

function HelpArticleView({ slug }: { slug: string }) {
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
  return (
    <article className="max-w-3xl mx-auto px-4 md:px-8 py-12">
      <Link to="/docs" className="text-sm font-semibold text-amber-400 hover:text-amber-300">
        All help
      </Link>
      <h1 className="mt-4 text-3xl md:text-4xl font-bold tracking-tight text-slate-50">{article.title}</h1>
      <p className="mt-3 text-lg text-slate-300">{article.summary}</p>
      <img src={article.image} alt={article.alt} className="mt-6 w-full rounded-2xl border border-slate-800" />
      {article.headings.map((heading) => (
        <h2 key={heading} className="sr-only">
          {heading}
        </h2>
      ))}
      <ol className="mt-6 list-decimal space-y-3 pl-5 text-slate-200">
        {article.steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
    </article>
  );
}
