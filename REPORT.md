# LLM Agent for Planning Reliable Experiments on a Killer Whale Sound Dataset

Mid-term project report, *Integrated Large Language Models* (BMEVIMIMSMB002), 2026/27/1.
Code, data layer and raw outputs: this repository ([README.md](README.md), [DATA.md](DATA.md)).

## Summary

**Objective.** The DCLDE 2027 killer whale dataset (207,574 annotations, 32 hydrophone deployments) is easy to misuse: some deployments recorded the same encounters, and some providers only reviewed detector output, so naive splits leak and unannotated audio is not a safe negative. Goal: a local LLM system that answers questions about the data and plans safe train/test splits.

**Core idea.** qwen3:8b (Ollama, 8 GB GPU) acts as an agent with four read-only MCP tools over a hand-verified deployment table and the annotations. A split checker encodes the dataset's rules in code; guardrails send ungrounded or failing answers back to the model. Traced in Arize Phoenix.

**Results.** Extracting the table from the paper, the LLM copied it almost perfectly, errors included (99.7 %), but read the labels from the text only 65 % correctly. The agent answered 79 % of 34 test items and 80 % of 20 held-out items, vs. 53/40 % with the table in the prompt and 32/30 % without data (McNemar p < 0.025).

## 1. Problem

The DCLDE 2027 killer whale dataset (Palmer et al. 2025) has 207,574 annotations from 10 providers and 32
hydrophone deployments. Using it correctly needs facts that are scattered across a 48 MB annotation CSV and a
long data paper:
- which deployments recorded the same encounters;
- which providers labelled every killer whale call and which only reviewed detector output;
- which labels have no time stamps;
- which audio is low-pass filtered.

The two typical mistakes are:
- **leaky splits:** the same encounter ends up in both train and test;
- **false negatives:** unannotated audio from weakly labelled deployments is used as "no killer whale" examples.

Goal: a small local LLM system that (1) builds the deployment table from the paper and (2) answers questions and
plans deployment-held-out splits that are checked in code. It also measures how much the tools and guardrails
help compared with the same model without them.

Everything runs locally: `qwen3:8b` on Ollama, an 8 GB laptop GPU, no paid API.

## 2. Data, and what the verification found

The reference **deployment table** (`data/deployments.csv`) was built by hand from Table 1 and the Methods text of
the paper. Every change is logged in `data/corrections.csv`, and where possible checked against the annotations.
It was finished **before** any LLM extraction was run. Details are in [DATA.md](DATA.md). The main findings:

- **Table 1 needed 17 corrections.** Most important:
  - five dataset names do not match the CSV;
  - LimeKiln's sample rate is printed as 150 kHz, but the annotations reach 125 kHz, which is impossible below 250 kHz;
  - a missing minus sign on a longitude;
  - a wrong total;
  - a wrong recorder serial;
  - a wrong depth;
  - spelling errors.
- **The text and Table 1 disagree** in further places. Examples: BoundaryPass is given as 96 vs. 128 kHz;
  BarkleyCanyon's depth as 40 vs. 168 m; for ONC the provider section says whistles were completely annotated,
  while Technical Validation says only pulsed calls were considered. These values were kept, and the conflict is
  explained in the `notes` or `evidence` column.
- **Table 2 has swapped columns** for two pairs of deployments. The tools therefore count from the CSV only.
- **Same encounters on different deployments**, found as shared killer-whale UTC hours within a region:
  - HaroStraitNorth–HaroStraitSouth (54 h);
  - orcasound_lab with HaroStraitNorth, HaroStraitSouth and LimeKiln (3 h each);
  - StrGeoN1–StrGeoS2 (2 h).
- **Counting rules:** 841 uncertain killer whale labels, 668 file-level labels without times and 23 zero-length
  annotations are not counted as usable examples.

The **test sets** are described in §5.1.

## 3. Part 1: LLM extraction of the deployment table

**Method.** For each of the 32 rows of Table 1, `qwen3:8b` gets three inputs:
- the provider's Methods section;
- the Technical Validation section;
- the table row (about 2,300 prompt tokens).

It returns one JSON object under schema-constrained decoding. There are two kinds of fields:
- **12 table fields** (name, location, coordinates, depth, sample rate, recorder, dates, ...), to be copied from the row;
- **5 text fields**, to be read from the prose:
  - `kw_annotation`: complete / pulsed_calls_only / weak;
  - `other_annotation`;
  - `uncertain_kw`;
  - `detector_preselected`;
  - `lowpass_khz`.

