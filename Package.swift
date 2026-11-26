// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "XVideoAge",
    platforms: [
        .iOS(.v16),
        .macOS(.v13)
    ],
    products: [
        .library(name: "XVideoAgeCore", targets: ["XVideoAgeCore"])
    ],
    targets: [
        .target(
            name: "XVideoAgeCore",
            path: "Shared",
            exclude: ["VideoAgeBadgeView.swift"]
        ),
        .testTarget(
            name: "XVideoAgeCoreTests",
            dependencies: ["XVideoAgeCore"],
            path: "Tests"
        )
    ]
)
