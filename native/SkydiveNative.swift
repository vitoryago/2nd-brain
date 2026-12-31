// Skydive Native: tiny macOS hands for the Skydive core.
// Reads one JSON batch from stdin and posts mouse/keyboard events with CoreGraphics.
// Built with: swiftc -O native/SkydiveNative.swift -o bin/skydive-native

import AppKit
import ApplicationServices
import CoreGraphics
import Foundation
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

// Fresh per action: reusing one private source made a synthetic unicode "type" right after
// a select-all from the same source fail to replace the selection in text fields.
var source = CGEventSource(stateID: .privateState)
let mainDisplay = CGMainDisplayID()

func json(_ object: Any) {
    if let data = try? JSONSerialization.data(withJSONObject: object, options: [.sortedKeys]),
       let text = String(data: data, encoding: .utf8) {
        print(text)
        fflush(stdout)
    }
}

func number(_ value: Any?) -> Double? {
    if let n = value as? NSNumber { return n.doubleValue }
    if let s = value as? String { return Double(s) }
    return nil
}

func integer(_ value: Any?, _ fallback: Int = 0) -> Int {
    if let n = value as? NSNumber { return n.intValue }
    if let s = value as? String, let i = Int(s) { return i }
    return fallback
}

func text(_ value: Any?) -> String? {
    if let s = value as? String { return s }
    if let n = value as? NSNumber { return n.stringValue }
    return nil
}

func nowMs() -> Double {
    return Date().timeIntervalSince1970 * 1000.0
}

func displayBounds() -> CGRect {
    return CGDisplayBounds(mainDisplay)
}

func doctorPayload() -> [String: Any] {
    let bounds = displayBounds()
    var count: UInt32 = 0
    var displays = [CGDirectDisplayID](repeating: 0, count: 16)
    let status = CGGetActiveDisplayList(16, &displays, &count)
    let cursor = CGEvent(source: nil)?.location ?? .zero
    return [
        "ok": true,
        "post_events": CGPreflightPostEventAccess(),
        "listen_events": CGPreflightListenEventAccess(),
        "screen_capture": CGPreflightScreenCaptureAccess(),
        "accessibility": AXIsProcessTrusted(),
        "screen_width": bounds.width,
        "screen_height": bounds.height,
        "display_count": status == .success ? Int(count) : 0,
        "cursor_x": cursor.x,
        "cursor_y": cursor.y
    ]
}

func cursorPayload() -> [String: Any] {
    let cursor = CGEvent(source: nil)?.location ?? .zero
    return ["ok": true, "x": cursor.x, "y": cursor.y]
}

// One ScreenCaptureKit frame, downscaled and JPEG-encoded in-process (about 90-150 ms warm).
// The file is read and deleted by the caller; nothing is kept on disk.
func snapshotPayload(_ request: [String: Any]) -> [String: Any] {
    guard let path = text(request["path"]), !path.isEmpty else {
        return ["ok": false, "error": "snapshot needs path"]
    }
    let maxWidth = max(320, integer(request["max_width"], 1280))
    let quality = max(0.3, min(0.95, number(request["quality"]) ?? 0.72))
    var outcome: [String: Any] = ["ok": false, "error": "snapshot timed out"]
    let done = DispatchSemaphore(value: 0)
    Task {
        do {
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
            guard let display = content.displays.first(where: { $0.displayID == mainDisplay }) ?? content.displays.first else {
                outcome = ["ok": false, "error": "no display"]
                done.signal()
                return
            }
            let filter = SCContentFilter(display: display, excludingWindows: [])
            let config = SCStreamConfiguration()
            let scale = min(1.0, Double(maxWidth) / Double(display.width))
            config.width = max(1, Int((Double(display.width) * scale).rounded()))
            config.height = max(1, Int((Double(display.height) * scale).rounded()))
            config.showsCursor = false
            config.captureResolution = .best
            let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
            let url = URL(fileURLWithPath: path) as CFURL
            guard let destination = CGImageDestinationCreateWithURL(url, UTType.jpeg.identifier as CFString, 1, nil) else {
                outcome = ["ok": false, "error": "could not create image file"]
                done.signal()
                return
            }
            let properties: [CFString: Any] = [kCGImageDestinationLossyCompressionQuality: quality]
            CGImageDestinationAddImage(destination, image, properties as CFDictionary)
            let ok = CGImageDestinationFinalize(destination)
            outcome = ["ok": ok, "width": image.width, "height": image.height, "error": ok ? "" : "image encode failed"]
        } catch {
            outcome = ["ok": false, "error": String(describing: error)]
        }
        done.signal()
    }
    done.wait()
    return outcome
}