Two prompt variants were compared:
- **direct:** the labels are given straight away;
- **evidence:** before each text field the model must copy the sentence that decides it. The schema puts the
  quote before the label, so it is generated first.

Each field is scored against the hand-verified table. For table fields, a value that differs from the reference
but equals what the paper prints is counted separately as a copied paper error.

| | direct | evidence |
|---|---|---|
| table fields matching the verified table (384 cells) | 95.6 % | 95.3 % |
| table fields matching what the paper prints | 99.7 % | 99.5 % |
| text fields matching the verified table (160 cells) | **65.0 %** | **65.6 %** |
| `kw_annotation` / `other_annotation` / `uncertain_kw` / `detector_preselected` / `lowpass_khz` | 19 / 15 / 28 / 12 / 30 of 32 | 22 / 10 / 32 / 11 / 30 of 32 |
| invalid JSON | 0 | 0 |

Full tables: `results/extraction/{direct,evidence}/scores.md`.

**Findings**
- **Copying is near perfect, including the errors.**
  - In both variants the model reproduced all 17 corrected Table 1 values exactly as printed. (The score counts one
    of them, `NorthBC` → NorthBc, as correct, because the comparison ignores letter case.)
  - Its own copying mistakes: one in the direct run (a date written as `2021-11,18`), two in the evidence run (the
    same date, and recorder `SoundTrap 6229` instead of 6249).
  - In its `notes` field it flagged none of the paper's errors or text–table conflicts; only 2–3 of the 32 rows
    have any note.

  An LLM extractor is only as correct as its source. The errors were found by checking the paper against the
  annotations, not by reading more carefully.
- **Reading the prose is the hard part (65 %), and the errors are systematic, not random.**
  - `detector_preselected` is answered "false" for most deployments, although e.g. JASCO's text says "Files that
    detected marine mammal signals were selected for human inspection".
  - `other_annotation` is often "none" when the text says other signals were reviewed or "should be considered weak".
  - The two DFO CRP deployments are called "complete", because "all detections ... were reviewed" sounds complete
    unless one infers that calls the detector missed were never labelled. (The DFO WDLP text says "weak" outright,
    and those six rows are right.)
  - Nine reference labels are judgment calls where the paper is unclear or contradicts itself (ONC whistles, DFO
    CRP, the SIMRES filter, the Orcasound low-pass, detector pre-selection for SIO and the Alaska focal follows).
    Even counting all nine in the model's favour, text accuracy stays below 70 % (69.4 % direct, 68.1 % evidence).
- **Quoting the evidence first did not raise accuracy (65.0 → 65.6 %), but it shows why the model fails.**
  - Of the 55 wrong text fields in the evidence run, 29 had no supporting quote ("not stated"): the model did not
    find the sentence.
  - The other 26 quote a relevant sentence and still pick the wrong label: the model found it but drew the wrong
    conclusion. For example, the same JASCO sentence led to `true` for HaroStraitNorth and `false` for
    StraitofGeorgia.
  - 14 fields went from right to wrong between the two variants and 15 from wrong to right. At 8B the prompt
    variant changes *which* fields are wrong more than *how many*.
- **Conclusion for Part 2:** the agent must not read these properties from the paper at run time. They are taken
  from the hand-verified table, and the LLM is used for what it is good at: tool use, planning and explanation.

## 4. Part 2: the agent

```
user (CLI) / evaluate.py
   │
   v
agent.py ──(OpenAI-compatible chat)──> Ollama: qwen3:8b, 8k context, thinking off
   │  tool calls over MCP (stdio)              │ OpenTelemetry
   v                                           v
server.py: 4 read-only tools              Arize Phoenix
   │
   v
SQLite (annotations + verified deployments)
```

**Tools** (MCP server, Python SDK 2.x; all read-only, idempotent, closed-world):

| tool | returns |
|---|---|
| `deployment_summary(name?)` | the table of all deployments, one deployment in detail, or the deployments of a provider / region / site |
| `class_counts(datasets?, by, include_uncertain, include_file_level)` | usable counts per deployment and class or ecotype, plus how many uncertain / file-level / zero-length labels there are |
| `annotation_notes(dataset)` | how the deployment was annotated (with the paper quote), whether its unannotated audio may be used as negatives, related deployments |
| `check_split(train, test, validation?, background_from?, task)` | `passed`, `errors`, `warnings`, counts per side |

`check_split` encodes the dataset's rules in Python.

