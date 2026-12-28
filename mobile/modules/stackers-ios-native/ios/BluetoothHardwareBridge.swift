import Foundation
import CoreBluetooth

final class BluetoothHardwareBridge: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
  private var central: CBCentralManager?
  private var discovered: [UUID: CBPeripheral] = [:]
  private var discoveredMeta: [UUID: [String: Any]] = [:]
  private var pendingAction: (() -> Void)?

  private var scanCompletion: ((Result<[[String: Any]], Error>) -> Void)?
  private var scaleCompletion: ((Result<[String: Any], Error>) -> Void)?
  private var printCompletion: ((Result<[String: Any], Error>) -> Void)?

  private var activePeripheral: CBPeripheral?
  private var activeWritePayload: Data?
  private var scaleTimeoutWork: DispatchWorkItem?
  private var scanTimeoutWork: DispatchWorkItem?
  private var printTimeoutWork: DispatchWorkItem?

  // Standard Weight Scale Service (0x181D) and common BLE UART/thermal printer services
  private static let weightServiceUUIDs = [CBUUID(string: "181D"), CBUUID(string: "FFF0"), CBUUID(string: "FFE0")]
  private static let printerServiceUUIDs = [
    CBUUID(string: "18F0"),
    CBUUID(string: "E7810A71-73AE-499D-8C15-FAA9AEF0C3F2"),
    CBUUID(string: "49535343-FE7D-4AE5-8FA9-9FAFD205E455"),
    CBUUID(string: "FF00"),
  ]

  private func ensureCentral(_ action: @escaping () -> Void) {
    if let central {
      if central.state == .poweredOn {
        action()
      } else {
        pendingAction = action
      }
      return
    }
    pendingAction = action
    central = CBCentralManager(delegate: self, queue: .main)
  }

  func scan(kind: String, timeoutMs: Double, completion: @escaping (Result<[[String: Any]], Error>) -> Void) {
    let clamped = max(1000.0, min(10000.0, timeoutMs))
    ensureCentral { [weak self] in
      guard let self, let central = self.central else { return }
      self.discovered.removeAll()
      self.discoveredMeta.removeAll()
      self.scanCompletion = completion

      let services = kind == "scale" ? Self.weightServiceUUIDs : (kind == "printer" ? Self.printerServiceUUIDs : nil)
      central.scanForPeripherals(withServices: services, options: [CBCentralManagerScanOptionAllowDuplicatesKey: false])

      self.scanTimeoutWork?.cancel()
      let work = DispatchWorkItem { [weak self] in
        guard let self else { return }
        self.central?.stopScan()
        let list = Array(self.discoveredMeta.values)
        let cb = self.scanCompletion
        self.scanCompletion = nil
        cb?(.success(list))
      }
      self.scanTimeoutWork = work
      DispatchQueue.main.asyncAfter(deadline: .now() + (clamped / 1000.0), execute: work)
    }
  }

  func readScaleWeight(peripheralId: String, timeoutMs: Double, completion: @escaping (Result<[String: Any], Error>) -> Void) {
    guard let uuid = UUID(uuidString: peripheralId), let peripheral = discovered[uuid] else {
      completion(.failure(NSError(
        domain: "StackersBLE",
        code: 1,
        userInfo: [NSLocalizedDescriptionKey: "BLE scale not found. Scan for devices first."]
      )))
      return
    }
    ensureCentral { [weak self] in
      guard let self, let central = self.central else { return }
      self.scaleCompletion = completion
      self.activePeripheral = peripheral
      peripheral.delegate = self
      central.connect(peripheral, options: nil)

      self.scaleTimeoutWork?.cancel()
      let work = DispatchWorkItem { [weak self] in
        guard let self, let cb = self.scaleCompletion else { return }
        self.scaleCompletion = nil
        if let p = self.activePeripheral { self.central?.cancelPeripheralConnection(p) }
        cb(.failure(NSError(
          domain: "StackersBLE",
          code: 2,
          userInfo: [NSLocalizedDescriptionKey: "Timed out waiting for weight reading from BLE scale."]
        )))
      }
      self.scaleTimeoutWork = work
      DispatchQueue.main.asyncAfter(deadline: .now() + (max(2000.0, min(15000.0, timeoutMs)) / 1000.0), execute: work)
    }
  }

  func printThermalLabel(peripheralId: String, base64Payload: String, completion: @escaping (Result<[String: Any], Error>) -> Void) {
    guard let uuid = UUID(uuidString: peripheralId), let peripheral = discovered[uuid] else {
      completion(.failure(NSError(
        domain: "StackersBLE",
        code: 3,
        userInfo: [NSLocalizedDescriptionKey: "BLE printer not found. Scan for printers first."]
      )))
      return
    }
    guard let data = Data(base64Encoded: base64Payload), !data.isEmpty else {
      completion(.failure(NSError(
        domain: "StackersBLE",
        code: 4,
        userInfo: [NSLocalizedDescriptionKey: "Invalid thermal label payload."]
      )))
      return
    }
    ensureCentral { [weak self] in
      guard let self, let central = self.central else { return }
      self.printCompletion = completion
      self.activeWritePayload = data
      self.activePeripheral = peripheral
      peripheral.delegate = self
      central.connect(peripheral, options: nil)

      self.printTimeoutWork?.cancel()
      let work = DispatchWorkItem { [weak self] in
        guard let self, let cb = self.printCompletion else { return }
        self.printCompletion = nil
        self.activeWritePayload = nil
        if let p = self.activePeripheral { self.central?.cancelPeripheralConnection(p) }
        cb(.failure(NSError(
          domain: "StackersBLE",
          code: 5,
          userInfo: [NSLocalizedDescriptionKey: "Timed out sending thermal label over Bluetooth."]
        )))
      }
      self.printTimeoutWork = work
      DispatchQueue.main.asyncAfter(deadline: .now() + 12.0, execute: work)
    }
  }

  func centralManagerDidUpdateState(_ central: CBCentralManager) {
    switch central.state {
    case .poweredOn:
      let action = pendingAction
      pendingAction = nil
      action?()
    case .unauthorized, .poweredOff, .unsupported:
      let msg: String
      if central.state == .unauthorized {
        msg = "Bluetooth permission is required."
      } else if central.state == .poweredOff {
        msg = "Bluetooth is turned off."
      } else {
        msg = "Bluetooth LE is unsupported on this device."
      }
      let err = NSError(domain: "StackersBLE", code: 6, userInfo: [NSLocalizedDescriptionKey: msg])
      pendingAction = nil
      scanCompletion?(.failure(err)); scanCompletion = nil
      scaleCompletion?(.failure(err)); scaleCompletion = nil
      printCompletion?(.failure(err)); printCompletion = nil
    default:
      break
    }
  }

  func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral, advertisementData: [String: Any], rssi RSSI: NSNumber) {
    discovered[peripheral.identifier] = peripheral
    let name = (advertisementData[CBAdvertisementDataLocalNameKey] as? String) ?? peripheral.name ?? "BLE Device"
    discoveredMeta[peripheral.identifier] = [
      "id": peripheral.identifier.uuidString,
      "name": name,
      "rssi": RSSI.intValue,
    ]
  }

  func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
    peripheral.discoverServices(nil)
  }

  func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
    let err = error ?? NSError(domain: "StackersBLE", code: 7, userInfo: [NSLocalizedDescriptionKey: "Failed to connect to BLE device."])
    scaleTimeoutWork?.cancel()
    printTimeoutWork?.cancel()
    scaleCompletion?(.failure(err)); scaleCompletion = nil
    printCompletion?(.failure(err)); printCompletion = nil
  }

  func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
    guard error == nil, let services = peripheral.services else { return }
    for service in services {
      peripheral.discoverCharacteristics(nil, for: service)
    }
  }

  func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
    guard error == nil, let chars = service.characteristics else { return }
    if scaleCompletion != nil {
      for c in chars where c.properties.contains(.notify) || c.properties.contains(.indicate) || c.properties.contains(.read) {
        if c.properties.contains(.notify) || c.properties.contains(.indicate) {
          peripheral.setNotifyValue(true, for: c)
        }
        if c.properties.contains(.read) {
          peripheral.readValue(for: c)
        }
      }
    } else if let payload = activeWritePayload, let cb = printCompletion {
      if let target = chars.first(where: { $0.properties.contains(.writeWithoutResponse) || $0.properties.contains(.write) }) {
        let mtu = max(20, peripheral.maximumWriteValueLength(for: target.properties.contains(.writeWithoutResponse) ? .withoutResponse : .withResponse))
        let writeType: CBCharacteristicWriteType = target.properties.contains(.writeWithoutResponse) ? .withoutResponse : .withResponse
        var offset = 0
        while offset < payload.count {
          let end = min(payload.count, offset + mtu)
          let chunk = payload.subdata(in: offset..<end)
          peripheral.writeValue(chunk, for: target, type: writeType)
          offset = end
        }
        printTimeoutWork?.cancel()
        printCompletion = nil
        activeWritePayload = nil
        central?.cancelPeripheralConnection(peripheral)
        cb(.success(["ok": true, "bytesWritten": payload.count]))
      }
    }
  }

  func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
    guard let data = characteristic.value, !data.isEmpty, let cb = scaleCompletion else { return }
    scaleTimeoutWork?.cancel()
    scaleCompletion = nil
    central?.cancelPeripheralConnection(peripheral)
    let bytes = [UInt8](data).map { Int($0) }
    cb(.success(["rawBytes": bytes, "peripheralId": peripheral.identifier.uuidString]))
  }
}
