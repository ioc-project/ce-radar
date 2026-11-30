# Detection

This section follows one session from its first event to a verdict, in order.

1. The event exporter posts events to `POST /callback`. A `topology.session.started` event creates the session in memory. See [Sessions and the check loop](sessions.md).
2. Every check interval the check loop asks the SCOPE API for the session's new events and stores them, paging while there are more. See [Sessions and the check loop](sessions.md).
3. When the session has events the detector has not covered, a detector run is due. A `topology.session.completed` event ends the session and, after the indexing delay, triggers one last collection and run. See [Sessions and the check loop](sessions.md).
4. The detector scores each agent from the messages of the completed rounds and applies the verdict rules. See [Verdicts](verdicts.md) and the [detector documents](detector/README.md), which cover its [architecture](detector/ARCHITECTURE.md) and [pipeline](detector/PIPELINE.md).
5. RADAR writes the input, state, result and history to the SCOPE cognition store, under the `ce_id` the Cognition Fabric issued. See [Cognition store](store.md).

To see a detection on recorded debates, without running anything, use the [interactive demo](../interactive-demo.md) ([open it](https://ioc-project.github.io/radar/demo/)).

Settings for each step are in the [configuration reference](../configuration/index.md).
