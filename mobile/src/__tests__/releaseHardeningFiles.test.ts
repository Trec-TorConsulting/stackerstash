import fs from 'fs';
import path from 'path';

const pluginTls = path.resolve(__dirname, '../../plugins/withStackersTlsPinning.js');
const pluginScreen = path.resolve(__dirname, '../../plugins/withStackersScreenSecurity.js');
const pluginSigning = path.resolve(__dirname, '../../plugins/withStackersReleaseSigning.js');
const appJsonPath = path.resolve(__dirname, '../../app.json');
const iosInfoPlist = path.resolve(__dirname, '../../ios/StackersStash/Info.plist');
const androidNetworkSecurity = path.resolve(
  __dirname,
  '../../android/app/src/main/res/xml/network_security_config.xml'
);
const androidManifest = path.resolve(__dirname, '../../android/app/src/main/AndroidManifest.xml');
const mainActivity = path.resolve(
  __dirname,
  '../../android/app/src/main/java/com/stackerstash/mobile/MainActivity.kt'
);

const { ISRG_ROOT_X1, ISRG_ROOT_X2 } = require('../../plugins/withStackersTlsPinning');

describe('release hardening config', () => {
  it('tracks TLS pinning, screen-security, and release-signing Expo plugins in app.json', () => {
    require('../../plugins/withStackersTlsPinning');
    require('../../plugins/withStackersScreenSecurity');
    require('../../plugins/withStackersReleaseSigning');

    const appJson = JSON.parse(fs.readFileSync(appJsonPath, 'utf8'));
    expect(appJson.expo.android.allowBackup).toBe(false);
    expect(appJson.expo.ios.config.usesNonExemptEncryption).toBe(false);
    expect(appJson.expo.ios.privacyManifests.NSPrivacyTracking).toBe(false);
    expect(appJson.expo.ios.privacyManifests.NSPrivacyCollectedDataTypes.length).toBeGreaterThan(0);
    expect(appJson.expo.plugins).toEqual(
      expect.arrayContaining([
        './plugins/withStackersTlsPinning',
        './plugins/withStackersScreenSecurity',
        './plugins/withStackersReleaseSigning',
      ])
    );

    const tlsSrc = fs.readFileSync(pluginTls, 'utf8');
    expect(tlsSrc).toContain('NSPinnedDomains');
    expect(tlsSrc).toContain(ISRG_ROOT_X1);
    expect(tlsSrc).toContain(ISRG_ROOT_X2);

    const screenSrc = fs.readFileSync(pluginScreen, 'utf8');
    expect(screenSrc).toContain('FLAG_SECURE');
    expect(screenSrc).toContain('SceneDelegate');
    expect(screenSrc).toContain('dwarf-with-dsym');

    const signingSrc = fs.readFileSync(pluginSigning, 'utf8');
    expect(signingSrc).toContain('RELEASE_STORE_FILE');
    expect(signingSrc).toContain('debug.keystore');
  });

  it('keeps generated native projects hardened when present', () => {
    if (!fs.existsSync(iosInfoPlist) || !fs.existsSync(androidNetworkSecurity)) {
      return;
    }
    const plist = fs.readFileSync(iosInfoPlist, 'utf8');
    expect(plist).toContain('NSPinnedDomains');
    expect(plist).toContain('stackerstash.com');
    expect(plist).toContain(ISRG_ROOT_X1);
    expect(plist).not.toContain('NSAllowsLocalNetworking');

    const nsc = fs.readFileSync(androidNetworkSecurity, 'utf8');
    expect(nsc).toContain('<pin-set');
    expect(nsc).toContain(ISRG_ROOT_X1);

    if (fs.existsSync(androidManifest)) {
      const manifest = fs.readFileSync(androidManifest, 'utf8');
      expect(manifest).toContain('android:allowBackup="false"');
      expect(manifest).toContain('android:networkSecurityConfig="@xml/network_security_config"');
    }
    if (fs.existsSync(mainActivity)) {
      expect(fs.readFileSync(mainActivity, 'utf8')).toContain('FLAG_SECURE');
    }
  });
});
