import SwiftUI

/// Background work Janus ran or is running: trigger runs and delegated tasks (read-only).
struct TasksView: View {
    @EnvironmentObject private var sessionStore: SessionStore
    @State private var tasks: [RuntimeTask] = []
    @State private var hasLoaded = false
    @State private var errorMessage: String?

    var body: some View {
        List {
            if let errorMessage {
                Section {
                    Text(errorMessage)
                        .foregroundStyle(.red)
                }
            }
            ForEach(tasks) { task in
                NavigationLink(value: task) {
                    TaskSummaryRow(task: task)
                }
            }
        }
        .overlay {
            if !hasLoaded {
                ProgressView("Loading…")
            } else if tasks.isEmpty && errorMessage == nil {
                ContentUnavailableView(
                    "No background tasks",
                    systemImage: "checklist",
                    description: Text("Runs of your automations and delegated tasks show up here.")
                )
            }
        }
        .navigationTitle("Tasks")
        .navigationDestination(for: RuntimeTask.self) { task in
            TaskDetailView(task: task)
        }
        .refreshable {
            await load()
        }
        .task {
            await load()
        }
    }

    private func load() async {
        do {
            tasks = try await AppServices.shared.client.getTasks()
            errorMessage = nil
        } catch APIClientError.unauthorized {
            sessionStore.sessionExpired()
        } catch {
            errorMessage = error.localizedDescription
        }
        hasLoaded = true
    }
}

/// A status word with the color the Tasks list uses for it.
struct StatusBadge: View {
    let status: String

    private var color: Color {
        switch status {
        case "completed": return .green
        case "failed", "exhausted": return .red
        case "running", "waiting": return .blue
        case "cancelled": return .gray
        default: return .orange
        }
    }

    var body: some View {
        Text(verbatim: status)
            .font(.caption2.weight(.semibold))
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .background(color.opacity(0.15))
            .foregroundStyle(color)
            .clipShape(Capsule())
    }
}

private struct TaskSummaryRow: View {
    let task: RuntimeTask

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(verbatim: task.title)
                    .font(.body)
                    .lineLimit(2)
                Spacer()
                StatusBadge(status: task.status)
            }
            HStack(spacing: 4) {
                Text(verbatim: task.source)
                if task.stepCount > 0 {
                    Text(verbatim: "· \(task.completedStepCount)/\(task.stepCount) steps")
                }
                Text(verbatim: "· \(JanusDate.relative(task.createdAt))")
            }
            .font(.caption)
            .foregroundStyle(.secondary)
            if let step = task.currentStep, !step.isEmpty {
                Text(verbatim: step)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
        }
    }
}

private struct TaskDetailView: View {
    let task: RuntimeTask
    @State private var detail: RuntimeTaskDetail?
    @State private var errorMessage: String?

    var body: some View {
        List {
            if let errorMessage {
                Section {
                    Text(errorMessage)
                        .foregroundStyle(.red)
                }
            }
            if let detail {
                Section("Objective") {
                    Text(verbatim: detail.objective ?? task.title)
                    StatusBadge(status: detail.status)
                }
                if let problem = detail.lastError ?? detail.delegationError, !problem.isEmpty {
                    Section("Error") {
                        Text(verbatim: problem)
                            .foregroundStyle(.red)
                    }
                }
                if let result = detail.delegationResult, !result.isEmpty {
                    Section("Result") {
                        Text(verbatim: result)
                    }
                }
                if !detail.steps.isEmpty {
                    Section("Steps") {
                        ForEach(detail.steps) { step in
                            VStack(alignment: .leading, spacing: 4) {
                                HStack {
                                    Text(verbatim: step.objective)
                                        .font(.subheadline)
                                    Spacer()
                                    StatusBadge(status: step.status)
                                }
                                // Step output is model text over outside content: verbatim only.
                                if let output = step.error ?? step.output, !output.isEmpty {
                                    Text(verbatim: output)
                                        .font(.caption)
                                        .foregroundStyle(step.error == nil ? Color.secondary : Color.red)
                                        .lineLimit(12)
                                }
                            }
                        }
                    }
                }
            }
        }
        .overlay {
            if detail == nil && errorMessage == nil {
                ProgressView("Loading…")
            }
        }
        .navigationTitle("Task")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            do {
                detail = try await AppServices.shared.client.getTaskDetail(task)
            } catch {
                errorMessage = error.localizedDescription
            }
        }
    }
}
