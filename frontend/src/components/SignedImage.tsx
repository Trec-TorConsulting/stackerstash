import { ImageOff } from "lucide-react";
import { useEffect, useState, type ImgHTMLAttributes } from "react";

const REFRESH_COOLDOWN_MS = 60_000;
const lastRefreshTimestamps = new Map<string, number>();

interface SignedImageProps extends Omit<ImgHTMLAttributes<HTMLImageElement>, "src"> {
  src?: string | null;
  cacheKey?: string;
  onRefreshUrl?: () => void;
  fallbackClassName?: string;
}

/**
 * Renders a signed media image with cooldown-bounded `onError` URL refresh
 * (max 1 refresh per 60s per `cacheKey`) and a graceful fallback if unavailable.
 */
export function SignedImage({
  src,
  cacheKey,
  onRefreshUrl,
  alt = "",
  className = "",
  fallbackClassName,
  onError,
  ...rest
}: SignedImageProps) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  if (!src || failed) {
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

  return (
    <img
      src={src}
      alt={alt}
      className={className}
      onError={(e) => {
        const key = cacheKey || src;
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
