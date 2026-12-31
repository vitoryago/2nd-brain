import AppKit
import Foundation

let arguments = CommandLine.arguments
if arguments.contains("--selftest-wav") || arguments.contains("--selftest-mic") {
    SelfTest.run()
}

MainActor.assumeIsolated {
    let application = NSApplication.shared
    let appDelegate = AppDelegate()
    application.delegate = appDelegate
    application.setActivationPolicy(.accessory)
    application.run()
}