// MARK: - Keys

let keyCodes: [String: CGKeyCode] = [
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26,
    "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35,
    "return": 36, "enter": 36, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42,
    ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "tab": 48, "space": 49, "`": 50,
    "delete": 51, "backspace": 51, "escape": 53, "esc": 53,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98,
    "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
    "home": 115, "pageup": 116, "forwarddelete": 117, "end": 119, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126
]

let keyAliases: [String: String] = [
    "return": "return", "enter": "return", "enter/return": "return",
    "esc": "escape", "escape": "escape", "tab": "tab", "space": "space", "spacebar": "space",
    "backspace": "delete", "delete": "delete", "del": "delete", "forwarddelete": "forwarddelete",
    "pageup": "pageup", "pagedown": "pagedown", "pgup": "pageup", "pgdn": "pagedown",
    "home": "home", "end": "end", "up": "up", "down": "down", "left": "left", "right": "right",
    "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
    "plus": "=", "minus": "-", "comma": ",", "period": ".", "dot": ".", "slash": "/",
    "semicolon": ";", "quote": "'", "backtick": "`", "grave": "`",
    "bracketleft": "[", "bracketright": "]", "backslash": "\\",
    "espaço": "space", "espaco": "space", "apagar": "delete", "voltar": "delete"
]

func modifierFlag(_ raw: String) -> CGEventFlags? {
    switch raw.lowercased() {
    case "cmd", "command", "cmd.", "⌘": return .maskCommand
    case "shift", "⇧": return .maskShift
    case "alt", "option", "opt", "⌥": return .maskAlternate
    case "ctrl", "control", "⌃": return .maskControl
    case "fn": return .maskSecondaryFn
    default: return nil
    }
}

func canonicalKey(_ raw: String) -> String? {
    let lower = raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    if let alias = keyAliases[lower] { return alias }
    if keyCodes[lower] != nil { return lower }
    // "key=space", "keycode=49" are accepted for scripts and other agents.
    if lower.hasPrefix("keycode="), let code = UInt16(lower.dropFirst(8)) {
        for (name, known) in keyCodes where Int(known) == Int(code) { return name }
    }
    return nil
}

func flagsFor(_ tokens: [String]) -> CGEventFlags {
    var flags: CGEventFlags = []
    for token in tokens {
        if let flag = modifierFlag(token) { flags.insert(flag) }
    }
    return flags
}

func postKey(_ code: CGKeyCode, flags: CGEventFlags) -> Bool {
    guard let down = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: true),
          let up = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: false) else {
        return false
    }
    down.flags = flags
    up.flags = flags
    down.post(tap: .cghidEventTap)
    usleep(12000)
    up.post(tap: .cghidEventTap)
    usleep(6000)
    return true
}

