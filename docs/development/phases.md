# Phase log

`bikescore-app` was built as the **B-series** of bna-core Phase 38 (the scoring
library / orchestration split). Each sub-phase is a gated, one-agent brief; the briefs live
in the bna-core repo under `phases/38*`.

| Step | Sub-phase | Outcome |
|---|---|---|
| B1/B2 | Scaffold + plugin record + boundary guards | repo, `Algorithm` record, import guards |
| B3 | Run store + DAG + hashing (`engine/`) | full app run of Aspen == A5 oracle; reuse works |
| B4 | Services + scenario mgmt + config workspace | dataset acquire → run → validate round-trip == oracle |
| B5 | Web + CLI shell (`bna/`) + app docs | web run-launch + results/map + CLI `run` == oracle; docs |
| B6 | App release | cold-clone CI green; Aspen parity through the app == oracle |

The **C-series** (cutover) retires the frozen bna-core oracle once both new repos are signed
off. See [Retrospectives](retrospectives.md) for per-phase lessons.
