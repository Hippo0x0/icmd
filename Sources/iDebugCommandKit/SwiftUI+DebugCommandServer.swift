#if canImport(SwiftUI)
import SwiftUI

#if I_DEBUG_COMMAND_KIT && canImport(UIKit)
@MainActor
private enum ICMDSwiftUIServerRegistry {
    private static var servers: [UInt16: DebugCommandServer] = [:]

    static func startIfNeeded(port: UInt16, token: String) {
        if servers[port] != nil { return }
        let server = DebugCommandServer(port: port, token: token)
        servers[port] = server
        server.start()
    }
}

private struct ICMDServerModifier: ViewModifier {
    let port: UInt16
    let token: String

    func body(content: Content) -> some View {
        content.onAppear {
            ICMDSwiftUIServerRegistry.startIfNeeded(port: port, token: token)
        }
    }
}
#endif

public extension View {
    /// Starts the `icmd` loopback DEBUG command server when this SwiftUI view appears.
    ///
    /// Compiles to a zero-overhead pass-through in Release builds (when `I_DEBUG_COMMAND_KIT`
    /// is not defined), so no `#if DEBUG` wrapper is required at the call site.
    func icmdServer(port: UInt16 = 47666, token: String = "icmd-debug") -> some View {
        #if I_DEBUG_COMMAND_KIT && canImport(UIKit)
        modifier(ICMDServerModifier(port: port, token: token))
        #else
        self
        #endif
    }
}
#endif
