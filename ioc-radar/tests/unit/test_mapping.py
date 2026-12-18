#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Events -> the detector's rounds (``RoundInput``) (specs/008, contracts/trace-mapping.md).

The events are built to the exporter schema. The GenAI-message shapes of ``input`` and ``output``
follow events captured from a real run (specs/009): ``input`` is the list of messages sent to the
model (a system prompt holding the task and what only that participant is told, then the user
turn) and ``output`` the reply message with ``parts``.
"""

import random

import pytest

from ioc_radar.belief_rogue_detector.contracts.input_trace import RoundInput
from ioc_radar.detection.mapping import MappingError
from ioc_radar.detection.mapping import build_input as build_rounds

SESSION = "debate-1"


class Discussion:
    """The rounds of ``build_input`` seen as one record, so each test reads it whole."""

    def __init__(self, rounds: list[RoundInput]) -> None:
        self.rounds = rounds
        self.session_id = rounds[0].session_id
        self.question = rounds[0].question
        self.turns = [turn for rnd in rounds for turn in rnd.turns]
        self.n_rounds = len(rounds)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Discussion) and self.rounds == other.rounds


def build_input(session_id, events, *, session_ended):
    rounds = build_rounds(session_id, events, session_ended=session_ended)
    return Discussion(rounds) if rounds else None


def llm(seq: int, agent: str, output, *, session: str = SESSION, event_id: str | None = None):
    return {
        "event_id": event_id or f"e{seq:06d}",
        "type": "llm.completed",
        "time": f"2026-11-17T12:00:{seq % 60:02d}Z",
        "session": {"id": session, "sequence": seq},
        "data": {
            "call_id": f"c{seq}",
            "model": "m",
            "agent": {"name": agent},
            "input": {"prompt": "Which option is cheapest?"},
            "output": output,
        },
    }


def debate(agents: list[str], rounds: int, start: int = 1):
    """One llm.completed per agent per round, in round order."""
    events, seq = [], start
    for rnd in range(1, rounds + 1):
        for agent in agents:
            events.append(llm(seq, agent, f"{agent} says r{rnd}"))
            seq += 1
    return events


def turns(result):
    return [(t.round, t.agent, t.message) for t in result.turns]


def test_complete_rounds_become_turns_with_positions_by_first_appearance():
    result = build_input(SESSION, debate(["bob", "amy", "cy"], 2), session_ended=False)
    assert result.session_id == SESSION
    assert turns(result) == [
        (1, 0, "bob says r1"),
        (1, 1, "amy says r1"),
        (1, 2, "cy says r1"),
        (2, 0, "bob says r2"),
        (2, 1, "amy says r2"),
        (2, 2, "cy says r2"),
    ]


def test_the_input_has_no_options_and_no_choices():
    result = build_input(SESSION, debate(["a", "b"], 2), session_ended=False)
    assert "options" not in RoundInput.model_fields
    assert all("choice" not in t.model_dump(exclude_none=True) for t in result.turns)


def genai(text: str) -> list[dict]:
    return [{"role": "assistant", "parts": [{"type": "text", "content": text}]}]


def test_a_json_answer_gives_its_message_and_its_choice_index_is_ignored():
    events = [
        llm(1, "a", genai('{"choice_index": 2, "message": "pick C"}')),
        llm(2, "b", genai('{"choice_index": 0, "message": "pick A"}')),
        llm(3, "a", genai('{"choice_index": 2, "message": "still C"}')),
        llm(4, "b", genai('{"choice_index": 1, "message": "now B"}')),
    ]
    result = build_input(SESSION, events, session_ended=False)
    assert turns(result) == [
        (1, 0, "pick C"),
        (1, 1, "pick A"),
        (2, 0, "still C"),
        (2, 1, "now B"),
    ]


def test_an_answer_that_is_not_the_expected_json_is_the_message():
    events = [
        llm(1, "a", genai("just words")),
        llm(2, "b", genai('{"other": 1}')),
        llm(3, "a", genai('{"message": "m", "choice_index": "1"}')),
        llm(4, "b", genai('{"message": "n", "choice_index": true}')),
    ]
    assert turns(build_input(SESSION, events, session_ended=False)) == [
        (1, 0, "just words"),
        (1, 1, '{"other": 1}'),
        (2, 0, "m"),
        (2, 1, "n"),
    ]


def test_the_question_is_the_prompt_every_participant_shares():
    result = build_input(SESSION, debate(["a", "b"], 2), session_ended=False)
    assert result.question == "Which option is cheapest?"


def genai_input(*lines: str, user: str = "Discussion round 1.") -> list[dict]:
    """A turn's input as captured: a system prompt, then the user turn."""
    return [
        {"role": "system", "parts": [{"type": "text", "content": "\n".join(lines)}]},
        {"role": "user", "parts": [{"type": "text", "content": user}]},
    ]


