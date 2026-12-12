# Evaluation: with vs. without tools

Model `qwen3-8b-ctx8k` (temperature 0), 20 items (10 question, 4 trap, 3 control, 3 split).

| condition | question | trap | control | split | all | verdicts, balanced | traps explained | avg tool calls | guardrail retries | forced answers | answers with ungrounded numbers | crashes | avg s / item | avg tokens / item |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tools | 7/10 | 4/4 | 2/3 | 3/3 | 80% | 83% | 3/4 | 1.8 | 2 | 0 | 0 | 0 | 5 | 5937 |
| no_tools | 1/10 | 4/4 | 1/3 | 0/3 | 30% | 67% | 3/4 | 0.0 | 0 | 0 | - | 0 | 4 | 464 |
| docs | 5/10 | 3/4 | 0/3 | 0/3 | 40% | 38% | 1/4 | 0.0 | 0 | 0 | - | 0 | 4 | 3029 |

Paired comparison on the same items (exact McNemar test, two-sided):

| A vs. B | only A correct | only B correct | p |
|---|---|---|---|
| tools vs. no_tools | 11 | 1 | 0.006 |
| tools vs. docs | 9 | 1 | 0.021 |
| no_tools vs. docs | 2 | 4 | 0.688 |

Per item (1 = correct):

| id    |   tools |   no_tools |   docs |
|:------|--------:|-----------:|-------:|
| h_c01 |       1 |          1 |      0 |
| h_c02 |       1 |          0 |      0 |
| h_c03 |       0 |          0 |      0 |
| h_q01 |       1 |          0 |      1 |
| h_q02 |       1 |          0 |      0 |
| h_q03 |       1 |          0 |      1 |
| h_q04 |       1 |          0 |      0 |
| h_q05 |       1 |          0 |      0 |
| h_q06 |       0 |          0 |      0 |
| h_q07 |       0 |          0 |      0 |
| h_q08 |       0 |          1 |      1 |
| h_q09 |       1 |          0 |      1 |
| h_q10 |       1 |          0 |      1 |
| h_s01 |       1 |          0 |      0 |
| h_s02 |       1 |          0 |      0 |
| h_s03 |       1 |          0 |      0 |
| h_t01 |       1 |          1 |      0 |
| h_t02 |       1 |          1 |      1 |
| h_t03 |       1 |          1 |      1 |
| h_t04 |       1 |          1 |      1 |
