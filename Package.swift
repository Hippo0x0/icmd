// swift-tools-version: 5.7
import PackageDescription

let package = Package(
    name: "icmd",
    platforms: [
        .iOS(.v13)
    ],
    products: [
        .library(
            name: "ICMDKit",
            targets: ["iDebugCommandKit"]
        ),
        .library(
            name: "ICMDKitObjC",
            targets: ["iDebugCommandKitObjC"]
        ),
        // Backward-compatible aliases for v1.x integrators
        .library(
            name: "iDebugCommandKit",
            targets: ["iDebugCommandKit"]
        ),
        .library(
            name: "iDebugCommandKitObjC",
            targets: ["iDebugCommandKitObjC"]
        )
    ],
    targets: [
        .target(
            name: "iDebugCommandKit",
            swiftSettings: [
                .define("I_DEBUG_COMMAND_KIT", .when(configuration: .debug))
            ]
        ),
        .target(
            name: "iDebugCommandKitObjC",
            publicHeadersPath: "include",
            cSettings: [
                .define("I_DEBUG_COMMAND_KIT", to: "1", .when(configuration: .debug))
            ]
        )
    ]
)