**Errors:**
- a deployment or sound file on two sides;
- the same encounter on two sides;
- background negatives from weakly labelled deployments, or from deployments outside the split;
- a test side without positives or without negatives;
- an ecotype that is in test but not in train;
- unknown names. These get suggestions; the tool never guesses silently.

**Warnings:**
- re-deployments at the same site;
- pulsed-calls-only background;
- small test sets;
- low bandwidth;
- excluded labels;
- PAMGuard detection data.

**Guardrails in code** (`agent.py`), run on every final answer of the *tools* condition. The problems found go
back to the model, at most 3 times:
1. **Evidence:** the answer must rest on at least one successful tool call, and every deployment named in the
   question must have been passed to a tool.
2. **Split check:** a split proposed in the answer (JSON block) is run through `check_split` with the task the
   model used, and must pass.
3. **Grounding:** every number in the answer must appear in a tool result or in the question. Integers ≤ 10 are
   exempt.

The agent loop also does the following:
- validates tool arguments against the tools' JSON schemas;
- shortens long tool results to about 4,000 characters while keeping them valid JSON;
- stops before the 8k context overflows;
- when it runs out of steps (12) or context, asks once more for a final answer without tools.

**Model settings.** Ollama 0.40, `qwen3:8b`:
- **Context:** a Modelfile variant with an 8,192-token context. The default 4k context silently drops the start
  of longer prompts; 10k or more no longer fits on the 8 GB GPU.
- **Thinking:** off via `reasoning_effort="none"`. The `/no_think` tag is ignored by this Ollama version, and
  thinking made a single answer take about 48 s instead of 2 s.
- **Decoding:** temperature 0, seed 0.

**Observability.** Arize Phoenix receives:
- every LLM call, via the OpenInference OpenAI instrumentor;
- manual AGENT and TOOL spans;
- the MCP SDK's own spans.

Example trace (exported from Phoenix, `docs/phoenix_trace.jpg`). In it, the guardrail rejects a split with weak
background deployments and the model repairs it. The final answer of this run is also the one that revealed the
guardrail gap described in §5.4:

```
agent (35.3 s) "Propose a deployment-held-out split ... whose test set includes Tekteksen"
  ChatCompletion  prompt 1166 tok, completion 19 tok   -> tool_calls
  tool:deployment_summary {"name": null}
  ChatCompletion  prompt 2621 tok, completion 35 tok   -> tool_calls
  tool:class_counts {"by": "ecotype", ...}
  ChatCompletion  prompt 3437 tok, completion 441 tok  -> tool_calls
  tool:check_split {... all 31 others in train and background ...}  -> passed: false
  ChatCompletion  prompt 4937 tok, completion 476 tok  -> stop (answer with a partly fixed split)
  tool:check_split [guardrail]  -> passed: false (5 weak deployments as background)
  ChatCompletion  prompt 5599 tok, completion 153 tok  -> tool_calls
  tool:check_split {... weak deployments removed ...}  -> passed: true
  ChatCompletion  prompt 6226 tok, completion 212 tok  -> stop
```

![Phoenix trace](docs/phoenix_trace.jpg)

## 5. Evaluation

### 5.1 Setup

**Test sets.** All answers were computed with pandas from the CSV, independently of `tools.py`.
- **Main set** (`data/testset.jsonl`), 34 items:
  - 15 questions with a single answer;
  - 10 **traps**: unsafe plans, expected verdict UNSAFE (whether the explanation names the reason is checked with
    keywords and reported, but not scored);
  - 4 **controls**: safe plans, expected SAFE. They catch a model that calls everything unsafe;
  - 5 **split requests**: the answer must contain a split that passes `check_split` and the item's constraints.
- **Held-out set** (`data/testset_heldout.jsonl`), 20 items of the same kinds (10 / 4 / 3 / 3):
  - written only after the iteration-2 agent was frozen;
  - nothing was changed after seeing its results;
  - every trap and control verdict that can be written as a split was confirmed with `check_split`.

**Conditions** (same model, same rules text, same decoding):
- **tools:** the agent;
- **docs:** no tools; the verified deployment table and per-class counts, about 2.7k tokens, are pasted into the
  prompt;
- **no_tools:** no tools and no data.

**Metrics:**
- accuracy per item kind;
- **balanced verdict accuracy:** traps and controls weighted equally, so answering UNSAFE to everything scores
  50 %;
- paired exact McNemar tests between conditions on the same items.

### 5.2 Iteration 1 (main set)

