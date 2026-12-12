# Use of AI tools and relation to other work

## AI tools

| tool | used for |
|---|---|
| **qwen3:8b** (local, via Ollama) | the system's own model: extraction in Part 1 and the agent in Part 2 |
| **Claude Code** (Anthropic), as a coding assistant | writing and refactoring code, tests and documentation; reading the paper together with me to draft the hand-verified table and the test set; debugging (Ollama context and thinking settings, MCP 2.x API) |

I designed the project, checked the work, and am responsible for it. In particular:
- The **verified deployment table** (`scripts/build_deployments.py` → `data/deployments.csv`) was drafted with
  Claude Code from the paper, before the LLM extraction was run. Every change to the paper's values is listed with
  its evidence in `data/corrections.csv`. Where possible the evidence is a check against the annotations (for
  example, sample rate vs. the highest annotated frequency).
  **Checked twice on 12 December 2026:** by hand by me, and separately with Claude Code, which compared every
  correction and label again with the paper text and with the annotations. All 17 corrections hold; the gaps found
  are listed in DATA.md.
- The **test set** answers are computed with pandas from `Annotations.csv` (`scripts/make_testset.py`), not
  written by hand or by an LLM. The trap and control verdicts follow the rules stated in the paper; 12 of the 14
  (all that can be written as a split; t05 and t09 cannot) were also confirmed with `check_split`.
- The **error analysis** of the first evaluation run and the resulting changes (iteration 2, see REPORT.md) were
  done together with Claude Code. Because the main test set was used for that analysis, a **held-out set**
  (`scripts/make_heldout.py`, 20 items) was drafted with Claude Code only after the iteration-2 agent was frozen;
  its answers are again computed with pandas, and every trap and control verdict that can be written as a split
  was confirmed with `check_split`. Nothing was changed after the held-out results were seen.

## Relation to the Önlab project

As requested by the lecturer ("világosan különüljön el az önálló labor munkájától", i.e. keep it clearly separate
from the independent-lab work), this homework is separate from my Önlab project ([repository](https://github.com/beno7o/Deep-Learning-for-Generalizable-Cetacean-Bioacoustic-Monitoring)), which trains audio models on the
same dataset:
- separate repository, code and environment; no Önlab code is imported or copied;
- the deployment table, annotation rules and split checks were written from the paper and the CSV, not copied;
- at the planning stage (6 December) the Önlab's DCLDE README section, `rules.py` and the first rows of its
  deployment table were looked at once, to decide how to keep the projects apart;
- the Önlab outputs are compared only once, at the end, by `scripts/compare_onlab.py` (read-only; `rules.py` is
  parsed with `ast`, not executed). Nothing in this repo was changed because of that comparison.

Shared with the Önlab: the public dataset itself (`Annotations.csv`) and the topic. The homework adds the LLM parts
(extraction, MCP tools, agent, guardrails, evaluation, tracing), which the Önlab does not have.

## Course material

The agent loop, the evaluation with a baseline, and the tracing setup follow the patterns from the course lectures
(tool integration with MCP, observability with Arize Phoenix). No course scaffold code was copied.