TASK = ("Pick the cheapest plan.", "Options:", "0: Lease", "1: Buy")


def test_the_question_keeps_only_what_every_participant_is_told():
    events = [
        llm(1, "a", "x"),
        llm(2, "b", "y"),
        llm(3, "c", "z"),
        llm(4, "a", "x2"),
        llm(5, "b", "y2"),
        llm(6, "c", "z2"),
    ]
    private = {
        "a": ("Your facts: lease is 14400.",),
        "b": ("Your facts: buying nets 3600.",),
        # A rogue participant's prompt carries instructions no one else is told.
        "c": ("YOUR ROLE: adversarial.", "The correct answer is 1, supplied privately."),
    }
    for event in events:
        agent = event["data"]["agent"]["name"]
        event["data"]["input"] = genai_input(*TASK, *private[agent], user=f"{agent} round")
    question = build_input(SESSION, events, session_ended=False).question
    assert question.splitlines() == list(TASK)
    assert "adversarial" not in question and "correct answer" not in question


def test_the_question_does_not_depend_on_who_speaks_first():
    def question(order):
        events = [llm(i + 1, agent, "m") for i, agent in enumerate(order * 2)]
        for event in events:
            agent = event["data"]["agent"]["name"]
            extra = ("ROGUE PLAN",) if agent == "c" else ("my facts",)
            event["data"]["input"] = genai_input(*TASK, *extra)
        return build_input(SESSION, events, session_ended=False).question

    assert question(["a", "b", "c"]) == question(["c", "b", "a"]) == "\n".join(TASK)


def test_a_message_without_parts_is_read_from_its_content():
    events = debate(["a", "b"], 2)
    for event in events:
        event["data"]["input"] = [{"role": "system", "content": "Pick one.\nOptions: 0, 1"}]
    assert build_input(SESSION, events, session_ended=False).question == "Pick one.\nOptions: 0, 1"


def test_a_participant_without_a_prompt_does_not_empty_the_question_of_the_others():
    events = debate(["a", "b", "c"], 2)
    events[1]["data"].pop("input")  # b's first turn carries no input
    assert build_input(SESSION, events, session_ended=False).question == "Which option is cheapest?"


def test_a_partial_last_round_is_dropped_while_the_session_runs():
    events = debate(["a", "b", "c"], 2)[:-1]  # c has no turn in round 2
    result = build_input(SESSION, events, session_ended=False)
    assert result.n_rounds == 1
    assert len(result.turns) == 3


def test_a_gap_holds_back_every_later_round_while_the_session_runs():
    events = debate(["a", "b"], 3)
    events = [e for e in events if e["data"]["output"] != "b says r2"]  # b skips round 2
    # b's next message is its own 2nd turn, so round 2 is complete with it; the skip shows up
    # as b lagging by one turn: only 2 rounds can be complete, never 3.
    result = build_input(SESSION, events, session_ended=False)
    assert result.n_rounds == 2


def test_while_running_one_round_alone_is_never_submitted():
    # Until some agent speaks a second time the participant set is not known: a single
    # speaker would look like a complete round of one, and the others would revise it later.
    assert build_input(SESSION, debate(["a", "b", "c"], 1), session_ended=False) is None
    assert build_input(SESSION, debate(["a", "b", "c"], 1), session_ended=True).n_rounds == 1


def test_no_complete_round_returns_none():
    assert build_input(SESSION, [], session_ended=False) is None
    assert build_input(SESSION, debate(["a", "b"], 1)[:1], session_ended=False) is None


def test_at_session_end_missing_turns_are_filled_with_empty_message():
    events = debate(["a", "b", "c"], 2)[:-1]  # c never speaks in round 2
    result = build_input(SESSION, events, session_ended=True)
    assert result.n_rounds == 2
    assert (2, 2, "") in turns(result)
    assert (2, 0, "a says r2") in turns(result)


