import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, KeyRound, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../ConfirmDialog";
import { useToast } from "../ToastProvider";
import { api, type CredentialStatus, type WorkspaceSettings } from "../../lib/api";

const PROVIDER_GROUPS: { title: string; subtitle: string; providers: string[] }[] = [
  {
    title: "AI Vision & Search Grounding",
    subtitle:
      "Powers photo identification, raw grade estimation, and live web-grounded appraisals. Free cloud backups and local OCR run automatically if Gemini hits quota.",
    providers: [
      "GEMINI",
      "OPENAI_API_KEY",
      "ANTHROPIC_API_KEY",
      "GROQ_API_KEY",
      "OPENROUTER_API_KEY",
      "OLLAMA_URL",
      "OLLAMA_MODEL",
    ],
  },
  {
    title: "Price Guides & Certs",
    subtitle: "Enables verified third-party price guide lookups for slabbed and raw US coins.",
    providers: ["PCGS", "GREYSHEET_KEY", "GREYSHEET_TOKEN", "NUMISMEDIA_KEY"],
  },
  {
    title: "Marketplaces & Numismatic Catalogs",
    subtitle:
      "Fetches eBay realized/active comps and structured coin specifications (mintage, weight, diameter).",
    providers: ["EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "NUMISTA_KEY"],
  },
  {
    title: "Trading & Collectible Cards (Optional BYOK)",
    subtitle:
      "Pokémon TCG API and Scryfall work without keys; add optional keys for PriceCharting, PSA Certs, and higher Pokémon TCG quotas.",
    providers: [
      "PRICECHARTING_API_KEY",
      "PSA_API_TOKEN",
      "POKEMON_TCG_API_KEY",
      "TCGPLAYER_CLIENT_ID",
      "TCGPLAYER_CLIENT_SECRET",
      "COLLECTR_API_KEY",
    ],
  },
];

const PROVIDER_HINTS: Record<string, string> = {
  GEMINI: "Google AI Studio API key (cascades 2.5-flash -> 2.5-flash-lite on 429)",
  OPENAI_API_KEY: "OpenAI API key (gpt-4o-mini vision & text; used after Gemini)",
  ANTHROPIC_API_KEY: "Anthropic API key (Claude vision & text; used after OpenAI)",
  GROQ_API_KEY: "Free-tier Groq API key (console.groq.com — Llama vision & fast OCR text backup)",
  OPENROUTER_API_KEY:
    "OpenRouter API key (openrouter.ai — uses :free vision & text models as backup)",
  OLLAMA_URL: "https://ollama.yourdomain.com",
  OLLAMA_MODEL: "qwen2.5vl:7b",
  PCGS: "PCGS Public API bearer token",
  GREYSHEET_KEY: "Greysheet CDN API key",
  GREYSHEET_TOKEN: "Greysheet CDN bearer token",
  NUMISMEDIA_KEY: "NumisMedia FMV API key",
  EBAY_CLIENT_ID: "eBay Developer App Client ID (Sold or Browse Active Ask)",
  EBAY_CLIENT_SECRET: "eBay Developer App Client Secret",
  NUMISTA_KEY: "Numista v3 API key (en.numista.com/api)",
  PRICECHARTING_API_KEY:
    "PriceCharting API token (ungraded + PSA/BGS/CGC/SGC/TAG card prices)",
  TCGPLAYER_CLIENT_ID: "Optional TCGplayer OAuth2 Client ID (for existing keyholders)",
  TCGPLAYER_CLIENT_SECRET: "Optional TCGplayer OAuth2 Client Secret",
  COLLECTR_API_KEY: "Optional Collectr Partner API Key",
  PSA_API_TOKEN: "PSA Public API bearer token (cert metadata & pop report)",
  POKEMON_TCG_API_KEY: "Optional Pokémon TCG API key (pokemontcg.io — higher rate limit)",
};

const PROVIDER_LINKS: Record<string, { label: string; url: string }> = {
  GEMINI: { label: "Get key in Google AI Studio", url: "https://aistudio.google.com/apikey" },
  OPENAI_API_KEY: { label: "Get key on OpenAI Platform", url: "https://platform.openai.com/api-keys" },
  ANTHROPIC_API_KEY: {
    label: "Get key in Anthropic Console",
    url: "https://console.anthropic.com/settings/keys",
  },
  GROQ_API_KEY: { label: "Get key in Groq Console", url: "https://console.groq.com/keys" },
  OPENROUTER_API_KEY: { label: "Get key on OpenRouter", url: "https://openrouter.ai/keys" },
  OLLAMA_URL: { label: "Download Ollama", url: "https://ollama.com/download" },
  OLLAMA_MODEL: { label: "Browse Ollama models", url: "https://ollama.com/library" },
  PCGS: { label: "PCGS Public API docs", url: "https://www.pcgs.com/publicapi/documentation" },
  GREYSHEET_KEY: {
    label: "Get key in Greysheet CDN",
    url: "https://www.greysheet.com/cdni/apicredentials",
  },
  GREYSHEET_TOKEN: {
    label: "Get token in Greysheet CDN",
    url: "https://www.greysheet.com/cdni/apicredentials",
  },
  NUMISMEDIA_KEY: { label: "NumisMedia licensing", url: "https://www.numismedia.com/" },
  EBAY_CLIENT_ID: { label: "eBay Developer App Keys", url: "https://developer.ebay.com/my/keys" },
  EBAY_CLIENT_SECRET: {
    label: "eBay Developer App Keys",
    url: "https://developer.ebay.com/my/keys",
  },
  NUMISTA_KEY: { label: "Get key on Numista API", url: "https://en.numista.com/api/" },
  PRICECHARTING_API_KEY: {
    label: "PriceCharting API & token",
    url: "https://www.pricecharting.com/api-documentation",
  },
  TCGPLAYER_CLIENT_ID: {
    label: "TCGplayer Developer Portal",
    url: "https://docs.tcgplayer.com/docs",
  },
  TCGPLAYER_CLIENT_SECRET: {
    label: "TCGplayer Developer Portal",
    url: "https://docs.tcgplayer.com/docs",
  },
  COLLECTR_API_KEY: { label: "Collectr API Portal", url: "https://www.getcollectr.com/api" },
  PSA_API_TOKEN: { label: "Get token in PSA Public API", url: "https://www.psacard.com/publicapi" },
  POKEMON_TCG_API_KEY: { label: "Pokémon TCG Dev Portal", url: "https://dev.pokemontcg.io/" },
};

interface ByokCredentialsSectionProps {
  activeWorkspaceId?: string;
  workspaceSettings?: WorkspaceSettings;
  isOwner: boolean;
  isSharedActive: boolean;
  showOllama: boolean;
  onNotice: (msg: string) => void;
}

export function ByokCredentialsSection({
  activeWorkspaceId,
  workspaceSettings,
  isOwner,
  isSharedActive,
  showOllama,
  onNotice,
}: ByokCredentialsSectionProps) {
  const qc = useQueryClient();
  const toast = useToast();

  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [pendingDeleteCred, setPendingDeleteCred] = useState<CredentialStatus | null>(null);

  useEffect(() => {
    setDrafts({});
    setPendingDeleteCred(null);
  }, [activeWorkspaceId]);

  const credsQuery = useQuery({
    queryKey: ["credentials", activeWorkspaceId],
    queryFn: api.getCredentials,
    enabled: isOwner && !isSharedActive,
  });

  const saveMut = useMutation({
    mutationFn: ({ provider, value }: { provider: string; value: string }) =>
      api.upsertCredential(provider, value.trim()),
    onSuccess: (res) => {
      setDrafts((d) => ({ ...d, [res.provider]: "" }));
      const msg = `${res.label} saved securely.`;
      onNotice(msg);
      toast.success(msg);
      qc.invalidateQueries({ queryKey: ["credentials"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to save credential.");
    },
  });

  const deleteMut = useMutation({
    mutationFn: (provider: string) => api.deleteCredential(provider),
    onSuccess: () => {
      setPendingDeleteCred(null);
      onNotice("Credential removed.");
      toast.success("Credential removed.");
      qc.invalidateQueries({ queryKey: ["credentials"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to remove credential.");
    },
  });

  if (!isOwner || isSharedActive) {
    return null;
  }

  if (credsQuery.isLoading) {
    return (
      <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-400 flex items-center gap-2">
        <RefreshCw className="h-4 w-4 animate-spin text-amber-400" />
        <span>Loading BYOK credentials...</span>
      </div>
    );
  }

  if (credsQuery.isError) {
    return (
      <div className="p-4 rounded-2xl bg-slate-900 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-3">
        <span>{(credsQuery.error as Error | null)?.message || "Failed to load BYOK credentials."}</span>
        <button
          type="button"
          onClick={() => void credsQuery.refetch()}
          className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold shrink-0"
        >
          Retry
        </button>
      </div>
    );
  }

  const credentials = credsQuery.data ?? [];

  return (
    <>
      <div className="space-y-6">
        {PROVIDER_GROUPS.map((group) => {
          const groupCreds = credentials.filter((c) => {
            if (!group.providers.includes(c.provider)) return false;
            if (!showOllama && c.provider.startsWith("OLLAMA")) return false;
            return true;
          });
          if (groupCreds.length === 0) return null;
          return (
            <section key={group.title} className="space-y-3">
              <div>
                <h2 className="text-sm font-semibold uppercase tracking-wider text-amber-300">
                  {group.title}
                </h2>
                <p className="text-xs text-slate-400">{group.subtitle}</p>
              </div>
              {groupCreds.map((cred) => (
                <div
                  key={cred.provider}
                  className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 shrink-0">
                      <KeyRound className="h-4 w-4 text-amber-400" />
                      <label
                        htmlFor={`cred-${cred.provider}`}
                        className="font-medium text-sm text-slate-100"
                      >
                        {cred.label}
                      </label>
                    </div>
                    {cred.is_configured ? (
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          title={
                            cred.is_inherited
                              ? `Inherited from ${cred.inherited_from_workspace_name || "Default Vault"} (${cred.masked_hint})`
                              : `Configured (${cred.masked_hint})`
                          }
                          className={`text-xs font-mono px-2 py-0.5 rounded-full border max-w-[260px] truncate ${
                            cred.is_inherited
                              ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                              : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                          }`}
                        >
                          {cred.is_inherited
                            ? `Inherited from ${cred.inherited_from_workspace_name || "Default"} (${cred.masked_hint})`
                            : workspaceSettings && workspaceSettings.is_default === false
                              ? `Vault Override Configured (${cred.masked_hint})`
                              : `Configured (${cred.masked_hint})`}
                        </span>
                        {!cred.is_inherited && (
                          <button
                            type="button"
                            onClick={() => setPendingDeleteCred(cred)}
                            className="text-slate-500 hover:text-rose-400 shrink-0"
                            aria-label={`Remove ${cred.label}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    ) : (
                      <span className="text-xs text-slate-500">Not configured</span>
                    )}
                  </div>

                  {(PROVIDER_HINTS[cred.provider] || PROVIDER_LINKS[cred.provider]) && (
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="text-slate-400">{PROVIDER_HINTS[cred.provider]}</span>
                      {PROVIDER_LINKS[cred.provider] && (
                        <a
                          href={PROVIDER_LINKS[cred.provider].url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-amber-400 hover:text-amber-300 hover:underline shrink-0 font-medium"
                        >
                          {PROVIDER_LINKS[cred.provider].label}
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  )}

                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const trimmed = drafts[cred.provider]?.trim();
                      if (trimmed && !saveMut.isPending) {
                        saveMut.mutate({
                          provider: cred.provider,
                          value: trimmed,
                        });
                      }
                    }}
                    className="flex gap-2"
                  >
                    <input
                      id={`cred-${cred.provider}`}
                      name={`cred_${cred.provider}`}
                      type={cred.provider.startsWith("OLLAMA") ? "text" : "password"}
                      autoComplete="off"
                      value={drafts[cred.provider] || ""}
                      onChange={(e) =>
                        setDrafts({ ...drafts, [cred.provider]: e.target.value })
                      }
                      placeholder={PROVIDER_HINTS[cred.provider] || "Enter API key or token"}
                      className="flex-1 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                    />
                    <button
                      type="submit"
                      disabled={!drafts[cred.provider]?.trim() || saveMut.isPending}
                      className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm disabled:opacity-40"
                    >
                      Save
                    </button>
                  </form>
                </div>
              ))}
            </section>
          );
        })}
      </div>

      <ConfirmDialog
        open={pendingDeleteCred !== null}
        title="Remove API Key?"
        description={
          pendingDeleteCred
            ? `Remove the stored credential for ${pendingDeleteCred.label}? Integrations relying on this key will stop using it immediately.`
            : ""
        }
        confirmLabel="Remove Key"
        isPending={deleteMut.isPending}
        onCancel={() => setPendingDeleteCred(null)}
        onConfirm={() => {
          if (pendingDeleteCred) deleteMut.mutate(pendingDeleteCred.provider);
        }}
      />
    </>
  );
}