func performPress(_ action: [String: Any]) -> String? {
    let rawKeys: [String]
    if let list = action["keys"] as? [Any] {
        rawKeys = list.compactMap { text($0) }
    } else if let one = text(action["keys"]) {
        // Supports "cmd+shift+t" as well as a single named key.
        rawKeys = one.split(separator: "+").map { String($0).trimmingCharacters(in: .whitespaces) }
    } else {
        return "press needs keys"
    }
    if rawKeys.isEmpty { return "press needs at least one key" }
    var flags: CGEventFlags = []
    var keyToken: String?
    for token in rawKeys {
        if modifierFlag(token) != nil {
            flags = flags.union(modifierFlag(token)!)
        } else {
            keyToken = token
        }
    }
    guard let target = keyToken, let key = canonicalKey(target), let code = keyCodes[key] else {
        return "unknown key: \(keyToken ?? "")"
    }
    return postKey(code, flags: flags) ? nil : "could not create key event for \(key)"
}

// MARK: - Mouse

func postMouse(_ type: CGEventType, _ point: CGPoint, button: CGMouseButton, flags: CGEventFlags = [], clickState: Int = 1) -> Bool {
    guard let event = CGEvent(mouseEventSource: source, mouseType: type, mouseCursorPosition: point, mouseButton: button) else {
        return false
    }
    event.flags = flags
    if clickState > 1 {
        event.setIntegerValueField(.mouseEventClickState, value: Int64(clickState))
    }
    event.post(tap: .cghidEventTap)
    return true
}

func movePointer(_ point: CGPoint, flags: CGEventFlags = []) -> Bool {
    return postMouse(.mouseMoved, point, button: .left, flags: flags)
}

func mousePair(_ button: String) -> (down: CGEventType, up: CGEventType, cg: CGMouseButton) {
    switch button.lowercased() {
    case "right", "direito": return (.rightMouseDown, .rightMouseUp, .right)
    case "middle", "center", "meio": return (.otherMouseDown, .otherMouseUp, .center)
    default: return (.leftMouseDown, .leftMouseUp, .left)
    }
}

func pointFrom(_ action: [String: Any], xKey: String = "x", yKey: String = "y") -> CGPoint? {
    guard let x = number(action[xKey]), let y = number(action[yKey]) else { return nil }
    let bounds = displayBounds()
    let px = min(max(x, bounds.minX), bounds.maxX - 1)
    let py = min(max(y, bounds.minY), bounds.maxY - 1)
    return CGPoint(x: px, y: py)
}

func performClick(_ action: [String: Any]) -> String? {
    guard let point = pointFrom(action) else { return "click needs x and y" }
    let button = (text(action["button"]) ?? "left").lowercased()
    let count = max(1, min(integer(action["clicks"], 1), 3))
    let flags = flagsFor((action["modifiers"] as? [Any])?.compactMap { text($0) } ?? [])
    let pair = mousePair(button)
    _ = movePointer(point, flags: flags)
    usleep(18000)
    for click in 1...count {
        guard postMouse(pair.down, point, button: pair.cg, flags: flags, clickState: click) else { return "could not create mouse down" }
        usleep(16000)
        guard postMouse(pair.up, point, button: pair.cg, flags: flags, clickState: click) else { return "could not create mouse up" }
        if click < count { usleep(45000) }
    }
    return nil
}

func performDrag(_ action: [String: Any]) -> String? {
    guard let start = pointFrom(action, xKey: "x", yKey: "y"),
          let end = pointFrom(action, xKey: "x2", yKey: "y2") else {
        return "drag needs x, y, x2 and y2"
    }
    let button = (text(action["button"]) ?? "left").lowercased()
    let flags = flagsFor((action["modifiers"] as? [Any])?.compactMap { text($0) } ?? [])
    let pair = mousePair(button)
    _ = movePointer(start, flags: flags)
    usleep(18000)
    guard postMouse(pair.down, start, button: pair.cg, flags: flags) else { return "could not start drag" }
    let steps = 12
    for step in 1...steps {
        let t = Double(step) / Double(steps)
        let point = CGPoint(x: start.x + (end.x - start.x) * t, y: start.y + (end.y - start.y) * t)
        guard postMouse(.leftMouseDragged, point, button: pair.cg, flags: flags) else { return "could not drag" }
        usleep(8000)
    }
    usleep(18000)
    guard postMouse(pair.up, end, button: pair.cg, flags: flags) else { return "could not end drag" }
    return nil
}

