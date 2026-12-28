/**
 * Synchronizes iOS usage descriptions (Info.plist) and entitlements
 * (StackerStash.entitlements) for Stacker Stash native SDK capabilities:
 *   - Always writes Info.plist usage descriptions (mic, NFC, Bluetooth, motion)
 *   - Writes paid-team-only entitlements (Sign in with Apple, Associated Domains,
 *     NFC Tag Reading, App Groups) ONLY when STACKERS_PAID_APPLE_ENTITLEMENTS=1
 *     so local Xcode builds on a Personal Apple Development Team continue to sign.
 */
const {
  withInfoPlist,
  withEntitlementsPlist,
  createRunOncePlugin,
} = require('@expo/config-plugins');

const APP_GROUP_ID = 'group.com.stackerstash.mobile';
const ASSOCIATED_DOMAINS = [
  'applinks:stackerstash.com',
  'webcredentials:stackerstash.com',
];

const USAGE_DESCRIPTIONS = {
  NSMicrophoneUsageDescription:
    'Allow Stacker Stash to use the microphone for acoustic coin ping authenticity verification.',
  NFCReaderUsageDescription:
    'Allow Stacker Stash to read and write NFC tags on graded slabs, containers, and emergency packets.',
  NSBluetoothAlwaysUsageDescription:
    'Allow Stacker Stash to connect to Bluetooth pocket gram scales and portable thermal label printers.',
  NSMotionUsageDescription:
    'Allow Stacker Stash to use motion and magnetometer sensors for camera leveling and magnetic pre-screening.',
};

const PAID_ENTITLEMENTS = {
  'com.apple.developer.associated-domains': ASSOCIATED_DOMAINS,
  'com.apple.developer.applesignin': ['Default'],
  'com.apple.developer.nfc.readersession.formats': ['NDEF'],
  'com.apple.security.application-groups': [APP_GROUP_ID],
};

function withStackersIosCapabilities(config) {
  config = withInfoPlist(config, (cfg) => {
    for (const [key, value] of Object.entries(USAGE_DESCRIPTIONS)) {
      cfg.modResults[key] = value;
    }
    return cfg;
  });

  config = withEntitlementsPlist(config, (cfg) => {
    if (process.env.STACKERS_PAID_APPLE_ENTITLEMENTS === '1') {
      for (const [key, value] of Object.entries(PAID_ENTITLEMENTS)) {
        cfg.modResults[key] = value;
      }
    }
    return cfg;
  });

  return config;
}

module.exports = createRunOncePlugin(
  withStackersIosCapabilities,
  'withStackersIosCapabilities',
  '1.0.0',
);
module.exports.APP_GROUP_ID = APP_GROUP_ID;
module.exports.ASSOCIATED_DOMAINS = ASSOCIATED_DOMAINS;
module.exports.USAGE_DESCRIPTIONS = USAGE_DESCRIPTIONS;
module.exports.PAID_ENTITLEMENTS = PAID_ENTITLEMENTS;
