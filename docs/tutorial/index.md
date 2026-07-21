# Tutorials

Hands-on guides for driving `bikescore-app`.

- **[Web UI walkthrough](web-ui-walkthrough.md)** — acquire data, launch a run, watch it
  complete, and read the results/map — all from the browser.

For the algorithm-authoring tutorials (customizing stress rules, adding destinations, reading
the LTS network), see the [core `bikescore` documentation](https://github.com/bright-fakl/bikescore):
the app drives the same algorithm, so those apply once you have a run.

The quickest end-to-end path from the command line:

```bash
uv run bikescore city new "Aspen, Colorado"     # scaffold a city project
uv run bikescore dataset acquire --city aspen-colorado
uv run bikescore run new --city aspen-colorado  # full pipeline; cached stages reused
uv run bikescore export bundle bna --city aspen-colorado --to exports/
```
