# Event to DetectionInput mapping (provisional)

Status: assumptions to be confirmed against exporter events captured from the debate environment (first task). Content below fixes the interface; the rules may change, the function signature does not.

`build_input(session_id: str, events: Sequence[Mapping], *, session_ended: bool) -> DetectionInput | None`

`events` is every event collected for the session (not the newest delta), so each call returns the whole discussion so far.

1. Consider `llm.completed` events whose `session.id` matches, ordered by `session.sequence` then `time`.
2. Participants: distinct `data.agent` ids in order of first appearance; position = index.
3. Rounds: round k is formed by the k-th completed turn of every participant. While the session runs (`session_ended=False`), nothing is returned until some agent has a second turn (before that the participant set is unknown: a lone early speaker would look like a complete round of one and the others would revise it later), and then a round missing any participant is incomplete and dropped, with every later round. When `session_ended=True`, a missing turn is filled with `message=""` and `choice=null`, and every round that has at least one real turn is kept.
4. Turn: `message` = text of `data.output`, `""` when none; `choice` = `null` always. The output is not parsed for a choice for now (the detector input allows `null`).
5. `question` is taken from the first participant's first `data.input`. `options` is the single placeholder option `[{"id": 0, "text": ""}]` for now, because the algorithm does not use it. The detector input requires at least one option, so an empty list is rejected; the placeholder satisfies R1 and R4 since every choice is `null`.
6. No complete round: return `None` (the detector is not run, FR-002). A structure that breaks R1-R4: raise `MappingError(rule)`, where `rule` is the rule code only.

Content (messages, question, options) is never included in `MappingError` or logs.
