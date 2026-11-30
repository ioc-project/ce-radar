# Archived configurations

## Inputs

This directory is reference-only. Its retired YAML files are not accepted by
the current MAD runtime and should not be used as experiment inputs.

## Outputs

This archive generates no artifacts. Use active configurations under
`../../configs/mmlu-pro/` or `../../configs/hiddenbench/`, which generate public
`mad-public-trace/v1` records and restricted evaluator artifacts under the
configured MAD output root.

This directory preserves the MMLU-Pro and HiddenBench configurations from
`main` for reference. They use the retired configuration schema and are not
runnable by the current MAD runtime.

Their original datasets may no longer be bundled. Use the active configurations
under `../../configs/mmlu-pro/` and `../../configs/hiddenbench/` for current
runs.
