require 'json'

package = JSON.parse(File.read(File.join(__dir__, '..', 'package.json')))

Pod::Spec.new do |s|
  s.name           = 'StackersIosNative'
  s.version        = package['version']
  s.summary        = package['description']
  s.description    = package['description']
  s.license        = 'UNLICENSED'
  s.author         = 'Stacker Stash'
  s.homepage       = 'https://stackerstash.com'
  s.platforms      = { :ios => '17.0' }
  s.swift_version  = '5.9'
  s.source         = { :git => '' }
  s.static_framework = true

  s.dependency 'ExpoModulesCore'

  s.source_files = '*.swift'
  s.frameworks = [
    'AVFoundation',
    'Accelerate',
    'Vision',
    'CoreImage',
    'CoreNFC',
    'CryptoKit',
    'CoreBluetooth',
    'CoreSpotlight',
    'MobileCoreServices',
    'UniformTypeIdentifiers',
    'WidgetKit',
    'AppIntents',
  ]
end