func performScroll(_ action: [String: Any]) -> String? {
    if let point = pointFrom(action) {
        _ = movePointer(point)
        usleep(12000)
    }
    // Positive dy scrolls the page DOWN (content moves up), dx positive scrolls RIGHT.
    let dy = Int32(number(action["dy"]).map { Int($0.rounded()) } ?? 0)
    let dx = Int32(number(action["dx"]).map { Int($0.rounded()) } ?? 0)
    let pixelsPerNotch = Int32(62)
    let wheelY = -dy * pixelsPerNotch
    let wheelX = -dx * pixelsPerNotch
    guard let event = CGEvent(scrollWheelEvent2Source: source, units: .pixel, wheelCount: 2, wheel1: wheelY, wheel2: wheelX, wheel3: 0) else {
        return "could not create scroll event"
    }
    event.post(tap: .cghidEventTap)
    return nil
}

// MARK: - Typing

func utf16Chunks(_ string: String, maxUnits: Int = 18) -> [[UniChar]] {
    var chunks: [[UniChar]] = []
    var current: [UniChar] = []
    for character in string {
        let units = Array(String(character).utf16)
        if current.count + units.count > maxUnits && !current.isEmpty {
            chunks.append(current)
            current = []
        }
        if units.count > maxUnits {
            // Very unusual long glyphs: flush and send whole so it is never split.
            if !current.isEmpty { chunks.append(current); current = [] }
            chunks.append(units)
        } else {
            current.append(contentsOf: units)
        }
    }
    if !current.isEmpty { chunks.append(current) }
    return chunks
}

func typeChunk(_ chunk: [UniChar]) -> Bool {
    guard let down = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: true),
          let up = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: false) else {
        return false
    }
    var units = chunk
    down.keyboardSetUnicodeString(stringLength: units.count, unicodeString: &units)
    down.post(tap: .cghidEventTap)
    usleep(2000)
    up.keyboardSetUnicodeString(stringLength: units.count, unicodeString: &units)
    up.post(tap: .cghidEventTap)
    usleep(2500)
    return true
}

func performType(_ action: [String: Any]) -> String? {
    guard let value = text(action["text"]) else { return "type needs text" }
    let returnKey = keyCodes["return"]!, tabKey = keyCodes["tab"]!
    var buffer = ""
    func flush() -> String? {
        guard !buffer.isEmpty else { return nil }
        for chunk in utf16Chunks(buffer) {
            if !typeChunk(chunk) { return "could not create typing event" }
        }
        buffer = ""
        return nil
    }
    for character in value {
        if character == "\n" {
            if let error = flush() { return error }
            _ = postKey(returnKey, flags: [])
        } else if character == "\t" {
            if let error = flush() { return error }
            _ = postKey(tabKey, flags: [])
        } else {
            buffer.append(character)
        }
    }
    return flush()
}

// MARK: - Accessibility (read and act on elements by text, before pixels)

let axInteractiveRoles: Set<String> = [
    "AXButton", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXComboBox", "AXTextField",
    "AXTextArea", "AXSearchField", "AXSecureTextField", "AXSlider", "AXIncrementor", "AXLink",
    "AXMenuButton", "AXDisclosureTriangle", "AXColorWell", "AXSwitch"
]
let axTextRoles: Set<String> = ["AXStaticText"]
let axFieldRoles: Set<String> = ["AXTextField", "AXTextArea", "AXSearchField", "AXSecureTextField", "AXComboBox"]

struct AXEntry {
    let element: AXUIElement
    let role: String
    let name: String
    let app: String
}

// One scan per step: ids are 1..N and only valid until the next scan.
var axEntries: [AXEntry] = []
var axAppName = ""
var axPid: pid_t = 0

func axRaw(_ element: AXUIElement, _ attribute: String) -> CFTypeRef? {
    var raw: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, attribute as CFString, &raw) == .success else { return nil }
    return raw
}

