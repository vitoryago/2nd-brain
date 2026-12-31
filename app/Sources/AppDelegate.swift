import AppKit
import Carbon.HIToolbox
import SwiftUI

final class SkydivePanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

private let skydiveHotKeyCallback: EventHandlerUPP = { _, event, userData in
    guard let event, let userData else { return noErr }
    var hotKeyID = EventHotKeyID()
    GetEventParameter(
        event,
        EventParamName(kEventParamDirectObject),
        EventParamType(typeEventHotKeyID),
        nil,
        MemoryLayout<EventHotKeyID>.size,
        nil,
        &hotKeyID
    )
    let delegate = Unmanaged<AppDelegate>.fromOpaque(userData).takeUnretainedValue()
    let kind = GetEventKind(event)
    DispatchQueue.main.async {
        if kind == UInt32(kEventHotKeyPressed) {
            delegate.hotKeyPressed()
        } else if kind == UInt32(kEventHotKeyReleased) {
            delegate.hotKeyReleased()
        }
    }
    return noErr
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, NSMenuDelegate {
    let model = AppModel()
    private var panel: SkydivePanel?
    private var statusItem: NSStatusItem?
    private var hotKeyRef: EventHotKeyRef?
    private var hotKeyHandlerRef: EventHandlerRef?
    private var menu: NSMenu?

    // MARK: lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        buildPanel()
        buildStatusItem()
        registerHotKey()
        showPanel(activate: true)
        model.start()
    }

    func applicationWillTerminate(_ notification: Notification) {
        model.speech.stop()
        model.supervisor.stopIfOwned()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    // MARK: panel

    private func buildPanel() {
        var root = RootView()
        root.onClose = { [weak self] in self?.hidePanel() }
        let hosting = NSHostingView(rootView: root.environmentObject(model))
        hosting.frame = NSRect(x: 0, y: 0, width: 432, height: 700)
        let panel = SkydivePanel(
            contentRect: hosting.frame,
            styleMask: [.borderless, .resizable, .nonactivatingPanel, .fullSizeContentView],
            backing: .buffered,
            defer: false
        )
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .floating
        panel.hidesOnDeactivate = false
        panel.isMovableByWindowBackground = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panel.minSize = NSSize(width: 380, height: 560)
        panel.title = "Skydive"
        panel.isReleasedWhenClosed = false
        panel.contentView = hosting
        panel.delegate = self
        panel.animationBehavior = .utilityWindow

        // Top-right corner on first launch; afterwards macOS remembers where it was.
        let saved = panel.frame
        if saved.origin == .zero || !NSScreen.screens.contains(where: { $0.visibleFrame.intersects(saved) }) {
            positionTopRight(panel)
        }
        self.panel = panel
    }

    private func positionTopRight(_ panel: NSPanel) {
        guard let screen = NSScreen.main ?? NSScreen.screens.first else { return }
        let visible = screen.visibleFrame
        let size = panel.frame.size
        let origin = NSPoint(x: visible.maxX - size.width - 22, y: visible.maxY - size.height - 16)
        panel.setFrameOrigin(origin)
    }

    private func showPanel(activate: Bool) {
        guard let panel else { return }
        if activate { NSApp.activate(ignoringOtherApps: true) }
        panel.orderFrontRegardless()
        panel.makeKey()
        model.panelVisibilityChanged(true)
    }

    private func hidePanel() {
        panel?.orderOut(nil)
        model.panelVisibilityChanged(false)
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        hidePanel()
        return false
    }

    func windowWillClose(_ notification: Notification) {
        model.panelVisibilityChanged(false)
    }

    // MARK: status item

    private func buildStatusItem() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        if let button = item.button {
            let image = NSImage(systemSymbolName: "wind", accessibilityDescription: "Skydive")
            image?.isTemplate = true
            button.image = image
            button.toolTip = "Skydive: fale e eu ajo"
        }
        let menu = NSMenu()
        menu.delegate = self
        item.menu = menu
        self.menu = menu
        self.statusItem = item
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let open = NSMenuItem(title: "Abrir Skydive", action: #selector(menuOpen), keyEquivalent: "")
        open.target = self
        menu.addItem(open)

        let listen = NSMenuItem(title: "Ouvir sempre", action: #selector(menuToggleListen), keyEquivalent: "")
        listen.target = self
        listen.state = model.autoListen ? .on : .off
        menu.addItem(listen)

        let voice = NSMenuItem(title: "Falar respostas", action: #selector(menuToggleVoice), keyEquivalent: "")
        voice.target = self
        voice.state = model.voiceReplies ? .on : .off
        menu.addItem(voice)

        menu.addItem(.separator())
        let hint = NSMenuItem(title: "Segure ⌥⌘Espaço para falar", action: nil, keyEquivalent: "")
        hint.isEnabled = false
        menu.addItem(hint)
        menu.addItem(.separator())

        let quit = NSMenuItem(title: "Sair do Skydive", action: #selector(menuQuit), keyEquivalent: "")
        quit.target = self
        menu.addItem(quit)
    }

    @objc private func menuOpen() { showPanel(activate: true) }
    @objc private func menuToggleListen() { model.autoListen.toggle() }
    @objc private func menuToggleVoice() { model.voiceReplies.toggle() }
    @objc private func menuQuit() { NSApp.terminate(nil) }

    // MARK: global push-to-talk hotkey

    private func registerHotKey() {
        var eventTypes = [
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased)),
        ]
        let userData = Unmanaged.passUnretained(self).toOpaque()
        InstallEventHandler(GetApplicationEventTarget(), skydiveHotKeyCallback, eventTypes.count, &eventTypes, userData, &hotKeyHandlerRef)
        let hotKeyID = EventHotKeyID(signature: OSType(0x534B5953), id: 1) // 'SKYS'
        RegisterEventHotKey(UInt32(kVK_Space), UInt32(cmdKey | optionKey), hotKeyID, GetApplicationEventTarget(), 0, &hotKeyRef)
    }

    func hotKeyPressed() {
        model.pressTalk()
    }

    func hotKeyReleased() {
        model.releaseTalk()
    }
}
