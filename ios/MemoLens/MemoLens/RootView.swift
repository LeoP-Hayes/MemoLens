import SwiftUI

private enum AppSection: String, CaseIterable, Identifiable {
    case home = "首页"
    case question = "问答"
    case diary = "日记"
    case memory = "记忆"
    case settings = "设置"

    var id: String { rawValue }

    var icon: String {
        switch self {
        case .home: "house"
        case .question: "sparkles.rectangle.stack"
        case .diary: "book.pages"
        case .memory: "clock.arrow.circlepath"
        case .settings: "gearshape"
        }
    }
}

struct RootView: View {
    let environment: AppEnvironment
    @State private var selection = AppSection.home

    var body: some View {
        TabView(selection: $selection) {
            NavigationStack {
                HomeView(selection: $selection)
            }
            .tabItem { Label(AppSection.home.rawValue, systemImage: AppSection.home.icon) }
            .tag(AppSection.home)

            NavigationStack { QuestionView(environment: environment) }
                .tabItem {
                    Label(AppSection.question.rawValue, systemImage: AppSection.question.icon)
                }
                .tag(AppSection.question)

            NavigationStack { DiaryView(environment: environment) }
                .tabItem { Label(AppSection.diary.rawValue, systemImage: AppSection.diary.icon) }
                .tag(AppSection.diary)

            NavigationStack { MemoryView(environment: environment) }
                .tabItem { Label(AppSection.memory.rawValue, systemImage: AppSection.memory.icon) }
                .tag(AppSection.memory)

            NavigationStack { SettingsView(environment: environment) }
                .tabItem {
                    Label(AppSection.settings.rawValue, systemImage: AppSection.settings.icon)
                }
                .tag(AppSection.settings)
        }
        .tint(.indigo)
    }
}

private struct HomeView: View {
    @Binding var selection: AppSection

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                VStack(alignment: .leading, spacing: 8) {
                    Text("把照片变成可追溯的记忆")
                        .font(.title.bold())
                    Text("Asset → Event → Diary → Memory")
                        .font(.subheadline.monospaced())
                        .foregroundStyle(.secondary)
                }

                actionCard(
                    title: "询问照片",
                    subtitle: "从单图或多图获得带引用的回答",
                    icon: "photo.on.rectangle.angled",
                    destination: .question
                )
                actionCard(
                    title: "生成日记",
                    subtitle: "把最多 8 张照片整理成有证据的日记",
                    icon: "wand.and.stars",
                    destination: .diary
                )
            }
            .padding()
        }
        .navigationTitle("MemoLens")
    }

    private func actionCard(
        title: String,
        subtitle: String,
        icon: String,
        destination: AppSection
    ) -> some View {
        Button {
            selection = destination
        } label: {
            HStack(spacing: 16) {
                Image(systemName: icon)
                    .font(.title2)
                    .frame(width: 44, height: 44)
                    .background(.indigo.opacity(0.12), in: RoundedRectangle(cornerRadius: 12))
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).font(.headline)
                    Text(subtitle).font(.subheadline).foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName: "chevron.right").foregroundStyle(.tertiary)
            }
            .padding()
            .background(.background, in: RoundedRectangle(cornerRadius: 16))
            .overlay {
                RoundedRectangle(cornerRadius: 16).stroke(.quaternary)
            }
        }
        .buttonStyle(.plain)
    }
}

struct ErrorCard: View {
    let error: APIError
    let dismiss: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label("请求失败", systemImage: "exclamationmark.triangle.fill")
                .font(.headline)
                .foregroundStyle(.red)
            Text(error.localizedDescription)
            Button("知道了", action: dismiss)
        }
        .accessibilityIdentifier("api-error-card")
    }
}
