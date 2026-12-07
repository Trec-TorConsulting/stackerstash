/**
 * Pins production API traffic for stackerstash.com to ISRG Root X1/X2
 * (cert-manager letsencrypt-prod in deploy/chart).
 */
const {
  withInfoPlist,
  withAndroidManifest,
  withDangerousMod,
  AndroidConfig,
  createRunOncePlugin,
} = require('@expo/config-plugins');
const fs = require('fs');
const path = require('path');

const ISRG_ROOT_X1 = 'C5+lpZ7tcVwmwQIMcRtPbsQtWLABXhQzejna0wHFr8M=';
const ISRG_ROOT_X2 = 'diGVwiVYbubAI3RW4hB9xU8e/CH2GnkuvVFZE8zmgzI=';

const NETWORK_SECURITY_CONFIG = `<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
  <base-config cleartextTrafficPermitted="false">
    <trust-anchors>
      <certificates src="system" />
    </trust-anchors>
  </base-config>
  <domain-config cleartextTrafficPermitted="false">
    <domain includeSubdomains="true">stackerstash.com</domain>
    <pin-set expiration="2028-12-31">
      <pin digest="SHA-256">${ISRG_ROOT_X1}</pin>
      <pin digest="SHA-256">${ISRG_ROOT_X2}</pin>
    </pin-set>
  </domain-config>
</network-security-config>
`;

function withIosPins(config) {
  return withInfoPlist(config, (cfg) => {
    const ats = cfg.modResults.NSAppTransportSecurity ?? {};
    delete ats.NSAllowsLocalNetworking;
    ats.NSAllowsArbitraryLoads = false;
    ats.NSPinnedDomains = {
      'stackerstash.com': {
        NSIncludesSubdomains: true,
        NSPinnedCAIdentities: [
          { 'SPKI-SHA256-BASE64': ISRG_ROOT_X1 },
          { 'SPKI-SHA256-BASE64': ISRG_ROOT_X2 },
        ],
      },
    };
    cfg.modResults.NSAppTransportSecurity = ats;
    return cfg;
  });
}

function withAndroidPins(config) {
  config = withAndroidManifest(config, (cfg) => {
    const app = AndroidConfig.Manifest.getMainApplicationOrThrow(cfg.modResults);
    app.$['android:networkSecurityConfig'] = '@xml/network_security_config';
    return cfg;
  });

  return withDangerousMod(config, [
    'android',
    async (cfg) => {
      const xmlDir = path.join(
        cfg.modRequest.platformProjectRoot,
        'app',
        'src',
        'main',
        'res',
        'xml',
      );
      fs.mkdirSync(xmlDir, { recursive: true });
      fs.writeFileSync(path.join(xmlDir, 'network_security_config.xml'), NETWORK_SECURITY_CONFIG);
      return cfg;
    },
  ]);
}

function withStackersTlsPinning(config) {
  config = withIosPins(config);
  config = withAndroidPins(config);
  return config;
}

module.exports = createRunOncePlugin(
  withStackersTlsPinning,
  'withStackersTlsPinning',
  '1.0.0',
);
module.exports.ISRG_ROOT_X1 = ISRG_ROOT_X1;
module.exports.ISRG_ROOT_X2 = ISRG_ROOT_X2;