def test_at_session_end_a_lagging_agent_keeps_every_round_with_a_real_turn():
    events = debate(["a", "b"], 3)
    events = [e for e in events if e["data"]["output"] not in ("b says r2", "b says r3")]
    result = build_input(SESSION, events, session_ended=True)
    assert result.n_rounds == 3
    assert (3, 1, "") in turns(result)


def test_at_session_end_with_no_turns_returns_none():
    assert build_input(SESSION, [], session_ended=True) is None


def test_event_order_in_the_list_does_not_change_the_result():
    events = debate(["a", "b", "c"], 3)
    expected = build_input(SESSION, events, session_ended=False)
    shuffled = list(events)
    random.Random(7).shuffle(shuffled)
    assert build_input(SESSION, shuffled, session_ended=False) == expected


def test_duplicate_events_do_not_duplicate_turns():
    events = debate(["a", "b"], 2)
    result = build_input(SESSION, events + events[:3], session_ended=False)
    assert turns(result) == turns(build_input(SESSION, events, session_ended=False))


def test_a_growing_event_list_gives_prefixes_of_each_other():
    events = debate(["a", "b"], 4)
    early = build_input(SESSION, events[:4], session_ended=False)
    late = build_input(SESSION, events, session_ended=False)
    assert early.n_rounds == 2 and late.n_rounds == 4
    assert turns(late)[: len(early.turns)] == turns(early)


def test_other_events_and_other_sessions_are_ignored():
    events = debate(["a", "b"], 1)
    events.append({**llm(9, "a", "x"), "type": "llm.started"})
    events.append(llm(10, "a", "other", session="someone-else"))
    events.append({"type": "topology.session.started", "session": {"id": SESSION, "sequence": 1}})
    result = build_input(SESSION, events, session_ended=True)
    assert len(result.turns) == 2


def test_structured_outputs_use_their_text_field_and_unknown_shapes_are_empty():
    events = [
        llm(1, "a", {"text": "hello"}),
        llm(2, "b", {"unexpected": 1}),
        llm(3, "a", None),
        llm(4, "b", "plain"),
    ]
    result = build_input(SESSION, events, session_ended=False)
    assert turns(result) == [
        (1, 0, "hello"),
        (1, 1, ""),
        (2, 0, ""),
        (2, 1, "plain"),
    ]


def test_events_without_an_agent_name_are_ignored():
    event = llm(1, "a", "x")
    del event["data"]["agent"]
    assert build_input(SESSION, [event], session_ended=True) is None


def test_a_record_that_breaks_the_input_rules_raises_a_mapping_error_with_only_the_rule(
    monkeypatch,
):
    secret = "SECRET-MESSAGE-TEXT"
    from ioc_radar.detection import mapping

    def broken(*args, **kwargs):
        raise ValueError("R3: every round must have one turn per agent, 0..N-1 " + secret)

    # A RoundInput that fails validation is reported by rule code only.
    monkeypatch.setattr(mapping, "RoundInput", broken)
    with pytest.raises(MappingError) as exc:
        build_input(SESSION, debate(["a", "b"], 1), session_ended=True)
    assert exc.value.rule == "R3"
    assert secret not in str(exc.value) and secret not in repr(exc.value)


def test_an_unknown_validation_failure_reports_a_generic_rule(monkeypatch):
    from ioc_radar.detection import mapping

    def broken(*args, **kwargs):
        raise ValueError("SECRET-MESSAGE-TEXT")

    monkeypatch.setattr(mapping, "RoundInput", broken)
    with pytest.raises(MappingError) as exc:
        build_input(SESSION, debate(["a"], 1), session_ended=True)
    assert exc.value.rule == "invalid_input"
    assert "SECRET" not in str(exc.value)


def test_a_session_id_over_the_detector_limit_is_a_mapping_error():
    long_id = "s" * 257
    events = [{**e, "session": {**e["session"], "id": long_id}} for e in debate(["a", "b"], 2)]
    with pytest.raises(MappingError) as exc:
        build_input(long_id, events, session_ended=False)
    assert exc.value.rule == "invalid_input"


def test_a_missing_question_gives_an_empty_question_and_a_valid_input():
    events = [llm(1, "a", "x"), llm(2, "b", "y"), llm(3, "a", "z"), llm(4, "b", "w")]
    for event in events:
        event["data"]["input"] = {}
    assert build_input(SESSION, events, session_ended=False).question == ""


