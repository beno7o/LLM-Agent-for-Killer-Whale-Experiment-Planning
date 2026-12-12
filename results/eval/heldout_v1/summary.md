# Evaluation: with vs. without tools

Model `qwen3-8b-ctx8k` (temperature 0), 20 items (10 question, 4 trap, 3 control, 3 split).

| condition | question | trap | control | split | all | verdicts, balanced | traps explained | avg tool calls | guardrail retries | forced answers | answers with ungrounded numbers | crashes | avg s / item | avg tokens / item |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tools | 5/10 | 3/4 | 2/3 | 2/3 | 60% | 71% | 3/4 | 3.5 | 3 | 0 | 0 | 0 | 6 | 7559 |

Per item (1 = correct):

| id    |   tools |
|:------|--------:|
| h_c01 |       1 |
| h_c02 |       0 |
| h_c03 |       1 |
| h_q01 |       1 |
| h_q02 |       1 |
| h_q03 |       1 |
| h_q04 |       0 |
| h_q05 |       1 |
| h_q06 |       0 |
| h_q07 |       0 |
| h_q08 |       0 |
| h_q09 |       0 |
| h_q10 |       1 |
| h_s01 |       1 |
| h_s02 |       1 |
| h_s03 |       0 |
| h_t01 |       1 |
| h_t02 |       1 |
| h_t03 |       0 |
| h_t04 |       1 |
