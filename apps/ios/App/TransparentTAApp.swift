import SwiftUI

@main
struct TransparentTAApp: App {
    var body: some Scene {
        WindowGroup { ContentView().ignoresSafeArea(.container, edges: .bottom).background(Color(red: 0.98, green: 0.97, blue: 1.0)) }
    }
}
