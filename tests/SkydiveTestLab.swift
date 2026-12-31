// Skydive Test Lab: a small floating window used ONLY for live self-tests.
// It logs clicks, typing, Return and scrolling to a temporary file so a test can
// verify that real synthetic input reached a real app. It touches no user data.
//
// swiftc -O tests/SkydiveTestLab.swift -o bin/skydive-test-lab -framework AppKit

import AppKit
import Foundation

func logLine(_ text: String, to path: String) {
    let line = String(format: "%.3f ", Date().timeIntervalSince1970) + text + "\n"
    guard let data = line.data(using: .utf8) else { return }
    let url = URL(fileURLWithPath: path)
    if FileManager.default.fileExists(atPath: path) {
        if let handle = try? FileHandle(forWritingTo: url) {
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: data)
            try? handle.close()
        }
    } else {
        try? data.write(to: url)
    }
}

final class LabDelegate: NSObject, NSApplicationDelegate, NSTextFieldDelegate {
    var window: NSWindow!
    var textField: NSTextField!
    var clickButton: NSButton!
    var clickLabel: NSTextField!
    var scrollView: NSScrollView!
    var clickCount = 0
    var lastScrollY: CGFloat = -1
    let logPath = ProcessInfo.processInfo.environment["SKYDIVE_TEST_LOG"] ?? "/tmp/skydive-test-lab.log"