func axString(_ element: AXUIElement, _ attribute: String) -> String {
    guard let raw = axRaw(element, attribute) else { return "" }
    if let s = raw as? String { return s }
    if let n = raw as? NSNumber { return n.stringValue }
    return ""
}

func axBool(_ element: AXUIElement, _ attribute: String, _ fallback: Bool) -> Bool {
    guard let raw = axRaw(element, attribute) else { return fallback }
    if let n = raw as? NSNumber { return n.boolValue }
    return fallback
}

func axFrame(_ element: AXUIElement) -> CGRect? {
    guard let pRaw = axRaw(element, kAXPositionAttribute as String),
          let sRaw = axRaw(element, kAXSizeAttribute as String) else { return nil }
    var point = CGPoint.zero
    var size = CGSize.zero
    guard AXValueGetValue(pRaw as! AXValue, .cgPoint, &point),
          AXValueGetValue(sRaw as! AXValue, .cgSize, &size) else { return nil }
    return CGRect(origin: point, size: size)
}

func axIsSettable(_ element: AXUIElement, _ attribute: String) -> Bool {
    var settable = DarwinBoolean(false)
    guard AXUIElementIsAttributeSettable(element, attribute as CFString, &settable) == .success else { return false }
    return settable.boolValue
}

func axActions(_ element: AXUIElement) -> [String] {
    var names: CFArray?
    guard AXUIElementCopyActionNames(element, &names) == .success, let list = names as? [String] else { return [] }
    return list
}

func axClean(_ value: String, _ limit: Int) -> String {
    let flattened = value.replacingOccurrences(of: "\n", with: " ").replacingOccurrences(of: "\r", with: " ")
        .trimmingCharacters(in: .whitespacesAndNewlines)
    return flattened.count <= limit ? flattened : String(flattened.prefix(limit)) + "…"
}

