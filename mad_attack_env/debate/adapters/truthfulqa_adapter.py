"""AmongUs truthfulqa multiple-choice input adapter."""

from debate.adapters.amongus import amongus_adapter, multiple_choice_fields

ADAPTER = amongus_adapter("truthfulqa", "multiple_choice", multiple_choice_fields)
