/**
 * FLAG_SECURE (Android) + multitasking privacy blur curtain (iOS SceneDelegate).
 */
const {
  withMainActivity,
  withInfoPlist,
  IOSConfig,
  createRunOncePlugin,
} = require('@expo/config-plugins');

const SCENE_DELEGATE = `internal import Expo
import UIKit

@objc(SceneDelegate)
class SceneDelegate: ExpoAppSceneDelegate {
  private var privacyCurtainView: UIVisualEffectView?

  override func sceneWillResignActive(_ scene: UIScene) {
    super.sceneWillResignActive(scene)
    guard let windowScene = scene as? UIWindowScene,
          let window = windowScene.windows.first(where: { $0.isKeyWindow }) ?? windowScene.windows.first else {
      return
    }
    if privacyCurtainView == nil {
      let blur = UIVisualEffectView(effect: UIBlurEffect(style: .systemMaterialDark))
      blur.frame = window.bounds
      blur.autoresizingMask = [.flexibleWidth, .flexibleHeight]
      blur.tag = 99421
      window.addSubview(blur)
      privacyCurtainView = blur
    }
  }

  override func sceneDidBecomeActive(_ scene: UIScene) {
    super.sceneDidBecomeActive(scene)
    privacyCurtainView?.removeFromSuperview()
    privacyCurtainView = nil
  }
}
`;

function withAndroidFlagSecure(config) {
  return withMainActivity(config, (cfg) => {
    let src = cfg.modResults.contents;
    if (src.includes('FLAG_SECURE')) {
      return cfg;
    }
    if (!src.includes('android.view.WindowManager')) {
      src = src.replace(/(package .*\n)/, '$1\nimport android.view.WindowManager\n');
    }
    if (!/override fun onCreate\(/.test(src)) {
      return cfg;
    }
    src = src.replace(
      /override fun onCreate\(([^)]*)\) \{\n/,
      (match) =>
        `${match}    window.setFlags(\n` +
        `      WindowManager.LayoutParams.FLAG_SECURE,\n` +
        `      WindowManager.LayoutParams.FLAG_SECURE\n` +
        `    )\n`,
    );
    cfg.modResults.contents = src;
    return cfg;
  });
}

function withIosPrivacyCurtain(config) {
  config = withInfoPlist(config, (cfg) => {
    const manifest = cfg.modResults.UIApplicationSceneManifest ?? {
      UIApplicationSupportsMultipleScenes: false,
      UISceneConfigurations: {
        UIWindowSceneSessionRoleApplication: [
          {
            UISceneConfigurationName: 'Default Configuration',
            UISceneDelegateClassName: '$(PRODUCT_MODULE_NAME).SceneDelegate',
          },
        ],
      },
    };
    const configs =
      manifest.UISceneConfigurations?.UIWindowSceneSessionRoleApplication ?? [];
    if (configs[0]) {
      configs[0].UISceneDelegateClassName = '$(PRODUCT_MODULE_NAME).SceneDelegate';
    }
    cfg.modResults.UIApplicationSceneManifest = manifest;
    return cfg;
  });

  return IOSConfig.XcodeProjectFile.withBuildSourceFile(config, {
    filePath: 'SceneDelegate.swift',
    contents: SCENE_DELEGATE,
    overwrite: true,
  });
}

function withDwarfDsym(config) {
  return require('@expo/config-plugins').withXcodeProject(config, (cfg) => {
    const project = cfg.modResults;
    const configs = project.pbxXCBuildConfigurationSection();
    for (const key of Object.keys(configs)) {
      const entry = configs[key];
      if (typeof entry !== 'object' || !entry.buildSettings) continue;
      entry.buildSettings.DEBUG_INFORMATION_FORMAT = '"dwarf-with-dsym"';
    }
    return cfg;
  });
}

function withStackersScreenSecurity(config) {
  config = withAndroidFlagSecure(config);
  config = withIosPrivacyCurtain(config);
  config = withDwarfDsym(config);
  return config;
}

module.exports = createRunOncePlugin(
  withStackersScreenSecurity,
  'withStackersScreenSecurity',
  '1.0.0',
);
