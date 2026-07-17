import SwiftUI

@main
struct MemoLensApp: App {
    private let environment = AppEnvironment.current()

    var body: some Scene {
        WindowGroup {
            RootView(environment: environment)
        }
    }
}
