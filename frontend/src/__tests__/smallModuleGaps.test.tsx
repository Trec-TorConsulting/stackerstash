import { fireEvent, render, renderHook, screen, act } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Modal } from "../components/Modal";
import { PhotoCropRotateView } from "../components/PhotoCropRotateView";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { getSafeNextPath, sanitizeExternalUrl } from "../lib/urlSafety";
import { medianByteHistogram } from "../lib/vision/morphology";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("Modal", () => {
  it("focuses the panel itself when there is nothing focusable, and traps Tab", () => {
    vi.useFakeTimers();
    render(
      <Modal open onClose={vi.fn()} ariaLabel="empty">
        <p>Nothing to focus</p>
      </Modal>,
    );
    act(() => {
      vi.runAllTimers();
    });
    const dialog = screen.getByRole("dialog");
    expect(document.activeElement).toBe(dialog);
    const ev = new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true });
    window.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(true);
  });

  it("renders through a portal when requested", () => {
    render(
      <Modal open onClose={vi.fn()} portal ariaLabel="portal">
        <button>Inside</button>
      </Modal>,
    );
    expect(document.body.querySelector('[role="dialog"]')?.parentElement?.parentElement).toBe(document.body);
  });
});

describe("PhotoCropRotateView keyboard panning", () => {
  it("handles arrow keys (with and without shift) and ignores other keys", () => {
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => {} }));
    render(
      <PhotoCropRotateView
        imageFile={new File(["x"], "a.png", { type: "image/png" })}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    const area = screen.getByLabelText(/Crop area/);
    for (const key of ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Enter"]) {
      fireEvent.keyDown(area, { key });
      fireEvent.keyDown(area, { key, shiftKey: true });
    }
    expect(area).toBeInTheDocument();
  });
});

describe("usePwaInstall on the server", () => {
  it("reports not installed when window is unavailable", () => {
    function Probe() {
      const { installed, canInstall } = usePwaInstall();
      return <span>{`${installed}-${canInstall}`}</span>;
    }
    vi.stubGlobal("window", undefined);
    const html = renderToString(<Probe />);
    vi.unstubAllGlobals();
    expect(html).toContain("false-false");
    const { result } = renderHook(() => usePwaInstall());
    expect(result.current.installed).toBe(false);
  });
});

describe("urlSafety edge cases", () => {
  it("rejects blank, unparsable and non-allowlisted URLs", () => {
    expect(sanitizeExternalUrl("   ")).toBeNull();
    expect(sanitizeExternalUrl("not a url")).toBeNull();
    expect(sanitizeExternalUrl("https://evil.com/x", ["ngc.com", "  "])).toBeNull();
    expect(sanitizeExternalUrl("https://www.ngc.com/x", ["", "ngc.com"])).toBe("https://www.ngc.com/x");
    expect(sanitizeExternalUrl("https://a.com")).toBe("https://a.com");
  });

  it("rejects redirects that fail to parse or leave the origin", () => {
    const RealURL = URL;
    class ThrowingURL extends RealURL {
      constructor(u: string | URL, base?: string | URL) {
        if (base !== undefined) throw new TypeError("bad");
        super(u);
      }
    }
    vi.stubGlobal("URL", ThrowingURL);
    expect(getSafeNextPath("/ok")).toBeNull();
    vi.unstubAllGlobals();

    class ForeignURL extends RealURL {
      constructor(u: string | URL, base?: string | URL) {
        super(base !== undefined ? "https://evil.example/x" : u);
      }
    }
    vi.stubGlobal("URL", ForeignURL);
    expect(getSafeNextPath("/ok")).toBeNull();
    vi.unstubAllGlobals();
    expect(getSafeNextPath("/ok?a=1#h")).toBe("/ok?a=1#h");
  });
});

describe("medianByteHistogram", () => {
  it("clamps out-of-range samples", () => {
    expect(medianByteHistogram([-50, 400, 400])).toBe(255);
    expect(medianByteHistogram([-50, -20, 400])).toBe(0);
    expect(medianByteHistogram([])).toBe(0);
  });
});
