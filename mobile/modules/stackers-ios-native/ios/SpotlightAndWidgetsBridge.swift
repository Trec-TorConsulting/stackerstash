import Foundation
import CoreSpotlight
import MobileCoreServices
import UniformTypeIdentifiers
import WidgetKit

enum SpotlightAndWidgetsBridge {
  static let appGroupId = "group.com.stackerstash.mobile"
  static let snapshotKey = "stackerstash_widget_snapshot_v1"
  static let spotlightDomain = "com.stackerstash.mobile.vault"

  static func syncWidgetSnapshot(json: String) -> Bool {
    let defaults = UserDefaults(suiteName: appGroupId) ?? UserDefaults.standard
    defaults.set(json, forKey: snapshotKey)
    defaults.synchronize()
    WidgetCenter.shared.reloadAllTimelines()
    return true
  }

  static func clearWidgetSnapshot() -> Bool {
    let defaults = UserDefaults(suiteName: appGroupId) ?? UserDefaults.standard
    defaults.removeObject(forKey: snapshotKey)
    defaults.synchronize()
    WidgetCenter.shared.reloadAllTimelines()
    return true
  }

  static func indexSpotlightItems(items: [[String: String]], completion: @escaping (Result<Int, Error>) -> Void) {
    let searchable: [CSSearchableItem] = items.compactMap { row in
      guard let id = row["id"], !id.isEmpty, let title = row["title"], !title.isEmpty else {
        return nil
      }
      let attrs = CSSearchableItemAttributeSet(contentType: UTType.item)
      attrs.title = title
      if let subtitle = row["subtitle"], !subtitle.isEmpty {
        attrs.contentDescription = subtitle
      }
      if let keywords = row["keywords"], !keywords.isEmpty {
        attrs.keywords = keywords.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }
      }
      let deepLink = row["deepLink"] ?? "stackerstash://item/\(id)"
      attrs.identifier = deepLink
      return CSSearchableItem(
        uniqueIdentifier: deepLink,
        domainIdentifier: spotlightDomain,
        attributeSet: attrs
      )
    }

    guard !searchable.isEmpty else {
      completion(.success(0))
      return
    }

    CSSearchableIndex.default().indexSearchableItems(searchable) { error in
      if let error {
        completion(.failure(error))
      } else {
        completion(.success(searchable.count))
      }
    }
  }

  static func clearSpotlightIndex(completion: @escaping (Result<Bool, Error>) -> Void) {
    CSSearchableIndex.default().deleteSearchableItems(withDomainIdentifiers: [spotlightDomain]) { error in
      if let error {
        completion(.failure(error))
      } else {
        completion(.success(true))
      }
    }
  }
}