| condition | questions | traps | controls | splits | all | balanced verdicts |
|---|---|---|---|---|---|---|
| tools (v1) | 11/15 | 8/10 | 2/4 | 1/5 | **65 %** | 65 % |
| docs | 7/15 | 9/10 | 0/4 | 2/5 | 53 % | 45 % |
| no_tools | 1/15 | 10/10 | 0/4 | 0/5 | 32 % | 50 % |

Paired tests: tools vs. no_tools 13 : 2 items, p = 0.007; tools vs. docs 9 : 5, p = 0.42.

**Baselines**
- **no_tools** knows nothing about the data:
  - 10 of 15 questions are answered "unknown" or "cannot determine", which is at least honest;
  - the rest are invented, e.g. 1234 for HaroStraitNorth and a deployment "UAF-2027-04";
  - every split uses invented names (`Deployment_001`, `DFO_01`, `HaidaGwaii`);
  - it calls every plan UNSAFE. Its perfect trap score is therefore meaningless: balanced 50 %, i.e. chance.
- **docs** answers simple lookups that are in the table: 7/15. It fails on:
  - everything the table does not contain (uncertain counts, sound files, shared hours);
  - sums over many rows;
  - the background and leakage rules in splits.

  It also rejects all four safe controls.

**Error analysis of tools v1** (12 wrong items; per-item traces in `results/eval/v1/tools.jsonl`):

| failure | items | change in iteration 2 |
|---|---|---|
| deployment names put into the `provider` / `region` filters (35 tool errors in 34 items) | c02, c04, t04, q15 | `deployment_summary(name)`: one argument, resolved as deployment, provider code or full name ("University of Alaska Fairbanks"), region or site; ambiguous partial names get suggestions |
| an invented argument (`include_ecotype`) silently ignored; positional count arrays misread | q06 | arguments validated against the tool schema; counts returned as named fields |
| "how many uncertain / file-level" not answerable when those labels were included | q04, q11 | every `class_counts` result states these counts and whether they were counted |
| answered without any tool call; checked a different plan than the one asked | t05, t04 | evidence guardrail; prompt: "run check_split on exactly that plan" |
| ran out of steps with no answer; placeholder names | s04, s05 | 12 steps, a forced final answer, "never invent names" |
| guardrail checked an ecotype split with detection rules | s03 | the guardrail re-checks with the task the model used |
| **harness bug:** a check_split result was truncated to 4,000 characters, then parsed | s02 (crash) | guardrails use the full result; the model gets a shortened but valid JSON |

The `docs` and `no_tools` prompts and data are unchanged in iteration 2; the docs table is byte-identical. Their
v1 outputs are therefore reused.

### 5.3 Iteration 2

| set | condition | questions | traps | controls | splits | all | balanced verdicts |
|---|---|---|---|---|---|---|---|
| main (34; used for the error analysis, optimistic) | tools v1 | 11/15 | 8/10 | 2/4 | 1/5 | 65 % | 65 % |
| | **tools v2** | 12/15 | 10/10 | 3/4 | 2/5 | **79 %** | 88 % |
| | docs | 7/15 | 9/10 | 0/4 | 2/5 | 53 % | 45 % |
| | no_tools | 1/15 | 10/10 | 0/4 | 0/5 | 32 % | 50 % |
| **held-out (20)** | tools v1 | 5/10 | 3/4 | 2/3 | 2/3 | 60 % | 71 % |
| | **tools v2** | 7/10 | 4/4 | 2/3 | 3/3 | **80 %** | 83 % |
| | docs | 5/10 | 3/4 | 0/3 | 0/3 | 40 % | 38 % |
| | no_tools | 1/10 | 4/4 | 1/3 | 0/3 | 30 % | 67 % |

Paired tests (exact McNemar; "a : b" = items only the first / only the second condition got right):

| comparison | main | held-out |
|---|---|---|
| tools v2 vs. no_tools | 16 : 0, p < 0.001 | 11 : 1, p = 0.006 |
| tools v2 vs. docs | 11 : 2, p = 0.022 | 9 : 1, p = 0.021 |
| tools v2 vs. tools v1 | 7 : 2, p = 0.18 | 5 : 1, p = 0.22 |

On the held-out set, v1 was run from a snapshot of the iteration-1 code (`results/eval/heldout_v1`).

| cost per item (tools) | v1 main | v2 main | v1 held-out | v2 held-out |
|---|---|---|---|---|
| tool calls / failed tool calls (total) | 2.9 / 35 | 2.4 / 5 | 3.6 / 24 | 1.8 / 3 |
| tokens | 7,249 | 7,748 | 7,559 | 5,937 |
| guardrail feedback rounds (total) | 6 | 2 | 3 | 2 |