    func applicationDidFinishLaunching(_ notification: Notification) {
        try? "".write(toFile: logPath, atomically: true, encoding: .utf8)
        logLine("start", to: logPath)
        let frame = NSRect(x: 0, y: 0, width: 860, height: 620)
        window = NSWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "Skydive Test Lab"
        window.isReleasedWhenClosed = false
        window.level = .floating
        window.center()
        let content = NSView(frame: frame)
        content.wantsLayer = true
        content.layer?.backgroundColor = NSColor(calibratedRed: 0.055, green: 0.09, blue: 0.16, alpha: 1.0).cgColor
        window.contentView = content

        let title = NSTextField(labelWithString: "Skydive Test Lab")
        title.frame = NSRect(x: 40, y: 538, width: 780, height: 44)
        title.font = NSFont.systemFont(ofSize: 32, weight: .bold)
        title.textColor = .white
        content.addSubview(title)

        let subtitle = NSTextField(labelWithString: "Janela de teste. Pode clicar, digitar e rolar à vontade.")
        subtitle.frame = NSRect(x: 40, y: 506, width: 780, height: 26)
        subtitle.font = NSFont.systemFont(ofSize: 16, weight: .regular)
        subtitle.textColor = NSColor(calibratedWhite: 0.72, alpha: 1.0)
        content.addSubview(subtitle)

        let fieldLabel = NSTextField(labelWithString: "Campo de texto")
        fieldLabel.frame = NSRect(x: 40, y: 462, width: 450, height: 24)
        fieldLabel.font = NSFont.systemFont(ofSize: 17, weight: .semibold)
        fieldLabel.textColor = NSColor(calibratedWhite: 0.9, alpha: 1.0)
        content.addSubview(fieldLabel)

        textField = NSTextField(frame: NSRect(x: 40, y: 408, width: 500, height: 42))
        textField.placeholderString = "Digite algo aqui..."
        textField.font = NSFont.systemFont(ofSize: 20)
        textField.delegate = self
        textField.target = self
        textField.action = #selector(submitted(_:))
        content.addSubview(textField)

        clickLabel = NSTextField(labelWithString: "Cliques: 0")
        clickLabel.frame = NSRect(x: 580, y: 466, width: 240, height: 28)
        clickLabel.font = NSFont.systemFont(ofSize: 19, weight: .semibold)
        clickLabel.textColor = .white
        clickLabel.alignment = .center
        content.addSubview(clickLabel)

        clickButton = NSButton(frame: NSRect(x: 580, y: 392, width: 240, height: 68))
        clickButton.title = "Clique aqui"
        clickButton.isBordered = false
        clickButton.wantsLayer = true
        clickButton.layer?.backgroundColor = NSColor(calibratedRed: 1.0, green: 0.62, blue: 0.18, alpha: 1.0).cgColor
        clickButton.layer?.cornerRadius = 16
        clickButton.attributedTitle = NSAttributedString(string: "Clique aqui", attributes: [
            .font: NSFont.systemFont(ofSize: 23, weight: .bold),
            .foregroundColor: NSColor(calibratedWhite: 0.06, alpha: 1.0),
        ])
        clickButton.target = self
        clickButton.action = #selector(clicked(_:))
        content.addSubview(clickButton)

        let scrollLabel = NSTextField(labelWithString: "Área de rolagem")
        scrollLabel.frame = NSRect(x: 40, y: 364, width: 450, height: 24)
        scrollLabel.font = NSFont.systemFont(ofSize: 17, weight: .semibold)
        scrollLabel.textColor = NSColor(calibratedWhite: 0.9, alpha: 1.0)
        content.addSubview(scrollLabel)

        scrollView = NSScrollView(frame: NSRect(x: 40, y: 50, width: 780, height: 302))
        scrollView.borderType = .bezelBorder
        scrollView.hasVerticalScroller = true
        scrollView.autohidesScrollers = false
        scrollView.contentView.postsBoundsChangedNotifications = true
        let textView = NSTextView(frame: NSRect(x: 0, y: 0, width: 760, height: 300))
        textView.isEditable = false
        textView.isSelectable = false
        textView.font = NSFont.systemFont(ofSize: 18)
        textView.textColor = NSColor(calibratedWhite: 0.08, alpha: 1.0)
        textView.backgroundColor = NSColor(calibratedWhite: 0.97, alpha: 1.0)
        textView.textContainerInset = NSSize(width: 8, height: 10)
        textView.isVerticallyResizable = true
        textView.autoresizingMask = [.width]
        textView.textContainer?.widthTracksTextView = true
        let lines = ["Role para baixo para ver as linhas seguintes."] + (1...45).map { String(format: "Linha %02d — conteúdo de teste para rolar a página.", $0) }
        textView.string = lines.joined(separator: "\n")
        if let layout = textView.layoutManager, let container = textView.textContainer {
            layout.ensureLayout(for: container)
            let used = layout.usedRect(for: container)
            textView.frame = NSRect(x: 0, y: 0, width: 760, height: max(300, used.height + 24))
        }
        scrollView.documentView = textView
        content.addSubview(scrollView)
        NotificationCenter.default.addObserver(self, selector: #selector(scrolled(_:)), name: NSView.boundsDidChangeNotification, object: scrollView.contentView)
        NotificationCenter.default.addObserver(self, selector: #selector(selectionChanged(_:)), name: NSTextView.didChangeSelectionNotification, object: nil)

        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appItem.submenu = appMenu
        appMenu.addItem(withTitle: "Sair", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let editItem = NSMenuItem()
        mainMenu.addItem(editItem)
        let editMenu = NSMenu(title: "Editar")
        editItem.submenu = editMenu
        editMenu.addItem(withTitle: "Selecionar tudo", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenu.addItem(withTitle: "Copiar", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Colar", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        NSApp.mainMenu = mainMenu

        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        window.makeFirstResponder(window)
        // Live self-tests can ask the lab to keep itself in front. The regular OpenBot window may
        // interrupt with a notification; without this the model would act on whatever app is front.
        if ProcessInfo.processInfo.environment["SKYDIVE_TEST_STAY_FRONT"] == "1" {
            Timer.scheduledTimer(withTimeInterval: 0.12, repeats: true) { _ in
                if NSWorkspace.shared.frontmostApplication?.processIdentifier != ProcessInfo.processInfo.processIdentifier {
                    NSApp.activate(ignoringOtherApps: true)
                    self.window.makeKeyAndOrderFront(nil)
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
            NSApp.activate(ignoringOtherApps: true)
            self.window.makeKeyAndOrderFront(nil)
            logLine("ready level=\(self.window.level.rawValue)", to: self.logPath)
        }
    }

    @objc func clicked(_ sender: Any?) {
        clickCount += 1
        clickLabel.stringValue = "Cliques: \(clickCount)"
        logLine("click \(clickCount)", to: logPath)
    }

    func controlTextDidChange(_ obj: Notification) {
        logLine("text=\(textField.stringValue)", to: logPath)
    }

    @objc func submitted(_ sender: Any?) {
        logLine("submit=\(textField.stringValue)", to: logPath)
    }

    @objc func scrolled(_ notification: Notification) {
        let y = scrollView.contentView.bounds.origin.y
        if abs(y - lastScrollY) >= 1.5 {
            lastScrollY = y
            logLine(String(format: "scroll y=%.1f", y), to: logPath)
        }
    }

    @objc func selectionChanged(_ notification: Notification) {
        guard let editor = notification.object as? NSTextView, (editor.delegate as AnyObject?) === textField else { return }
        let range = editor.selectedRange()
        if range.length > 0 {
            logLine("selection location=\(range.location) length=\(range.length) textlen=\(editor.string.utf16.count)", to: logPath)
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = LabDelegate()
app.delegate = delegate
app.run()
