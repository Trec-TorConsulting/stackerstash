/**
 * Require an external upload keystore for Android Release builds.
 * Fails the Gradle graph when RELEASE_STORE_* credentials are absent
 * instead of falling back to debug.keystore.
 */
const { withAppBuildGradle, createRunOncePlugin } = require('@expo/config-plugins');

const RELEASE_SIGNING_BLOCK = `
    signingConfigs {
        debug {
            storeFile file('debug.keystore')
            storePassword 'android'
            keyAlias 'androiddebugkey'
            keyPassword 'android'
        }
        release {
            def storeFileProp = findProperty('RELEASE_STORE_FILE') ?: System.getenv('RELEASE_STORE_FILE')
            def storePassProp = findProperty('RELEASE_STORE_PASSWORD') ?: System.getenv('RELEASE_STORE_PASSWORD')
            def keyAliasProp = findProperty('RELEASE_KEY_ALIAS') ?: System.getenv('RELEASE_KEY_ALIAS')
            def keyPassProp = findProperty('RELEASE_KEY_PASSWORD') ?: System.getenv('RELEASE_KEY_PASSWORD')
            if (storeFileProp && storePassProp && keyAliasProp && keyPassProp) {
                storeFile file(storeFileProp)
                storePassword storePassProp
                keyAlias keyAliasProp
                keyPassword keyPassProp
            }
        }
    }
`.trim();

const RELEASE_GUARD = `
            signingConfig signingConfigs.release
            gradle.taskGraph.whenReady { taskGraph ->
                if (taskGraph.allTasks.any { it.name.toLowerCase().contains('release') }) {
                    if (!signingConfigs.release.storeFile?.exists()) {
                        throw new GradleException('Release builds require RELEASE_STORE_FILE, RELEASE_STORE_PASSWORD, RELEASE_KEY_ALIAS, and RELEASE_KEY_PASSWORD.')
                    }
                }
            }
`.trim();

function withStackersReleaseSigning(config) {
  return withAppBuildGradle(config, (cfg) => {
    let contents = cfg.modResults.contents;

    if (!contents.includes('RELEASE_STORE_FILE')) {
      if (/signingConfigs\s*\{/.test(contents)) {
        contents = contents.replace(/signingConfigs\s*\{[\s\S]*?\n    \}/, RELEASE_SIGNING_BLOCK);
      } else if (/android\s*\{/.test(contents)) {
        contents = contents.replace(/android\s*\{/, `android {\n    ${RELEASE_SIGNING_BLOCK}`);
      }
    }

    if (!contents.includes('Release builds require RELEASE_STORE_FILE')) {
      if (/buildTypes\s*\{[\s\S]*?release\s*\{/.test(contents)) {
        contents = contents.replace(
          /(release\s*\{)/,
          `$1\n            ${RELEASE_GUARD.split('\n').join('\n            ')}`,
        );
      }
    }

    // Prefer release signingConfig over debug for the release build type.
    contents = contents.replace(
      /release\s*\{([\s\S]*?)signingConfig\s+signingConfigs\.debug/,
      (match) => match.replace('signingConfigs.debug', 'signingConfigs.release'),
    );

    cfg.modResults.contents = contents;
    return cfg;
  });
}

module.exports = createRunOncePlugin(
  withStackersReleaseSigning,
  'withStackersReleaseSigning',
  '1.0.0',
);
