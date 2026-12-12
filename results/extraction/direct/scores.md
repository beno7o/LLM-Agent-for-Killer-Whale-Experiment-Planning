# Part 1: LLM extraction of the deployment table (direct prompt)

Model: `qwen3-8b-ctx8k`, 32 Table 1 rows, reference: `data/deployments.csv` (hand-verified).

| group | field | correct | paper error copied | wrong |
|---|---|---|---|---|
| table | dataset | 28/32 | 4 | 0 |
| table | location | 26/32 | 6 | 0 |
| table | lat | 32/32 | 0 | 0 |
| table | lon | 31/32 | 1 | 0 |
| table | depth_m | 31/32 | 1 | 0 |
| table | fs_khz | 31/32 | 1 | 0 |
| table | recorder | 30/32 | 2 | 0 |
| table | first_annotation | 32/32 | 0 | 0 |
| table | last_annotation | 31/32 | 0 | 1 |
| table | total_annotations | 31/32 | 1 | 0 |
| table | preprocessing | 32/32 | 0 | 0 |
| table | annotation_level | 32/32 | 0 | 0 |
| text | kw_annotation | 19/32 | 0 | 13 |
| text | other_annotation | 15/32 | 0 | 17 |
| text | uncertain_kw | 28/32 | 0 | 4 |
| text | detector_preselected | 12/32 | 0 | 20 |
| text | lowpass_khz | 30/32 | 0 | 2 |

**table fields:** 95.6% match the verified table; 99.7% match what the paper prints.

**text fields:** 65.0% match the verified table; 65.0% match what the paper prints.

## Wrong fields

| dataset | field | extracted | verified |
|---|---|---|---|
| HaroStraitNorth | detector_preselected | False | True |
| HaroStraitSouth | detector_preselected | False | True |
| BoundaryPass | detector_preselected | False | True |
| StraitofGeorgia | detector_preselected | False | True |
| StraitofGeorgia | lowpass_khz | 64.0 |  |
| BarkleyCanyon | kw_annotation | complete | pulsed_calls_only |
| BarkleyCanyon | uncertain_kw | not_stated | excluded |
| orcasound_lab | other_annotation | weak | file_level |
| orcasound_lab | detector_preselected | False | True |
| bush_point | other_annotation | weak | file_level |
| bush_point | detector_preselected | False | True |
| port_townsend | other_annotation | weak | file_level |
| port_townsend | detector_preselected | False | True |
| Cpe_Elz | uncertain_kw | not_stated | excluded |
| Cpe_Elz | detector_preselected | False | True |
| Quin_Can | uncertain_kw | not_stated | excluded |
| Quin_Can | detector_preselected | False | True |
| Tekteksen | other_annotation | none | weak |
| Tekteksen | uncertain_kw | not_stated | flagged |
| Tekteksen | lowpass_khz |  | 50.0 |
| WVanIsl | kw_annotation | complete | weak |
| WVanIsl | other_annotation | none | weak |
| NorthBc | kw_annotation | complete | weak |
| NorthBc | other_annotation | none | weak |
| CarmanahPt | other_annotation | none | weak |
| StrGeoN1 | other_annotation | none | weak |
| StrGeoN2 | other_annotation | none | weak |
| StrGeoS1 | last_annotation | 2021-11,18 | 2021-11-18 |
| StrGeoS1 | other_annotation | none | weak |
| StrGeoS2 | other_annotation | none | weak |
| SwanChan | other_annotation | none | weak |
| HE_67391498 | kw_annotation | complete | pulsed_calls_only |
| HE_67391498 | other_annotation | none | weak |
| HE_67391498 | detector_preselected | False | True |
| HE_67424266 | kw_annotation | complete | pulsed_calls_only |
| HE_67424266 | detector_preselected | False | True |
| KB_5354 | kw_annotation | complete | pulsed_calls_only |
| KB_5354 | detector_preselected | False | True |
| KB_67424266 | kw_annotation | complete | pulsed_calls_only |
| KB_67424266 | detector_preselected | False | True |
| KB_67383303 | kw_annotation | complete | pulsed_calls_only |
| KB_67383303 | detector_preselected | False | True |
| MS_5360 | kw_annotation | complete | pulsed_calls_only |
| MS_5360 | other_annotation | none | weak |
| MS_5360 | detector_preselected | False | True |
| MS_6897 | kw_annotation | complete | pulsed_calls_only |
| MS_6897 | other_annotation | none | weak |
| MS_6897 | detector_preselected | False | True |
| MS_671879205 | kw_annotation | complete | pulsed_calls_only |
| MS_671879205 | detector_preselected | False | True |
| RB_335826997 | kw_annotation | complete | pulsed_calls_only |
| RB_335826997 | other_annotation | none | weak |
| RB_335826997 | detector_preselected | False | True |
| RB_67424266 | kw_annotation | complete | pulsed_calls_only |
| RB_67424266 | other_annotation | none | weak |
| RB_67424266 | detector_preselected | False | True |
| Field_SondTrap | detector_preselected | True | False |

Time: 985 s total, 30.8 s per row; 2253 prompt tokens per row; JSON errors: 0.
