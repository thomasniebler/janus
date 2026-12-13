import SwiftUI

/// Today's schedule, open tasks and recent mail (read-only).
struct DashboardView: View {
    @EnvironmentObject private var sessionStore: SessionStore

    private var dashboard: DashboardData? { sessionStore.dashboard }

    var body: some View {
        List {
            if let error = sessionStore.errorMessage {
                Section {
                    Text(error)
                        .foregroundStyle(.red)
                }
            }
            if let events = dashboard?.events, !events.isEmpty {
                Section("Today's Schedule") {
                    ForEach(events) { event in
                        EventRow(event: event)
                    }
                }
            }
            if let tasks = dashboard?.tasks, !tasks.isEmpty {
                Section("Tasks") {
                    ForEach(tasks) { task in
                        PlannerTaskRow(task: task)
                    }
                }
            }
            if let emails = dashboard?.importantEmails, !emails.isEmpty {
                Section("Important Emails") {
                    ForEach(emails) { email in
                        EmailRow(email: email)
                    }
                }
            }
            if let emails = dashboard?.allEmails, !emails.isEmpty {
                Section("Recent Emails") {
                    ForEach(emails) { email in
                        EmailRow(email: email)
                    }
                }
            }
        }
        .overlay {
            if sessionStore.isLoading && dashboard == nil {
                ProgressView("Loading…")
            }
        }
        .navigationTitle("Today")
        .refreshable {
            await sessionStore.refreshDashboard()
        }
        .task {
            await sessionStore.refreshDashboard()
        }
    }
}

private struct EmailRow: View {
    let email: Email

    private var priorityColor: Color {
        switch email.priority {
        case "important": return .red
        case "digest": return .orange
        case "spam": return .gray
        default: return .secondary
        }
    }

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Circle()
                .fill(priorityColor)
                .frame(width: 8, height: 8)
                .padding(.top, 6)
            VStack(alignment: .leading, spacing: 4) {
                Text(verbatim: email.subject)
                    .font(.headline)
                Text(verbatim: email.sender)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                Text(verbatim: email.snippet)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(2)
            }
        }
    }
}

private struct EventRow: View {
    let event: PlannerEvent

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(verbatim: event.title)
                .font(.headline)
            Text(verbatim: "\(JanusDate.time(event.startTime)) – \(JanusDate.time(event.endTime))")
                .font(.caption)
                .foregroundStyle(.secondary)
            if let location = event.location, !location.isEmpty {
                Text(verbatim: location)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }
}

private struct PlannerTaskRow: View {
    let task: PlannerTask

    var body: some View {
        HStack {
            Text(verbatim: task.title)
                .font(.body)
            Spacer()
            Text(verbatim: task.status)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
    }
}
