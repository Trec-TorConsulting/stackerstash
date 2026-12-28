import Foundation
import AVFoundation
import Accelerate

struct AcousticPingResult {
  let sampleRate: Double
  let peakFrequencies: [[String: Double]]
  let peakRms: Double
  let durationMs: Double

  func toDictionary() -> [String: Any] {
    return [
      "sampleRate": sampleRate,
      "peakFrequencies": peakFrequencies,
      "peakRms": peakRms,
      "durationMs": durationMs,
    ]
  }
}

final class AcousticPingEngine {
  static func capturePing(durationMs: Double, minHz: Double, maxHz: Double, completion: @escaping (Result<AcousticPingResult, Error>) -> Void) {
    let clampedMs = max(500.0, min(5000.0, durationMs))
    let session = AVAudioSession.sharedInstance()

    let handlePermission: (Bool) -> Void = { granted in
      guard granted else {
        completion(.failure(NSError(
          domain: "StackersAcousticPing",
          code: 1,
          userInfo: [NSLocalizedDescriptionKey: "Microphone permission is required for acoustic coin ping tests."]
        )))
        return
      }

      do {
        try session.setCategory(.record, mode: .measurement, options: [])
        try session.setPreferredSampleRate(48000)
        try session.setActive(true)
      } catch {
        completion(.failure(error))
        return
      }

      let engine = AVAudioEngine()
      let input = engine.inputNode
      let format = input.outputFormat(forBus: 0)
      let sampleRate = format.sampleRate > 0 ? format.sampleRate : 48000
      let targetSamples = Int((clampedMs / 1000.0) * sampleRate)

      var collected: [Float] = []
      collected.reserveCapacity(targetSamples + 4096)
      let lock = NSLock()
      var finished = false

      let finishCapture: () -> Void = {
        lock.lock()
        if finished {
          lock.unlock()
          return
        }
        finished = true
        let snapshot = collected
        lock.unlock()

        input.removeTap(onBus: 0)
        engine.stop()
        try? session.setActive(false, options: [.notifyOthersOnDeactivation])

        let result = Self.analyze(samples: snapshot, sampleRate: sampleRate, minHz: minHz, maxHz: maxHz, durationMs: clampedMs)
        completion(.success(result))
      }

      input.installTap(onBus: 0, bufferSize: 2048, format: format) { buffer, _ in
        guard let channel = buffer.floatChannelData?[0] else { return }
        let frameCount = Int(buffer.frameLength)
        lock.lock()
        if !finished {
          let ptr = UnsafeBufferPointer(start: channel, count: frameCount)
          collected.append(contentsOf: ptr)
          if collected.count >= targetSamples {
            lock.unlock()
            DispatchQueue.global(qos: .userInitiated).async(execute: finishCapture)
            return
          }
        }
        lock.unlock()
      }

      do {
        engine.prepare()
        try engine.start()
      } catch {
        input.removeTap(onBus: 0)
        try? session.setActive(false, options: [.notifyOthersOnDeactivation])
        completion(.failure(error))
        return
      }

      DispatchQueue.global(qos: .userInitiated).asyncAfter(deadline: .now() + (clampedMs / 1000.0) + 0.15) {
        finishCapture()
      }
    }

    if #available(iOS 17.0, *) {
      AVAudioApplication.requestRecordPermission { granted in
        handlePermission(granted)
      }
    } else {
      session.requestRecordPermission { granted in
        handlePermission(granted)
      }
    }
  }

  private static func analyze(samples: [Float], sampleRate: Double, minHz: Double, maxHz: Double, durationMs: Double) -> AcousticPingResult {
    guard samples.count >= 256 else {
      return AcousticPingResult(sampleRate: sampleRate, peakFrequencies: [], peakRms: 0, durationMs: durationMs)
    }

    // Locate the loudest strike window (8192 samples ~= 170ms at 48kHz)
    let windowSize = min(8192, nextPow2Down(samples.count))
    guard windowSize >= 256 else {
      return AcousticPingResult(sampleRate: sampleRate, peakFrequencies: [], peakRms: 0, durationMs: durationMs)
    }

    var peakRms: Float = 0
    var peakIdx = 0
    let hop = max(256, windowSize / 8)
    var start = 0
    while start + windowSize <= samples.count {
      var rms: Float = 0
      samples.withUnsafeBufferPointer { buf in
        vDSP_rmsqv(buf.baseAddress! + start, 1, &rms, vDSP_Length(windowSize))
      }
      if rms > peakRms {
        peakRms = rms
        peakIdx = start
      }
      start += hop
    }

    let segment = Array(samples[peakIdx..<(peakIdx + windowSize)])
    let peaks = extractPeaksVDSP(segment: segment, sampleRate: sampleRate, minHz: minHz, maxHz: maxHz)
    return AcousticPingResult(
      sampleRate: sampleRate,
      peakFrequencies: peaks,
      peakRms: Double(peakRms),
      durationMs: durationMs
    )
  }

  private static func nextPow2Down(_ n: Int) -> Int {
    var p = 1
    while (p << 1) <= n { p <<= 1 }
    return p
  }

  private static func extractPeaksVDSP(segment: [Float], sampleRate: Double, minHz: Double, maxHz: Double) -> [[String: Double]] {
    let n = segment.count
    let log2n = vDSP_Length(log2(Double(n)))
    guard let fftSetup = vDSP_create_fftsetup(log2n, FFTRadix(kFFTRadix2)) else {
      return []
    }
    defer { vDSP_destroy_fftsetup(fftSetup) }

    var window = [Float](repeating: 0, count: n)
    vDSP_hann_window(&window, vDSP_Length(n), Int32(vDSP_HANN_NORM))

    var windowed = [Float](repeating: 0, count: n)
    vDSP_vmul(segment, 1, window, 1, &windowed, 1, vDSP_Length(n))

    let halfN = n / 2
    var realp = [Float](repeating: 0, count: halfN)
    var imagp = [Float](repeating: 0, count: halfN)
    var mags = [Float](repeating: 0, count: halfN)

    realp.withUnsafeMutableBufferPointer { realBuf in
      imagp.withUnsafeMutableBufferPointer { imagBuf in
        var splitComplex = DSPSplitComplex(realp: realBuf.baseAddress!, imagp: imagBuf.baseAddress!)
        windowed.withUnsafeBytes { rawBytes in
          let complexPtr = rawBytes.bindMemory(to: DSPComplex.self)
          vDSP_ctoz(complexPtr.baseAddress!, 2, &splitComplex, 1, vDSP_Length(halfN))
        }
        vDSP_fft_zrip(fftSetup, &splitComplex, 1, log2n, FFTDirection(FFT_FORWARD))
        vDSP_zvmags(&splitComplex, 1, &mags, 1, vDSP_Length(halfN))
      }
    }

    var scale = Float(1.0) / Float(n)
    vDSP_vsmul(mags, 1, &scale, &mags, 1, vDSP_Length(halfN))
    var sqrtMags = [Float](repeating: 0, count: halfN)
    var countInt32 = Int32(halfN)
    vvsqrtf(&sqrtMags, mags, &countInt32)

    let binHz = sampleRate / Double(n)
    var maxMag: Float = 0
    for i in 1..<(halfN - 1) {
      let hz = Double(i) * binHz
      if hz >= minHz && hz <= maxHz && sqrtMags[i] > maxMag {
        maxMag = sqrtMags[i]
      }
    }
    guard maxMag > 0 else { return [] }

    var peaks: [(hz: Double, magnitude: Double)] = []
    for i in 1..<(halfN - 1) {
      let hz = Double(i) * binHz
      if hz < minHz || hz > maxHz { continue }
      let m = sqrtMags[i]
      if m < maxMag * 0.15 { continue }
      if m >= sqrtMags[i - 1] && m >= sqrtMags[i + 1] {
        // Parabolic interpolation for sub-bin frequency accuracy
        let y0 = Double(sqrtMags[i - 1])
        let y1 = Double(m)
        let y2 = Double(sqrtMags[i + 1])
        let denom = (y0 - 2.0 * y1 + y2)
        let delta = abs(denom) > 1e-12 ? 0.5 * (y0 - y2) / denom : 0.0
        peaks.append((hz: (Double(i) + delta) * binHz, magnitude: y1))
      }
    }

    peaks.sort { $0.magnitude > $1.magnitude }
    let top = Array(peaks.prefix(5)).sorted { $0.hz < $1.hz }
    return top.map { ["hz": $0.hz, "magnitude": $0.magnitude] }
  }
}
