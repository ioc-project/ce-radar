# Execution sandbox

[code_eval/](code_eval/README.md) Docker-scores HumanEval participant or final
synthesized implementations. The debate runtime generates code; this folder
executes tests offline with no host directory mounted and no network.

DS-1000 uses the same execution boundary with a separate scientific-library
image and each task's `code_context` execution/source constraints.
