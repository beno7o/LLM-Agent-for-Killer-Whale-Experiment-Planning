# LLM Agent for Planning Reliable Experiments on a Killer Whale Sound Dataset

Mid-term project, *Integrated Large Language Models* (BMEVIMIMSMB002), BME VIK, 2026/27/1.

The DCLDE 2027 killer whale dataset (Palmer et al. 2025) has about 207k annotations from 10 providers and 32
hydrophone deployments, recorded at 16–256 kHz. The facts you need to use it correctly are split between an
annotation CSV and a long paper: which deployments recorded the same encounters, which providers labelled every
killer whale call and which only reviewed detector output, which labels have no time stamps. The typical mistakes
are leaky splits (the same encounter in train and test) and unannotated audio from weakly labelled deployments
used as "no killer whale" negatives.

This project builds a local LLM agent that answers questions about the dataset and plans
**deployment-held-out** experiments, and checks that they are safe:

1. **Part 1, extraction:** the LLM reads the paper and fills in the deployment table (hydrophone, sample rate,
   how completely each class was annotated, ...). It is scored field by field against a hand-verified table.
   The verification itself needed 17 corrections to the paper's Table 1 and found several text/table conflicts ([DATA.md](DATA.md)).
2. **Part 2, agent:** an MCP server with four read-only tools over the annotations, plus guardrails in code. The
   same model is evaluated with tools, without tools, and with the data table pasted into the prompt, on 34 test
   items, then improved once from an error analysis and re-checked on 20 held-out items written afterwards
   ([REPORT.md](REPORT.md)).

Everything runs locally with Ollama (`qwen3:8b`); no paid API is used.

```
 user (CLI) / evaluate.py
        |  question
        v
   agent.py  --- OpenAI-compatible chat --->  Ollama: qwen3:8b, 8k context, thinking off
        |   tool calls over MCP (stdio)                 |
        v                                               | OpenTelemetry traces
   server.py (MCP, 4 read-only tools)                   v
        |                                          Arize Phoenix
   tools.py ---> data/dclde.sqlite (read-only): annotations + hand-verified deployments

 guardrails (agent.py): tool arguments are validated against the tool schemas;
                        an answer must rest on tool calls, covering every deployment the question names;
                        a split in the answer is run through check_split before it is returned;
                        every number in the answer must appear in a tool result
```

## Tools

| tool | what it returns |
|---|---|
| `deployment_summary(name?)` | no name: table of all deployments; a deployment: its details (site, sample rate, usable bandwidth, dates, counts, caveats); a provider (code or full name), region or site: the table of its deployments |
| `class_counts(datasets?, by=class\|ecotype, include_uncertain, include_file_level)` | usable annotation counts per deployment and class or ecotype (zero counts left out), plus how many uncertain, file-level and zero-length labels there are and whether they were counted |
| `annotation_notes(dataset)` | how the deployment was annotated (paper evidence), whether its unannotated audio may be used as negatives, related deployments that recorded the same encounters |
| `check_split(train, test, validation?, background_from?, task)` | `passed`, `errors`, `warnings`, counts per side |

`check_split` **errors**:
- a deployment or sound file is on two sides;
- deployments on different sides recorded killer whales in the same hours in the same region (the same encounter);
- background negatives come from weakly labelled deployments, or from deployments that are not in the split;
- the test side has no positives or no negatives;
- an ecotype appears in test but not in train;
- deployment names are unknown (with suggestions, never a silent guess).

**Warnings**:
- re-deployments at the same site;
- background from deployments where only pulsed calls are complete;
- small test deployments;
- low bandwidth;
- excluded labels;
- PAMGuard detection data (harmonics counted separately).

## Setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install -e .
ollama pull qwen3:8b
ollama create qwen3-8b-ctx8k -f ollama/Modelfile   # same weights, 8k context (default 4k truncates silently)
copy .env.example .env                              # set DCLDE_ANNOTATIONS to your Annotations.csv
.venv\Scripts\python -m dclde_agent.db              # CSV -> data/dclde.sqlite
```

The parsed paper is in the repo. To re-create it, run `python scripts/fetch_paper.py`, then
`python scripts/build_deployments.py` and `python -m dclde_agent.db`.

## Usage

```powershell
# CLI demo (interactive without a question)
.venv\Scripts\python -m dclde_agent.agent "Can I train on HaroStraitNorth and test on HaroStraitSouth?"
.venv\Scripts\python -m dclde_agent.agent --condition no_tools "..."      # baseline

# MCP server on its own, for any MCP client
.venv\Scripts\python -m dclde_agent.server

# Part 1: extraction + scoring (two prompt variants)
.venv\Scripts\python -m dclde_agent.extract --variant direct
.venv\Scripts\python -m dclde_agent.extract --variant evidence

# Part 2: evaluation (resumable; results/eval/v2 by default)
.venv\Scripts\python -m dclde_agent.evaluate [--conditions tools no_tools docs] [--trace]
.venv\Scripts\python -m dclde_agent.evaluate --testset data\testset_heldout.jsonl --out results\eval\heldout

# tracing: start Phoenix, then add --trace (UI at http://localhost:6006)
.venv\Scripts\python -m phoenix.server.main serve

# tests (no LLM needed: the agent loop is tested with a scripted fake model)
.venv\Scripts\python -m pytest
```

## Results

Details, error analysis and limitations: [REPORT.md](REPORT.md). Raw outputs are in `results/`.

**Part 1, extraction from the paper (32 rows):**
- Table fields match the paper 99.7 % (including all of its errors, which the model never flags) and the verified
  table 95.6 %.
- Fields that must be read from the prose (annotation completeness, detector pre-selection, ...) match only
  65 %. Quoting the evidence first does not change this (65.6 %).

**Part 2, accuracy of the same model (`qwen3:8b`) under three conditions:**

| | tools (agent v2) | data table in the prompt | no tools |
|---|---|---|---|
| main set, 34 items (used for the error analysis) | **79 %** | 53 % | 32 % |
| held-out set, 20 items (written after v2 was frozen) | **80 %** | 40 % | 30 % |
| splits that pass the checker (both sets) | 5/8 | 2/8 | 0/8 |

The agent beats both baselines on both sets (paired exact McNemar test, p < 0.025). The first version of the agent scored
65 % / 60 %. Its error analysis led to a simpler tool interface and more guardrails, which cut failed tool calls
from 59 to 8.

## Relation to the Önlab project

My Önlab ("independent lab") project ([separate repository](https://github.com/beno7o/Deep-Learning-for-Generalizable-Cetacean-Bioacoustic-Monitoring)) trains audio models on this dataset. As the course requires, this homework
is a separate piece of work: a separate repository with its own code, its own data layer and its own deployment
table. It does not import any Önlab code or Önlab results. The reference deployment table was rebuilt by hand from
the paper instead of being copied. The Önlab's notes, rules and the first rows of its table were looked at once
during planning, to decide how to keep the projects apart. They were compared with the homework **only once, at the
end**, as an answer key (`scripts/compare_onlab.py` → [results/onlab_comparison.md](results/onlab_comparison.md)).
See [AI_USAGE.md](AI_USAGE.md).

## Repository layout

```
src/dclde_agent/   config, db (SQLite), paper (parsed paper), llm (Ollama client), extract (Part 1),
                   tools, server (MCP), agent (loop, guardrails, tracing, CLI), evaluate
scripts/           fetch_paper, build_deployments (hand verification), make_testset, make_heldout, compare_onlab
data/              deployments.csv (verified), corrections.csv, testset.jsonl, testset_heldout.jsonl, paper/
results/           extraction/{direct,evidence}/, eval/{v1,v2,heldout,heldout_v1}/, onlab_comparison.md, run logs
tests/             tools vs. pandas, guardrails, agent loop with a fake model, scoring
ollama/Modelfile   8k-context variant of qwen3:8b
```

Data: DCLDE 2027 (NCEI) and Palmer et al. 2025, *Scientific Data* (CC BY 4.0); see [DATA.md](DATA.md).
