# Vocabulary

The app, the user guide and Janus itself use one word for one thing. Code, tables, API paths, tool ids and status values use technical names, which are stable and not shown to the user. Use the left column in every text a user can read.

| Word in the app | Meaning | Technical names |
| --- | --- | --- |
| **Topic** | Something going on in the user's life that ends one day, such as a move or a trip. | `TrackedTopic`, `topics` toolbox |
| **Knowledge** | What lasts: a **concept**, person, place or other entry with its own page. It belongs to any number of topics and outlives them. | `KnowledgeEntity`, `TopicKnowledge`, `WikiPage` |
| **Group** | A heading in the Knowledge list, such as "Travel". An entry is in one at most; an entry not worth a page is **put away**. | `KnowledgeGroup`, `KnowledgeEntity.put_away` |
| **Task** | Something the user has to do, kept in Janus, Google Tasks or Microsoft To Do, or read from Jira. Never Janus's work. | `TaskRecord`, `PlannerTask`, `planner.local` |
| **Thread** | One piece of Janus's work, with its own chat below the main chat. | `Conversation` with a `parent_id` |
| **Main chat**, **chat** | The one lasting chat with Janus; any saved chat. | `Conversation`, `/api/conversations` |
| **Step** | One line of the visible list of what Janus does in a thread or run. | `PlanState` step |
| **Background step** | A read-only lookup Janus runs in the background for a chat or a run. | `RuntimeDelegation`, delegated task, child task, `delegation` toolbox |
| **Automation** | What Janus does by itself: what, with which tools, and when. | `TriggerDefinition`, trigger definition, `triggers` toolbox, `/api/runtime/definitions` |
| **One-time automation** | An automation Janus sets up to look at something again once. | One-time definition with `origin="agent"`, follow-up |
| **When** | What starts an automation: by hand, a schedule or an event. | `kind`, activation |
| **Run** | One execution of an automation. A **one-off run** has no automation. | `RuntimeTrigger`, trigger, ad-hoc trigger, `/api/runtime/triggers`, `/api/runtime/tasks` |
| **Trial run** | One run of an automation that changes nothing: tools that read run, every other tool only records its call. Started with **Try it**. | `RuntimeTrigger.dry_run`, `dry_run_stub` |
| **Transcript** | What Janus wrote and which tools it called during a run, line by line. | `RunTranscriptEntry`, `/api/runtime/tasks/.../transcript` |
| **Question** | Anything Janus waits for the user to answer: an approval, a suggestion or a plain question. | `trigger_proposal`, planner suggestion, chat approval, `peer_question` |
| **Waiting for you** | The one list of open questions. | `/api/waiting`, `waiting_list` |
| **Memory** | What Janus remembers: facts, finished work and searchable sources. | `AgentMemoryFact`, `ChatEpisode`, knowledge sources |
| **Fact** | One short remembered statement. | `AgentMemoryFact` |
| **Artifact** | Something Janus made that the user keeps: a text, a table, a chart, an image or a Google file, with its **versions**. | `Artifact`, `ArtifactVersion`, `artifacts` toolbox, `/api/artifacts` |
| **Document** | A file the user gives Janus. | Knowledge source of type upload |

Rules:

- "Agent" means another agent, such as a remote agent or a coding agent, not a part of Janus.
- "Trigger" is not used for the user. An event or a schedule *starts* an automation.
- `agent_runtime.VOCABULARY_GUIDANCE` tells Janus to use these words, because the tool names it sees are technical.
- Page context and page actions keep their ids (`page: 'triggers'`, `trigger_definitions`, `trigger_runs`).
