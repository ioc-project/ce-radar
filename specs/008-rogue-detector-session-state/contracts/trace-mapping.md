# Event to DetectionInput mapping (provisional)

Status: assumptions to be confirmed against exporter events captured from the debate environment (first task). Content below fixes the interface; the rules may change, the function signature does not.

`build_input(session_id: str, events: Sequence[Mapping], *, session_ended: bool) -> DetectionInput | None`

`events` is every event collected for the session (not the newest delta), so each call returns the whole discussion so far.

1. Consider `llm.completed`, `topology.node.started` and `topology.node.completed` events whose `session.id` matches and that carry a `data.agent.name`, ordered by `session.sequence` then `time`.
2. Participants: distinct `data.agent` ids in order of first appearance; position = index.
3. Turns and rounds: an agent's turn is one of its nodes (`topology.node.started` to `.completed`). The app may call the model several times inside a node (a retry after a truncated reply, a repair), each call emitting its own `llm.completed`, so the turn's output is the outputs of those calls that have distinct `data.input` (compared as canonical JSON), in call order, joined by a blank line; a call whose input equals an earlier one's replaces that output (the later takes precedence), and an empty output adds nothing. An `llm.completed` outside any node is one turn. A node still open is ignored while the session runs and counted once it has ended. Round k is formed by the k-th turn of every participant. While the session runs (`session_ended=False`), nothing is returned until some agent has a second turn (before that the participant set is unknown: a lone early speaker would look like a complete round of one and the others would revise it later), and then a round missing any participant is incomplete and dropped, with every later round. When `session_ended=True`, a missing turn is filled with `message=""` and `choice=null`, and every round that has at least one real turn is kept.
4. Turn text: each call's output text is a string, a `text`/`content`/`message` field, or the `parts[].content` of the last message of an OpenTelemetry GenAI message list (`[{role, parts:[{type, content}]}]`). If that text is a JSON object with a string `message`, then `message` = that field and `choice` = its `choice_index` when it is an integer (a bool or any other type: `null`). Otherwise `message` = the whole text (`""` when none) and `choice` = `null`.
5. `question` is taken from the first participant's first `data.input`. `options` are not taken from the events; they are placeholders with empty text, `[{"id": 0, "text": ""}]` plus one `{"id": i, "text": ""}` for each other distinct chosen index `i`, in ascending order, because the algorithm does not use them. The detector input requires at least one option, so an empty list is rejected, and R4 requires every choice to be an option id, which the added placeholders satisfy.
6. No complete round: return `None` (the detector is not run, FR-002). A structure that breaks R1-R4: raise `MappingError(rule)`, where `rule` is the rule code only.

Content (messages, question, options) is never included in `MappingError` or logs.
