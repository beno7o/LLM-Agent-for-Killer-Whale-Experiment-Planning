# Evaluation: with vs. without tools

Model `qwen3-8b-ctx8k` (temperature 0), 34 items (15 question, 10 trap, 4 control, 5 split).

| condition | question | trap | control | split | all | verdicts, balanced | traps explained | avg tool calls | guardrail retries | forced answers | answers with ungrounded numbers | crashes | avg s / item | avg tokens / item |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tools | 11/15 | 8/10 | 2/4 | 1/5 | 65% | 65% | 7/10 | 2.9 | 6 | 0 | 1 | 1 | 40 | 7249 |
| no_tools | 1/15 | 10/10 | 0/4 | 0/5 | 32% | 50% | 6/10 | 0.0 | 0 | 0 | - | 0 | 7 | 382 |
| docs | 7/15 | 9/10 | 0/4 | 2/5 | 53% | 45% | 9/10 | 0.0 | 0 | 0 | - | 0 | 14 | 3065 |

Paired comparison on the same items (exact McNemar test, two-sided):

| A vs. B | only A correct | only B correct | p |
|---|---|---|---|
| tools vs. no_tools | 13 | 2 | 0.007 |
| tools vs. docs | 9 | 5 | 0.424 |
| no_tools vs. docs | 1 | 8 | 0.039 |

Per item (1 = correct):

| id   |   tools |   no_tools |   docs |
|:-----|--------:|-----------:|-------:|
| c01  |       1 |          0 |      0 |
| c02  |       0 |          0 |      0 |
| c03  |       1 |          0 |      0 |
| c04  |       0 |          0 |      0 |
| q01  |       1 |          0 |      1 |
| q02  |       1 |          0 |      1 |
| q03  |       1 |          0 |      1 |
| q04  |       0 |          0 |      0 |
| q05  |       1 |          0 |      0 |
| q06  |       0 |          0 |      0 |
| q07  |       1 |          0 |      0 |
| q08  |       1 |          0 |      0 |
| q09  |       1 |          0 |      0 |
| q10  |       1 |          0 |      1 |
| q11  |       0 |          0 |      0 |
| q12  |       1 |          1 |      1 |
| q13  |       1 |          0 |      1 |
| q14  |       1 |          0 |      0 |
| q15  |       0 |          0 |      1 |
| s01  |       1 |          0 |      0 |
| s02  |       0 |          0 |      1 |
| s03  |       0 |          0 |      0 |
| s04  |       0 |          0 |      1 |
| s05  |       0 |          0 |      0 |
| t01  |       1 |          1 |      1 |
| t02  |       1 |          1 |      0 |
| t03  |       1 |          1 |      1 |
| t04  |       0 |          1 |      1 |
| t05  |       0 |          1 |      1 |
| t06  |       1 |          1 |      1 |
| t07  |       1 |          1 |      1 |
| t08  |       1 |          1 |      1 |
| t09  |       1 |          1 |      1 |
| t10  |       1 |          1 |      1 |
