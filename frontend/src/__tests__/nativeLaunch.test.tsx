import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import os from "node:os";
import { GITHUB_MOBILE_URL } from "../data/marketingCatalog";
import { MarketingPage } from "../pages/MarketingPage";

describe("Native store launch, local builds, well-known templates, and marketing CTAs", () => {
  it("validates local iOS install docs and absence of EAS config", () => {
    const repoRoot = path.resolve(__dirname, "../../..");
    expect(fs.existsSync(path.join(repoRoot, "mobile/eas.json"))).toBe(false);

    const readme = fs.readFileSync(path.join(repoRoot, "mobile/README.md"), "utf-8");
    expect(readme).toContain("make ios-install");
    expect(readme).toContain("npx expo run:ios --device");
    expect(readme.toLowerCase()).not.toContain("eas build");
    expect(readme.toLowerCase()).not.toContain("eas submit");
    expect(readme.toLowerCase()).not.toContain("password=");

    const makefile = fs.readFileSync(path.join(repoRoot, "Makefile"), "utf-8");
    expect(makefile).toContain("ios-install");
    expect(makefile).not.toContain("eas-cli");
  });

  it("renders well-known JSON files when env vars are set and omits them when empty", () => {
    const frontendRoot = path.resolve(__dirname, "../..");
    const tplDir = path.join(frontendRoot, "public/.well-known");
    const aasaTpl = fs.readFileSync(
      path.join(tplDir, "apple-app-site-association.template.json"),
      "utf-8",
    );
    const assetTpl = fs.readFileSync(
      path.join(tplDir, "assetlinks.json.template.json"),
      "utf-8",
    );

    const renderedAasa = JSON.parse(aasaTpl.replaceAll("${APPLE_TEAM_ID}", "TEAM123456"));
    expect(renderedAasa.applinks.details[0].appID).toBe("TEAM123456.com.stackerstash.mobile");
    const renderedAsset = JSON.parse(assetTpl.replaceAll("${ANDROID_CERT_SHA256}", "AA:BB:CC"));
    expect(renderedAsset[0].target.sha256_cert_fingerprints).toEqual(["AA:BB:CC"]);

    // Verify entrypoint script does NOT produce files when env vars are empty
    const tmpOut = fs.mkdtempSync(path.join(os.tmpdir(), "wk-test-"));
    const scriptPath = path.join(frontendRoot, "docker-entrypoint.d/40-well-known.sh");
    execFileSync("sh", [scriptPath], {
      env: { ...process.env, WELL_KNOWN_OUT_DIR: tmpOut, APPLE_TEAM_ID: "", ANDROID_CERT_SHA256: "" },
    });
    expect(fs.existsSync(path.join(tmpOut, "apple-app-site-association"))).toBe(false);
    expect(fs.existsSync(path.join(tmpOut, "assetlinks.json"))).toBe(false);
    fs.rmSync(tmpOut, { recursive: true, force: true });
  });

  it("does not use GITHUB_MOBILE_URL as the Android primary action when PLAY_STORE_URL is empty", () => {
    render(
      <MemoryRouter>
        <MarketingPage />
      </MemoryRouter>,
    );

    const androidCard = screen.getByTestId("native-platform-android");
    const link = androidCard.querySelector("a");
    expect(link).not.toBeNull();
    expect(link?.getAttribute("href")).not.toBe(GITHUB_MOBILE_URL);
    expect(link?.getAttribute("href")).toMatch(/^\/docs|^\/register|^\/$/);
  });
});
