import { ImageOff } from "lucide-react";
import { useEffect, useState, type CSSProperties, type ImgHTMLAttributes } from "react";
import { buildSrcSet, pickVariant, type PhotoVariants } from "../lib/responsiveImage";

const REFRESH_COOLDOWN_MS = 60_000;
const lastRefreshTimestamps = new Map<string, number>();

interface SignedImageProps extends Omit<ImgHTMLAttributes<HTMLImageElement>, "src"> {
  src?: string | null;
  cacheKey?: string;
  onRefreshUrl?: () => void;
  fallbackClassName?: string;
  /** Responsive WebP variants (320/720/1080); enables `srcset` and picks the best `src`. */
  variants?: PhotoVariants | null;
  /** Tiny WebP data URI shown (blurred) until the real image has loaded. */
  placeholder?: string | null;
  /** Rendered CSS width hint used to choose the fallback `src` variant. */
  displayWidth?: number;
}

/**
 * Renders a signed media image with cooldown-bounded `onError` URL refresh
 * (max 1 refresh per 60s per `cacheKey`), responsive `srcset`, a blur-up placeholder, and a
 * graceful fallback if unavailable.
 */
export function SignedImage({
  src,
  cacheKey,
  onRefreshUrl,
  alt = "",
  className = "",
  fallbackClassName,
  onError,
  onLoad,
  variants,
  placeholder,
  displayWidth,
  sizes,
  style,
  ...rest
}: SignedImageProps) {
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    setFailed(false);
    setLoaded(false);
  }, [src]);

  const variantSrc = displayWidth ? pickVariant(variants, displayWidth)?.url : undefined;
  const effectiveSrc = variantSrc || src;
  const srcSet = buildSrcSet(variants);

  if (!effectiveSrc || failed) {
    return (
      <div
        role="img"
        aria-label={alt || "Image unavailable"}
        className={
          fallbackClassName ||
          `flex flex-col items-center justify-center bg-slate-900/80 text-slate-500 text-xs ${className}`
        }
      >
        <ImageOff className="h-5 w-5 mb-1 opacity-60" />
        <span className="text-[11px]">Image unavailable</span>
      </div>
    );
  }

  const blurStyle: CSSProperties | undefined =
    placeholder && !loaded
      ? {
          backgroundImage: `url("${placeholder}")`,
          backgroundSize: "contain",
          backgroundPosition: "center",
          backgroundRepeat: "no-repeat",
        }
      : undefined;

  return (
    <img
      src={effectiveSrc}
      srcSet={srcSet}
      sizes={srcSet ? sizes : undefined}
      alt={alt}
      loading="lazy"
      decoding="async"
      className={className}
      style={blurStyle ? { ...blurStyle, ...style } : style}
      onLoad={(e) => {
        setLoaded(true);
        onLoad?.(e);
      }}
      onError={(e) => {
        const key = cacheKey || effectiveSrc;
        const now = Date.now();
        const last = lastRefreshTimestamps.get(key) ?? 0;
        if (onRefreshUrl && now - last >= REFRESH_COOLDOWN_MS) {
          lastRefreshTimestamps.set(key, now);
          onRefreshUrl();
        }
        setFailed(true);
        onError?.(e);
      }}
      {...rest}
    />
  );
}