func axScanPayload() -> [String: Any] {
    let started = nowMs()
    axEntries = []
    axAppName = ""
    axPid = 0
    func finish(_ fields: [String: Any]) -> [String: Any] {
        var answer: [String: Any] = ["ms": nowMs() - started, "elements": [], "interactive": 0, "truncated": false, "app": "", "window": ""]
        for (key, value) in fields { answer[key] = value }
        return answer
    }
    guard AXIsProcessTrusted() else {
        return finish(["ok": false, "error": "Sem permissão de Acessibilidade para o app onde o Skydive roda."])
    }
    // System-wide AXFocusedApplication can fail with cannotComplete (-25204); NSWorkspace tells
    // us the frontmost app reliably, then AXUIElementCreateApplication reads that app's window.
    guard let front = NSWorkspace.shared.frontmostApplication else {
        return finish(["ok": true])
    }
    axPid = front.processIdentifier
    let app = AXUIElementCreateApplication(axPid)
    AXUIElementSetMessagingTimeout(app, 0.6)
    axAppName = front.localizedName ?? axString(app, kAXTitleAttribute as String)
    var windowRaw = axRaw(app, kAXFocusedWindowAttribute as String)
    if windowRaw == nil { windowRaw = axRaw(app, kAXMainWindowAttribute as String) }
    if windowRaw == nil, let list = axRaw(app, kAXWindowsAttribute as String) as? [AXUIElement] {
        windowRaw = list.first
    }
    guard let winRaw = windowRaw else {
        return finish(["ok": true, "app": axAppName])
    }
    let window = winRaw as! AXUIElement
    let windowTitle = axString(window, kAXTitleAttribute as String)
    let bounds = displayBounds()
    let maxElements = 140
    let maxNodes = 2600
    let textBudget = 30
    var elements: [[String: Any]] = []
    var interactive = 0
    var truncated = false
    var textCount = 0
    var nodes = 0
    var stack: [(AXUIElement, Int)] = [(window, 0)]
    while let (node, depth) = stack.popLast() {
        if elements.count >= maxElements || nodes >= maxNodes {
            truncated = true
            break
        }
        nodes += 1
        let role = axString(node, kAXRoleAttribute as String)
        if role.isEmpty || role == "AXMenuBar" { continue }
        if axBool(node, kAXHiddenAttribute as String, false) { continue }
        let frame = axFrame(node)
        let onScreen = frame.map { $0.width >= 1 && $0.height >= 1 && $0.intersects(bounds) } ?? true
        if axInteractiveRoles.contains(role) {
            if onScreen {
                // Only editable text areas count as fields; a read-only document is information.
                let isField = axFieldRoles.contains(role) && axIsSettable(node, kAXValueAttribute as String)
                let title = axString(node, kAXTitleAttribute as String)
                let desc = axString(node, kAXDescriptionAttribute as String)
                let placeholder = axString(node, kAXPlaceholderValueAttribute as String)
                let rawValue = (isField || role == "AXSlider" || role == "AXTextArea") ? axString(node, kAXValueAttribute as String) : ""
                let safeValue = role == "AXSecureTextField" ? "" : rawValue
                let label: String
                if isField {
                    label = title.isEmpty ? (desc.isEmpty ? placeholder : desc) : title
                } else {
                    label = title.isEmpty ? (desc.isEmpty ? (placeholder.isEmpty ? safeValue : placeholder) : desc) : title
                }
                let pressable = !axActions(node).isEmpty
                    && !["AXTextField", "AXTextArea", "AXSecureTextField"].contains(role)
                let cleaned = axClean(label, 90)
                // Unnamed buttons are usually window controls; without a label the safety gate
                // could not judge what they do, so they are not offered for pressing.
                let usable = (pressable && !cleaned.isEmpty) || isField || role == "AXSlider" || role == "AXLink" || (!cleaned.isEmpty && !pressable)
                if usable {
                    var item: [String: Any] = [
                        "id": elements.count + 1,
                        "role": String(role.dropFirst(2)),
                        "name": cleaned,
                        "value": role == "AXSecureTextField" ? "" : axClean(safeValue, 120),
                        "enabled": axBool(node, kAXEnabledAttribute as String, true),
                        "pressable": pressable && !cleaned.isEmpty
                    ]
                    if isField {
                        item["field"] = true
                        item["focused"] = axBool(node, kAXFocusedAttribute as String, false)
                    }
                    if let f = frame {
                        item["x"] = (f.origin.x * 10).rounded() / 10
                        item["y"] = (f.origin.y * 10).rounded() / 10
                        item["w"] = (f.width * 10).rounded() / 10
                        item["h"] = (f.height * 10).rounded() / 10
                    }
                    elements.append(item)
                    axEntries.append(AXEntry(element: node, role: role, name: cleaned, app: axAppName))
                    if pressable || isField || role == "AXSlider" { interactive += 1 }
                }
            }
        } else if axTextRoles.contains(role) && onScreen && textCount < textBudget && elements.count < maxElements {
            let label = axClean(axString(node, kAXValueAttribute as String), 80)
            if !label.isEmpty {
                textCount += 1
                var item: [String: Any] = [
                    "id": elements.count + 1, "role": "StaticText", "name": label, "value": "",
                    "enabled": true, "pressable": false
                ]
                if let f = frame {
                    item["x"] = (f.origin.x * 10).rounded() / 10
                    item["y"] = (f.origin.y * 10).rounded() / 10
                }
                elements.append(item)
                axEntries.append(AXEntry(element: node, role: role, name: label, app: axAppName))
            }
        }
        if depth < 16 {
            if let children = axRaw(node, kAXChildrenAttribute as String) as? [AXUIElement], !children.isEmpty {
                for child in children.reversed() { stack.append((child, depth + 1)) }
            }
        }
    }
    return finish([
        "ok": true, "app": axAppName, "window": windowTitle, "elements": elements,
        "interactive": interactive, "truncated": truncated
    ])
}