For comparison: no_tools uses about 400 tokens per item and docs about 3,000. With a free GPU an item takes 1–37 s
(5–6 s on average). The v1 main run took about 40 s per item only because an Önlab training job shared the GPU.

**What the numbers say**
- **Tools vs. no tools.** With tools and guardrails, the same 8B model is far better than without, on both sets:
  - +47 / +50 percentage points over no_tools;
  - +26 / +40 over the table-in-the-prompt baseline.

  All four differences are significant. Where the gain comes from (both sets together, items gained minus lost):
  - over no_tools, mostly from the questions: +17 of +26, i.e. data the model cannot know;
  - over docs, from several kinds: questions +7 (facts the table does not contain, sums over many rows), safe
    controls +5, split requests +3, traps +2.

  Split requests: 5/8 pass with tools v2 vs. 2/8 with docs and 0/8 with no_tools.
- **Iteration 2 vs. iteration 1.**
  - Failed tool calls dropped from 59 to 8 in total.
  - Accuracy went up by 14 points on the main set and 20 points on the held-out set, at fewer tool calls.
  - The per-set improvement is not significant with 20–34 items (p = 0.18 and 0.22). The held-out set shows a
    similar gain, which suggests that the changes were not just fitted to the items that motivated them.
- **Controls catch overcautious models.** Both baselines reject safe plans; the docs baseline rejects all 7.
  Without controls, no_tools would look perfect on traps.

### 5.4 Remaining failures (v2: 7 main + 4 held-out items)

- **Groups are not expanded into deployments** (c04, h_c03, h_q07). For "the six DFO_WDLP deployments" the model
  invented `DFO_WDLP-001` ... instead of looking them up, then judged the safe plan UNSAFE because the names were
  unknown. In h_q07 it passed a region name to `class_counts`, which only accepts deployments, then guessed two
  of the four members.
  *Next fix:* resolve provider / region names in every tool with the same resolver.
- **Parts of the question ignored** (h_q06, h_q08, q06): the provider in "which *Orcasound* deployment", the
  ecotype in an SRKW question answered from per-class counts, an ecotype passed as a deployment name.
- **Leakage constraints in large splits** (s03, s04): both final splits put orcasound_lab on a different side from
  the Haro Strait deployments it shares 3 hours with. s04 also separates HaroStraitNorth and HaroStraitSouth (54 h);
  s03 also takes background from SwanChan (weak) and has OKW only in test. The model loops on lookups, and the
  forced final answer still fails.
  *Next fix:* `check_split` suggests a minimal repair.
- **Stopped without acting** (s05): "Let's call check_split ..." and then no call and no split. A guardrail for
  "split requested but none given" is missing.
- **Wrong tool for a relation question** (q08): `annotation_notes` lists related deployments, but the model used
  `deployment_summary`.
- **A regression caused by a fix** (q13). Leaving zero counts out of `class_counts` made the model think
  BarkleyCanyon's abiotic count was "missing", although the result says "zero counts are left out". v1 had this
  right.
- **Known guardrail gap** (outside the test sets, seen in a traced demo): the model closed its JSON block in the
  middle of a name. `split_from` skips blocks that are not valid JSON, so the guardrail passed the answer. A
  malformed split block should be reported back to the model.

## 6. Comparison with the Önlab project (done once, at the end)

