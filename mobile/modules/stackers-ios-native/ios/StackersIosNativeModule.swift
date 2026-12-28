import ExpoModulesCore

public class StackersIosNativeModule: Module {
  private let nfcBridge = NfcSessionBridge()
  private let bleBridge = BluetoothHardwareBridge()

  public func definition() -> ModuleDefinition {
    Name("StackersIosNative")

    // 1. Acoustic Coin Ping (AVAudioEngine + Accelerate/vDSP)
    AsyncFunction("captureAcousticPing") { (durationMs: Double, minHz: Double, maxHz: Double, promise: Promise) in
      AcousticPingEngine.capturePing(durationMs: durationMs, minHz: minHz, maxHz: maxHz) { result in
        switch result {
        case .success(let data):
          promise.resolve(data.toDictionary())
        case .failure(let error):
          promise.reject("ACOUSTIC_PING_ERROR", error.localizedDescription)
        }
      }
    }

    // 2. Apple Vision (OCR, Barcode, Rectangle, iOS 17+ Subject Lift)
    AsyncFunction("recognizeImageText") { (uri: String) -> [[String: Any]] in
      return try VisionProcessor.recognizeText(uri: uri)
    }

    AsyncFunction("detectImageBarcodes") { (uri: String) -> [[String: Any]] in
      return try VisionProcessor.detectBarcodes(uri: uri)
    }

    AsyncFunction("detectDocumentRectangle") { (uri: String) -> [String: Any]? in
      return try VisionProcessor.detectRectangle(uri: uri)
    }

    AsyncFunction("liftSubjectMask") { (uri: String) -> String in
      return try VisionProcessor.liftSubjectMask(uri: uri)
    }

    // 3. Core NFC
    Function("isNfcAvailable") { () -> Bool in
      return NfcSessionBridge.isAvailable()
    }

    AsyncFunction("readNfcTag") { (prompt: String, promise: Promise) in
      self.nfcBridge.readNdef(prompt: prompt) { result in
        switch result {
        case .success(let data):
          promise.resolve(data)
        case .failure(let error):
          promise.reject("NFC_READ_ERROR", error.localizedDescription)
        }
      }
    }

    AsyncFunction("writeNfcTagUrl") { (urlString: String, prompt: String, promise: Promise) in
      self.nfcBridge.writeNdefUrl(urlString: urlString, prompt: prompt) { result in
        switch result {
        case .success(let data):
          promise.resolve(data)
        case .failure(let error):
          promise.reject("NFC_WRITE_ERROR", error.localizedDescription)
        }
      }
    }

    // 4. CryptoKit AES-GCM (synchronous for TanStack Query persister)
    Function("aesGcmEncrypt") { (plainText: String, hexKey: String) -> String in
      return try CryptoBridge.encrypt(plainText: plainText, hexKey: hexKey)
    }

    Function("aesGcmDecrypt") { (payload: String, hexKey: String) -> String in
      return try CryptoBridge.decrypt(payload: payload, hexKey: hexKey)
    }

    // 5. Core Bluetooth (Scales & Thermal Label Printers)
    AsyncFunction("scanBleDevices") { (kind: String, timeoutMs: Double, promise: Promise) in
      self.bleBridge.scan(kind: kind, timeoutMs: timeoutMs) { result in
        switch result {
        case .success(let list):
          promise.resolve(list)
        case .failure(let error):
          promise.reject("BLE_SCAN_ERROR", error.localizedDescription)
        }
      }
    }

    AsyncFunction("readBleScaleWeight") { (peripheralId: String, timeoutMs: Double, promise: Promise) in
      self.bleBridge.readScaleWeight(peripheralId: peripheralId, timeoutMs: timeoutMs) { result in
        switch result {
        case .success(let data):
          promise.resolve(data)
        case .failure(let error):
          promise.reject("BLE_SCALE_ERROR", error.localizedDescription)
        }
      }
    }

    AsyncFunction("printBleThermalLabel") { (peripheralId: String, base64Payload: String, promise: Promise) in
      self.bleBridge.printThermalLabel(peripheralId: peripheralId, base64Payload: base64Payload) { result in
        switch result {
        case .success(let data):
          promise.resolve(data)
        case .failure(let error):
          promise.reject("BLE_PRINT_ERROR", error.localizedDescription)
        }
      }
    }

    // 6. WidgetKit Snapshot + CoreSpotlight
    Function("syncWidgetSnapshot") { (json: String) -> Bool in
      return SpotlightAndWidgetsBridge.syncWidgetSnapshot(json: json)
    }

    Function("clearWidgetSnapshot") { () -> Bool in
      return SpotlightAndWidgetsBridge.clearWidgetSnapshot()
    }

    AsyncFunction("indexSpotlightItems") { (items: [[String: String]], promise: Promise) in
      SpotlightAndWidgetsBridge.indexSpotlightItems(items: items) { result in
        switch result {
        case .success(let count):
          promise.resolve(count)
        case .failure(let error):
          promise.reject("SPOTLIGHT_INDEX_ERROR", error.localizedDescription)
        }
      }
    }

    AsyncFunction("clearSpotlightIndex") { (promise: Promise) in
      SpotlightAndWidgetsBridge.clearSpotlightIndex { result in
        switch result {
        case .success(let ok):
          promise.resolve(ok)
        case .failure(let error):
          promise.reject("SPOTLIGHT_CLEAR_ERROR", error.localizedDescription)
        }
      }
    }
  }
}