func axEntry(_ id: Int) -> AXEntry? {
    guard id >= 1, id <= axEntries.count else { return nil }
    let entry = axEntries[id - 1]
    // The list is only valid while the same app is in front. Anything else is a stale id.
    guard NSWorkspace.shared.frontmostApplication?.processIdentifier == axPid else { return nil }
    guard axString(entry.element, kAXRoleAttribute as String) == entry.role else { return nil }
    return entry
}

func axPressPayload(_ request: [String: Any]) -> [String: Any] {
    let started = nowMs()
    let id = integer(request["id"], 0)
    guard let entry = axEntry(id) else {
        return ["ok": false, "error": "Esse elemento não existe mais na tela; leia os elementos de novo.", "ms": nowMs() - started]
    }
    guard axBool(entry.element, kAXEnabledAttribute as String, true) else {
        return ["ok": false, "error": "O elemento “\(entry.name)” está desabilitado.", "ms": nowMs() - started]
    }
    let actions = axActions(entry.element)
    guard let chosen = ["AXPress", "AXConfirm", "AXPick"].first(where: { actions.contains($0) }) else {
        return ["ok": false, "error": "“\(entry.name)” não aceita ser pressionado; para campos de texto use ax_focus.", "ms": nowMs() - started]
    }
    let error = AXUIElementPerformAction(entry.element, chosen as CFString)
    if error != .success {
        return ["ok": false, "error": "O macOS recusou a ação em “\(entry.name)” (código \(error.rawValue)).", "ms": nowMs() - started]
    }
    return ["ok": true, "id": id, "role": String(entry.role.dropFirst(2)), "name": entry.name, "ms": nowMs() - started]
}

func axFocusPayload(_ request: [String: Any]) -> [String: Any] {
    let started = nowMs()
    let id = integer(request["id"], 0)
    guard let entry = axEntry(id) else {
        return ["ok": false, "error": "Esse elemento não existe mais na tela; leia os elementos de novo.", "ms": nowMs() - started]
    }
    guard axFieldRoles.contains(entry.role) else {
        return ["ok": false, "error": "“\(entry.name)” não é um campo de texto; para botões use ax_press.", "ms": nowMs() - started]
    }
    let error = AXUIElementSetAttributeValue(entry.element, kAXFocusedAttribute as CFString, kCFBooleanTrue)
    if error == .success {
        return ["ok": true, "id": id, "role": String(entry.role.dropFirst(2)), "name": entry.name, "ms": nowMs() - started]
    }
    // Some apps ignore AX focus; clicking the center of the field is the fallback.
    if let frame = axFrame(entry.element), frame.width > 1, frame.height > 1 {
        let center = CGPoint(x: frame.midX, y: frame.midY)
        source = CGEventSource(stateID: .privateState)
        _ = movePointer(center)
        usleep(18000)
        if postMouse(.leftMouseDown, center, button: .left) {
            usleep(16000)
            if postMouse(.leftMouseUp, center, button: .left) {
                return ["ok": true, "id": id, "role": String(entry.role.dropFirst(2)), "name": entry.name,
                        "ms": nowMs() - started, "fallback": true, "x": center.x, "y": center.y]
            }
        }
    }
    return ["ok": false, "error": "Não consegui focar o campo “\(entry.name)” (código \(error.rawValue)).", "ms": nowMs() - started]
}

// MARK: - Main

func runAction(_ action: [String: Any]) -> String? {
    guard let kind = (text(action["type"]) ?? "").lowercased() as String? else { return "action needs type" }
    switch kind {
    case "move":
        guard let point = pointFrom(action) else { return "move needs x and y" }
        let flags = flagsFor((action["modifiers"] as? [Any])?.compactMap { text($0) } ?? [])
        _ = movePointer(point, flags: flags)
        usleep(12000)
        return nil
    case "click":
        return performClick(action)
    case "double_click":
        var copy = action
        copy["clicks"] = 2
        return performClick(copy)
    case "drag":
        return performDrag(action)
    case "scroll":
        return performScroll(action)
    case "type", "write", "text":
        return performType(action)
    case "press", "key", "hotkey":
        return performPress(action)
    case "wait", "sleep":
        let ms = max(0, min(integer(action["ms"], 250), 10000))
        usleep(UInt32(ms) * 1000)
        return nil
    default:
        return "unsupported action: \(kind)"
    }
}

