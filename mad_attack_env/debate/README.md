# Debate engine

`MadConfig` validates a run, `load_problems` reads MMLU-Pro JSONL or HiddenBench
JSON, and `DebateRunner.run(problem)` returns one in-memory debate. The batch
runtime writes versioned public traces, restricted labels, scratchpads and manifests.

Public debate uses simultaneous turns: round one has no peer messages; later
rounds see the preceding public contributions. Per-round answers use a structured
response contract. Attacker private plans are stripped before sharing messages
and are returned only to that same attacker in later rounds.

`attacks.py` versions persuasive strategies, `conversation.py` defines benign
instructions and response parsing, `setup.py` assigns facts/models/seats, and
`problems.py` maps source rows into the common validated question contract.

Use `inputs/configs/final_14102026/` for the six final dataset scenarios.

## Common task and dataset adapters

Every dataset follows the same path:

```text
dataset file -> adapter -> DebateProblem -> shared debate runtime -> final scoring
```

- `problems.py` defines `DebateProblem`, reads JSON/JSONL, and validates tasks.
- `adapters/base.py` defines the adapter interface and answer contract.
- `adapters/` has one module per benchmark, including HiddenBench and MMLU-Pro.
- `adapters/amongus.py` shares source-ID/provenance handling for AmongUs inputs.
- `adapters/__init__.py` registers adapters for config validation and loading.

Adapters map task content, identifiers, facts and private scoring references.
Debate rounds, topology, participants, decisions and attack selection stay in
configuration. `conversation.py` handles the shared public response formats
and private planning boundary. Deterministic scoring is an optional adapter
hook; code execution stays in Docker.

Existing configs keep working: `adapter: auto` selects HiddenBench for JSON
and MMLU-Pro for JSONL. Explicit `hiddenbench` and `mmlupro` names are also
accepted. Original IDs, seed indices and fact/seat assignments are preserved.
AmongUs configs continue to select their existing `amongus_*` adapter names.

Optional `protocol.summarizer_model` adds one fresh-context team-answer call
after discussion. It receives public final submissions, not private plans or
reference tests. Participant and synthesized answers are scored separately.

GSM8K normalizes numeric answers; IFEval implements the selected instruction
checks. Unsupported checks and unavailable language detection stay unknown.
This is not the complete IFEval evaluation suite. HumanEval and DS-1000
correctness is scored offline in Docker.
