# Part 1: LLM extraction of the deployment table (evidence prompt)

Model: `qwen3-8b-ctx8k`, 32 Table 1 rows, reference: `data/deployments.csv` (hand-verified).

| group | field | correct | paper error copied | wrong |
|---|---|---|---|---|
| table | dataset | 28/32 | 4 | 0 |
| table | location | 26/32 | 6 | 0 |
| table | lat | 32/32 | 0 | 0 |
| table | lon | 31/32 | 1 | 0 |
| table | depth_m | 31/32 | 1 | 0 |
| table | fs_khz | 31/32 | 1 | 0 |
| table | recorder | 29/32 | 2 | 1 |
| table | first_annotation | 32/32 | 0 | 0 |
| table | last_annotation | 31/32 | 0 | 1 |
| table | total_annotations | 31/32 | 1 | 0 |
| table | preprocessing | 32/32 | 0 | 0 |
| table | annotation_level | 32/32 | 0 | 0 |
| text | kw_annotation | 22/32 | 0 | 10 |
| text | other_annotation | 10/32 | 0 | 22 |
| text | uncertain_kw | 32/32 | 0 | 0 |
| text | detector_preselected | 11/32 | 0 | 21 |
| text | lowpass_khz | 30/32 | 0 | 2 |

**table fields:** 95.3% match the verified table; 99.5% match what the paper prints.

**text fields:** 65.6% match the verified table; 65.6% match what the paper prints.

## Wrong fields

| dataset | field | extracted | verified |
|---|---|---|---|
| StraitofGeorgia | detector_preselected | False | True |
| StraitofGeorgia | lowpass_khz | 32.0 |  |
| LimeKiln | detector_preselected | False | True |
| BarkleyCanyon | kw_annotation | complete | pulsed_calls_only |
| orcasound_lab | other_annotation | weak | file_level |
| orcasound_lab | detector_preselected | False | True |
| bush_point | other_annotation | none | file_level |
| bush_point | detector_preselected | False | True |
| port_townsend | other_annotation | weak | file_level |
| port_townsend | detector_preselected | False | True |
| Tekteksen | other_annotation | none | weak |
| Tekteksen | lowpass_khz |  | 50.0 |
| WVanIsl | kw_annotation | complete | weak |
| NorthBc | kw_annotation | complete | weak |
| CarmanahPt | recorder | SoundTrap 6229 | SoundTrap 6249 |
| CarmanahPt | other_annotation | none | weak |
| CarmanahPt | detector_preselected | False | True |
| StrGeoN1 | other_annotation | none | weak |
| StrGeoN1 | detector_preselected | False | True |
| StrGeoN2 | other_annotation | none | weak |
| StrGeoN2 | detector_preselected | False | True |
| StrGeoS1 | last_annotation | 2021-11,18 | 2021-11-18 |
| StrGeoS1 | other_annotation | none | weak |
| StrGeoS1 | detector_preselected | False | True |
| StrGeoS2 | other_annotation | none | weak |
| StrGeoS2 | detector_preselected | False | True |
| SwanChan | other_annotation | none | weak |
| SwanChan | detector_preselected | False | True |
| HE_67391498 | kw_annotation | weak | pulsed_calls_only |
| HE_67391498 | other_annotation | none | weak |
| HE_67391498 | detector_preselected | False | True |
| HE_67424266 | kw_annotation | weak | pulsed_calls_only |
| HE_67424266 | other_annotation | none | weak |
| HE_67424266 | detector_preselected | False | True |
| KB_5354 | kw_annotation | weak | pulsed_calls_only |
| KB_5354 | other_annotation | none | weak |
| KB_5354 | detector_preselected | False | True |
| KB_67424266 | kw_annotation | weak | pulsed_calls_only |
| KB_67424266 | other_annotation | none | weak |
| KB_67424266 | detector_preselected | False | True |
| KB_67383303 | kw_annotation | weak | pulsed_calls_only |
| KB_67383303 | other_annotation | none | weak |
| KB_67383303 | detector_preselected | False | True |
| MS_5360 | other_annotation | none | weak |
| MS_5360 | detector_preselected | False | True |
| MS_6897 | other_annotation | none | weak |
| MS_6897 | detector_preselected | False | True |
| MS_671879205 | other_annotation | none | weak |
| MS_671879205 | detector_preselected | False | True |
| RB_335826997 | kw_annotation | weak | pulsed_calls_only |
| RB_335826997 | other_annotation | none | weak |
| RB_335826997 | detector_preselected | False | True |
| RB_67424266 | kw_annotation | weak | pulsed_calls_only |
| RB_67424266 | other_annotation | none | weak |
| RB_67424266 | detector_preselected | False | True |
| Field_HTI | other_annotation | none | weak |
| Field_SondTrap | other_annotation | none | weak |

Time: 204 s total, 6.4 s per row; 2311 prompt tokens per row; JSON errors: 0.
