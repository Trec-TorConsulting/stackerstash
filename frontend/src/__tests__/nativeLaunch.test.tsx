import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import os from "node:os";
import { GITHUB_MOBILE_URL } from "../data/marketingCatalog";
import { MarketingPage } from "../pages/MarketingPage";

describe("Native store launch, EAS profiles, well-known templates, and marketing CTAs", () => {
  it("validates mobile/eas.json profiles and mobile/README.md commands without secrets", () => {
    const repoRoot = path.resolve(__dirname, "../../..");
    const easJson = JSON.parse(fs.readFileSync(path.join(repoRoot, "mobile/eas.json"), "utf-8"));
    expect(easJson.build.development).toBeDefined();
    expect(easJson.build.preview).toBeDefined();
    expect(easJson.build.production).toBeDefined();

    const readme = fs.readFileSync(path.join(repoRoot, "mobile/README.md"), "utf-8");
    expect(readme).toContain("development");
    expect(readme).toContain("preview");
    expect(readme).toContain("production");
    expect(readme).toContain("eas build");
    expect(readme).toContain("eas submit");
    expect(readme.toLowerCase()).not.toContain("password=");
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