The Önlab project ([repository](https://github.com/beno7o/Deep-Learning-for-Generalizable-Cetacean-Bioacoustic-Monitoring)) trains audio models on the same dataset and has its own hand-made deployment table and rules.
This homework does not import them. They were looked at once during planning (6 December: the Önlab's DCLDE README
section, `rules.py` and the first rows of its deployment table), to decide how to keep the two projects apart;
nothing was copied. `scripts/compare_onlab.py` reads them read-only, once, after everything above was finished
([results/onlab_comparison.md](results/onlab_comparison.md)). Nothing here was changed because of it.

- **Deployment table:** same 32 deployments, and 183 of 224 compared cells are identical. Providers and sample
  rates agree everywhere. The other 41 cells:
  - 38 location or recorder descriptions that differ in wording or detail (`Haro Strait Northbound` vs.
    `Haro Strait (northbound lane)`; Table 1's `Custom` vs. the Orcasound hydrophone models named in the text);
  - one rounding (59.733 vs. 59.73);
  - two depths where the paper contradicts itself:
    - BarkleyCanyon: 40 m in Table 1, 168 m in the text;
    - Tekteksen: 27 m vs. 18 m.

  The homework keeps the Table 1 value with a note; the Önlab used the text. Depth is not used by any check.
- **Which deployments may give background negatives:** 32/32 agree. The homework splits "complete" into complete
  and pulsed_calls_only (allowed with a warning).
- **Same encounters:** the Önlab kept only HaroStraitNorth/HaroStraitSouth together. The homework found four more
  overlapping pairs from the annotations:
  - orcasound_lab with HaroStraitNorth, HaroStraitSouth and LimeKiln;
  - StrGeoN1–StrGeoS2.

  The Önlab's 5-deployment subset does not contain these pairs; holding out each of its deployments in turn
  passes `check_split`.
- **Annotation rules:** the same exclusions. The Önlab additionally drops 18 annotations above 16 kHz because its
  models use 32 kHz audio.

## 7. Limitations

- **Small test sets** (34 + 20 items). One model, one greedy run per item. Differences of a few items are not
  significant.
- **Who wrote what.** The test items, the reference table and the split rules were written by me, with Claude Code
  as an assistant (see [AI_USAGE.md](AI_USAGE.md)). The rules in `check_split` are my reading of the paper, and
  the same rules decide the split scores. A wrong rule would be wrong in both.
- **Coarse explanation scoring.** Whether a trap was *explained* is a keyword check; it is only reported, not
  scored.
- **What the guardrails cover.** They check numbers, splits and tool use, but not names or claims in prose.
  Invented names are caught only when they reach `check_split`.
- **The iteration-2 main-set score is optimistic,** because that set was used for the error analysis. The
  held-out score is the fair one.
- **Speed is hardware-dependent.** Timings depend on whether the GPU is shared; the v1 main run and the direct
  extraction ran next to an Önlab training job.
- **Gaps in the reference table found in the final check** (12 December, see [DATA.md](DATA.md)). For example, the
  paper's text gives lower sample rates than Table 1 for part of the orcasound_lab files, so `check_split` misses a
  low-bandwidth warning there. No test item depends on these values.

## 8. Reproduction

See [README.md](README.md) for setup. With Ollama running:

```powershell
.venv\Scripts\python -m dclde_agent.extract --variant direct          # Part 1 (~3-16 min)
.venv\Scripts\python -m dclde_agent.extract --variant evidence
.venv\Scripts\python -m dclde_agent.evaluate                          # main set -> results/eval/v2
.venv\Scripts\python -m dclde_agent.evaluate --testset data\testset_heldout.jsonl --out results\eval\heldout
.venv\Scripts\python -m pytest                                        # 40 tests, no LLM needed
```

Raw outputs, one JSON line per item with the answer, every tool call, guardrail feedback, tokens and time:

| run | folder |
|---|---|
| iteration 1, main set | `results/eval/v1/` |
| iteration 2, main set | `results/eval/v2/` |
| iteration 2, held-out set | `results/eval/heldout/` |
| iteration-1 snapshot, held-out set | `results/eval/heldout_v1/` |
| extraction | `results/extraction/` |
| run logs | `results/run_log_*.txt` |

## 9. Sources

- K. J. Palmer et al. (2025). A Public Dataset of Annotated *Orcinus orca* Acoustic Signals for Detection and
  Ecotype Classification. *Scientific Data*. [doi:10.1038/s41597-025-05281-5](https://doi.org/10.1038/s41597-025-05281-5).
  The dataset paper: input of Part 1, source of the reference table and of the split rules.
- DCLDE 2027 killer whale dataset (`Annotations.csv`), US National Centers for Environmental Information (NCEI).
- Qwen Team (2025). Qwen3 Technical Report. arXiv:2505.09388. The model (`qwen3:8b`), run locally with
  [Ollama](https://ollama.com).
- [Model Context Protocol](https://modelcontextprotocol.io) and its Python SDK (tools);
  [Arize Phoenix](https://phoenix.arize.com) with OpenInference (tracing).
- Q. McNemar (1947). Note on the sampling error of the difference between correlated proportions or percentages.
  *Psychometrika* 12(2), 153–157. The paired test in §5.

## 10. Use of generative AI

Claude Code (Claude Opus 5.5, Anthropic) was used as a coding and writing assistant: code, tests, the first draft
of the reference table, the evaluation and the text of this report were made with it, under my direction and with
my checks. Details are in [AI_USAGE.md](AI_USAGE.md). The faculty's declaration form (in Hungarian) is attached at
the end of the PDF version of this report.
