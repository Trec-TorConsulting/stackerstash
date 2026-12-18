import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SignedImage } from "../components/SignedImage";
import { buildSrcSet, isDataSaver, pickVariant, stableMediaKey, type PhotoVariants } from "../lib/responsiveImage";
import { isTransientUploadError, withUploadRetry } from "../lib/uploadRetry";

const variants: PhotoVariants = {
  "320": { url: "/media/s/1/aaaa/w320.webp", width: 320, height: 320, bytes: 9000 },
  "720": { url: "/media/s/1/aaaa/w720.webp", width: 720, height: 720, bytes: 40000 },
  "1080": { url: "/media/s/1/aaaa/w1080.webp", width: 1080, height: 1080, bytes: 90000 },
};

describe("responsive image helpers", () => {
  it("stableMediaKey strips the rotating signature", () => {
    const a = `/media/s/1700000000/${"a".repeat(32)}/workspaces/w/items/i/p-w320.webp`;
    const b = `/media/s/1700003600/${"b".repeat(32)}/workspaces/w/items/i/p-w320.webp`;
    expect(stableMediaKey(a)).toBe("/media/workspaces/w/items/i/p-w320.webp");
    expect(stableMediaKey(a)).toBe(stableMediaKey(b));
  });

  it("builds srcset and caps at 720 on data saver", () => {
    expect(buildSrcSet(variants, false)).toContain("1080w");
    const saver = buildSrcSet(variants, true)!;
    expect(saver).not.toContain("1080w");
    expect(saver).toContain("720w");
    expect(buildSrcSet(undefined, false)).toBeUndefined();
  });

  it("picks the smallest variant covering width x dpr", () => {
    expect(pickVariant(variants, 160, 2, false)?.width).toBe(320);
    expect(pickVariant(variants, 360, 2, false)?.width).toBe(720);
    expect(pickVariant(variants, 640, 2, false)?.width).toBe(1080);
    expect(pickVariant(variants, 640, 2, true)?.width).toBe(720);
  });

  it("detects data saver and slow connections", () => {
    expect(isDataSaver({ connection: { saveData: true } } as unknown as Navigator)).toBe(true);
    expect(isDataSaver({ connection: { effectiveType: "3g" } } as unknown as Navigator)).toBe(true);
    expect(isDataSaver({ connection: { effectiveType: "4g" } } as unknown as Navigator)).toBe(false);
    expect(isDataSaver({} as Navigator)).toBe(false);
  });
});

describe("SignedImage", () => {
  it("renders srcset, lazy loading and drops the blur placeholder after load", () => {
    render(
      <SignedImage
        src="/media/s/1/x/o.webp"
        variants={variants}
        placeholder="data:image/webp;base64,AAAA"
        sizes="50vw"
        alt="coin"
      />,
    );
    const img = screen.getByAltText("coin") as HTMLImageElement;
    expect(img.getAttribute("srcset")).toContain("320w");
    expect(img.getAttribute("loading")).toBe("lazy");
    expect(img.style.backgroundImage).toContain("data:image/webp");
    fireEvent.load(img);
    expect(img.style.backgroundImage).toBe("");
  });

  it("shows a fallback and refreshes the URL once on error", () => {
    const refresh = vi.fn();
    render(<SignedImage src="/media/s/1/x/err.webp" cacheKey="k-err" onRefreshUrl={refresh} alt="broken" />);
    fireEvent.error(screen.getByAltText("broken"));
    expect(refresh).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("img", { name: "broken" }).textContent).toContain("Image unavailable");
  });
});

describe("upload retry", () => {
  it("classifies transient errors", () => {
    expect(isTransientUploadError(new TypeError("Failed to fetch"))).toBe(true);
    expect(isTransientUploadError({ status: 503 })).toBe(true);
    expect(isTransientUploadError({ status: 429 })).toBe(true);
    expect(isTransientUploadError({ status: 400 })).toBe(false);
    expect(isTransientUploadError({ status: 413 })).toBe(false);
  });

  it("retries transient failures with backoff then succeeds", async () => {
    const sleeps: number[] = [];
    const attempt = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("net"))
      .mockRejectedValueOnce({ status: 502 })
      .mockResolvedValueOnce("ok");
    const out = await withUploadRetry(attempt, {
      sleep: async (ms) => void sleeps.push(ms),
      random: () => 0,
    });
    expect(out).toBe("ok");
    expect(attempt).toHaveBeenCalledTimes(3);
    expect(sleeps[1]).toBeGreaterThan(sleeps[0]);
  });

  it("does not retry permanent errors and gives up after max retries", async () => {
    const perm = vi.fn().mockRejectedValue({ status: 400 });
    await expect(withUploadRetry(perm, { sleep: async () => {} })).rejects.toEqual({ status: 400 });
    expect(perm).toHaveBeenCalledTimes(1);
    const flaky = vi.fn().mockRejectedValue(new TypeError("net"));
    await expect(withUploadRetry(flaky, { retries: 2, sleep: async () => {} })).rejects.toBeInstanceOf(TypeError);
    expect(flaky).toHaveBeenCalledTimes(3);
  });
});