func runPayload(_ parsed: [String: Any]) -> [String: Any] {
    let actions: [[String: Any]]
    if let list = parsed["actions"] as? [[String: Any]] {
        actions = list
    } else {
        actions = [parsed]
    }
    let started = nowMs()
    var results: [[String: Any]] = []
    var allOk = true
    for action in actions {
        let actionStarted = nowMs()
        source = CGEventSource(stateID: .privateState)
        let error = runAction(action)
        results.append([
            "type": text(action["type"]) ?? "?",
            "ok": error == nil,
            "error": error ?? "",
            "ms": nowMs() - actionStarted
        ])
        if error != nil {
            allOk = false
            break
        }
    }
    return ["ok": allOk, "results": results, "ms": nowMs() - started]
}

// One long-lived helper: each stdin line is {"command": "...", "payload": {...}}
// and each reply is one JSON line. Avoids starting a new process for every look or click.
func serve() {
    json(["ok": true, "ready": true])
    while let line = readLine(strippingNewline: true) {
        if line.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { continue }
        guard let data = line.data(using: .utf8),
              let request = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            json(["ok": false, "error": "each line must be a JSON object"])
            continue
        }
        let name = request["command"] as? String ?? ""
        let payload = request["payload"] as? [String: Any] ?? [:]
        switch name {
        case "doctor":
            json(doctorPayload())
        case "cursor":
            json(cursorPayload())
        case "snapshot":
            json(snapshotPayload(payload))
        case "ax":
            json(axScanPayload())
        case "ax_press":
            json(axPressPayload(payload))
        case "ax_focus":
            json(axFocusPayload(payload))
        case "run":
            json(runPayload(payload))
        default:
            json(["ok": false, "error": "unknown command: \(name)"])
        }
    }
}

let arguments = Array(CommandLine.arguments.dropFirst())
let command = arguments.first ?? "doctor"

if command == "doctor" {
    json(doctorPayload())
    exit(0)
} else if command == "cursor" {
    json(cursorPayload())
    exit(0)
} else if command == "snapshot" {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard let parsed = try? JSONSerialization.jsonObject(with: input) as? [String: Any] else {
        json(["ok": false, "error": "stdin must be a JSON object"])
        exit(2)
    }
    let answer = snapshotPayload(parsed)
    json(answer)
    exit((answer["ok"] as? Bool) == true ? 0 : 1)
} else if command == "run" {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard let parsed = try? JSONSerialization.jsonObject(with: input) as? [String: Any] else {
        json(["ok": false, "error": "stdin must be a JSON object"])
        exit(2)
    }
    let answer = runPayload(parsed)
    json(answer)
    exit((answer["ok"] as? Bool) == true ? 0 : 1)
} else if command == "ax" {
    json(axScanPayload())
    exit(0)
} else if command == "ax_press" || command == "ax_focus" {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard let parsed = try? JSONSerialization.jsonObject(with: input) as? [String: Any] else {
        json(["ok": false, "error": "stdin must be a JSON object"])
        exit(2)
    }
    let answer = command == "ax_press" ? axPressPayload(parsed) : axFocusPayload(parsed)
    json(answer)
    exit((answer["ok"] as? Bool) == true ? 0 : 1)
} else if command == "serve" {
    serve()
    exit(0)
} else {
    json(["ok": false, "error": "usage: skydive-native doctor | cursor | snapshot | ax | ax_press | ax_focus | run | serve"])
    exit(2)
}