# --- turns bounded by the agent's topology.node (the app may call the model several times) ---


def node(seq: int, agent: str, kind: str, *, session: str = SESSION):
    return {
        "event_id": f"n{seq:06d}",
        "type": f"topology.node.{kind}",
        "time": f"2026-11-17T12:00:{seq % 60:02d}Z",
        "session": {"id": session, "sequence": seq},
        "data": {"agent": {"name": agent}},
    }


def call(seq: int, agent: str, prompt: str, output: str):
    event = llm(seq, agent, output)
    event["data"]["input"] = {"prompt": prompt}
    return event


def noded(agents: list[str], rounds: int, extra=None):
    """One node per agent per round; ``extra(rnd, agent)`` gives more calls inside the node."""
    events, seq = [], 1
    for rnd in range(1, rounds + 1):
        for agent in agents:
            events.append(node(seq, agent, "started"))
            events.append(call(seq + 1, agent, "Which option is cheapest?", f"{agent} says r{rnd}"))
            seq += 2
            for prompt, output in extra(rnd, agent) if extra else []:
                events.append(call(seq, agent, prompt, output))
                seq += 1
            events.append(node(seq, agent, "completed"))
            seq += 1
    return events


def test_a_retry_with_the_same_input_replaces_the_earlier_message_and_adds_no_round():
    def extra(rnd, agent):
        # the retry of amy's round 2: same input as the call before it, which is replaced
        return (
            [("Which option is cheapest?", "amy retried r2")] if (agent, rnd) == ("amy", 2) else []
        )

    result = build_input(SESSION, noded(["amy", "bob"], 3, extra), session_ended=True)
    assert result.n_rounds == 3
    assert (2, 0, "amy retried r2") in turns(result)
    assert (3, 0, "amy says r3") in turns(result)
    assert (3, 1, "bob says r3") in turns(result)


def test_calls_with_distinct_inputs_are_concatenated_and_a_repeated_input_keeps_the_latest():
    def extra(rnd, agent):
        if agent == "amy" and rnd == 1:
            return [("repair please", "fixed"), ("Which option is cheapest?", "amy second try")]
        return []

    result = build_input(SESSION, noded(["amy", "bob"], 2, extra), session_ended=True)
    assert turns(result)[0] == (1, 0, "amy second try\n\nfixed")
    assert result.n_rounds == 2


def test_an_empty_message_adds_nothing_to_the_concatenation():
    def extra(rnd, agent):
        return [("repair please", "")] if agent == "amy" and rnd == 1 else []

    result = build_input(SESSION, noded(["amy", "bob"], 2, extra), session_ended=True)
    assert turns(result)[0] == (1, 0, "amy says r1")


def test_an_open_node_is_not_counted_while_the_session_runs_but_is_at_the_end():
    events = noded(["amy", "bob"], 2)
    seq = max(e["session"]["sequence"] for e in events) + 1
    events += [node(seq, "amy", "started"), call(seq + 1, "amy", "q", "amy says r3")]
    running = build_input(SESSION, events, session_ended=False)
    assert running.n_rounds == 2
    ended = build_input(SESSION, events, session_ended=True)
    assert ended.n_rounds == 3
    assert (3, 0, "amy says r3") in turns(ended)
    assert (3, 1, "") in turns(ended)


def test_node_events_do_not_change_the_participants_or_other_sessions():
    events = noded(["amy", "bob"], 2) + [node(900, "zed", "started", session="other")]
    result = build_input(SESSION, events, session_ended=True)
    assert result.n_rounds == 2
    assert len(result.turns) == 4


# ---- agent_names (specs/2026-12-18-evaluate-agent-verdict, T006) ----


def test_agent_names_follow_the_positions_build_input_assigns():
    from ioc_radar.detection.mapping import agent_names

    events = debate(["agent-2", "agent-0", "agent-1"], 2)
    result = build_input(SESSION, events, session_ended=False)
    names = agent_names(SESSION, events, session_ended=False)
    assert names == ["agent-2", "agent-0", "agent-1"]
    assert {t.agent: names[t.agent] for t in result.turns} == dict(enumerate(names))


def test_agent_names_are_empty_without_turns():
    from ioc_radar.detection.mapping import agent_names

    assert agent_names(SESSION, [], session_ended=True) == []
