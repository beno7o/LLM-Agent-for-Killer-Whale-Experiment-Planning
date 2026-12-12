# Comparison with the Önlab project

Run once at the end. The homework table, tools and evaluation were finished before this comparison and were not changed because of it.

## 1. Deployment table

Deployments: homework 32, Önlab 32, in both 32.
Field agreement on provider, location, lat, lon, depth_m, fs_khz, recorder: 183/224.

| dataset | field | homework | Önlab |
|---|---|---|---|
| BarkleyCanyon | location | Barkley Canyon | Barkley Canyon upper slope |
| bush_point | location | Bush Point | Bush Point, Whidbey Island |
| CarmanahPt | location | Carmanah Point | Carmanah Point (exact location not public) |
| Cpe_Elz | location | Cape Elizabeth | Cape Elizabeth (Washington outer coast) |
| Field_HTI | location | Kenai Fjords and Prince William Sound* | Prince William Sound and Kenai Fjords (focal follows) |
| Field_SondTrap | location | Kenai Fjords and Prince William Sound* | Prince William Sound and Kenai Fjords (focal follows) |
| HaroStraitNorth | location | Haro Strait Northbound | Haro Strait (northbound lane) |
| HaroStraitSouth | location | Haro Strait Southbound | Haro Strait (southbound lane) |
| LimeKiln | location | Lime Kiln | Lime Kiln, San Juan Island |
| NorthBc | location | Northern Mainland British Columbia | Northern mainland BC (exact location not public) |
| orcasound_lab | location | Orcasound Lab | Orcasound Lab, San Juan Island |
| Quin_Can | location | Quinault Canyon | Quinault Canyon (Washington outer coast) |
| StraitofGeorgia | location | Strait of Georgia | Strait of Georgia ULS |
| StrGeoN1 | location | Strait of Georgia North 1 | Strait of Georgia North 1 (exact location not public) |
| StrGeoN2 | location | Strait of Georgia North 2 | Strait of Georgia North 2 (exact location not public) |
| StrGeoS1 | location | Strait of Georgia South 1 | Strait of Georgia South 1 (exact location not public) |
| StrGeoS2 | location | Strait of Georgia South 2 | Strait of Georgia South 2 (exact location not public) |
| SwanChan | location | Swanson Channel | Swanson Channel (exact location not public) |
| Tekteksen | location | Tekteksen | East Point, Saturna Island (Boundary Pass) |
| WVanIsl | location | West Vancouver Island | West Vancouver Island (exact location not public) |
| RB_67424266 | lat | 59.733 | 59.73 |
| BarkleyCanyon | depth_m | 40 | 168 |
| Tekteksen | depth_m | 27 | 18 |
| bush_point | recorder | Custom | CRT26-08 |
| CarmanahPt | recorder | SoundTrap 6249 | SoundTrap ST600 HF |
| Field_HTI | recorder | HTI-96 min TASCAM DR100 | HTI-96-min + TASCAM DR100 |
| Field_SondTrap | recorder | ST300 | SoundTrap ST300 |
| HE_67391498 | recorder | ST300-67391498 | SoundTrap ST300 |
| HE_67424266 | recorder | ST300-67424266 | SoundTrap ST300 |
| KB_5354 | recorder | ST300-5354 | SoundTrap ST300 |
| KB_67383303 | recorder | ST300-67383303 | SoundTrap ST300 |
| KB_67424266 | recorder | ST300-67424266 | SoundTrap ST300 |
| LimeKiln | recorder | Reson TC4032 | Reson TC4032 (cabled) |
| MS_5360 | recorder | ST500-5360 | SoundTrap ST500 |
| MS_671879205 | recorder | ST500-671879205 | SoundTrap ST500 |
| MS_6897 | recorder | ST600-6897 | SoundTrap ST600 |
| orcasound_lab | recorder | Custom | Various (HTI-99, AS-1, ITC1032) |
| port_townsend | recorder | Custom | LabCore-40 / CRT26-08 |
| RB_335826997 | recorder | ST300-335826997 | SoundTrap ST300 |
| RB_67424266 | recorder | ST300-67424266 | SoundTrap ST300 |
| Tekteksen | recorder | Ocean Sonics icListen | Ocean Sonics icListen (cabled) |

## 2. Which deployments may provide unannotated background as negatives

Önlab rule: `kw_labels` starts with 'complete'. Homework: `kw_annotation` = complete (yes), pulsed_calls_only (with caution, warning in check_split), weak (no, error in check_split).

| dataset | homework kw_annotation | Önlab kw_labels | agree? |
|---|---|---|---|
| BarkleyCanyon | pulsed_calls_only | complete | yes |
| BoundaryPass | complete | complete | yes |
| bush_point | pulsed_calls_only | complete | yes |
| CarmanahPt | weak | partial | yes |
| Cpe_Elz | pulsed_calls_only | complete (pulsed calls) | yes |
| Field_HTI | pulsed_calls_only | complete (pulsed calls) | yes |
| Field_SondTrap | pulsed_calls_only | complete (pulsed calls) | yes |
| HaroStraitNorth | complete | complete | yes |
| HaroStraitSouth | complete | complete | yes |
| HE_67391498 | pulsed_calls_only | complete (pulsed calls) | yes |
| HE_67424266 | pulsed_calls_only | complete (pulsed calls) | yes |
| KB_5354 | pulsed_calls_only | complete (pulsed calls) | yes |
| KB_67383303 | pulsed_calls_only | complete (pulsed calls) | yes |
| KB_67424266 | pulsed_calls_only | complete (pulsed calls) | yes |
| LimeKiln | complete | complete | yes |
| MS_5360 | pulsed_calls_only | complete (pulsed calls) | yes |
| MS_671879205 | pulsed_calls_only | complete (pulsed calls) | yes |
| MS_6897 | pulsed_calls_only | complete (pulsed calls) | yes |
| NorthBc | weak | detector-based | yes |
| orcasound_lab | pulsed_calls_only | complete | yes |
| port_townsend | pulsed_calls_only | complete | yes |
| Quin_Can | pulsed_calls_only | complete (pulsed calls) | yes |
| RB_335826997 | pulsed_calls_only | complete (pulsed calls) | yes |
| RB_67424266 | pulsed_calls_only | complete (pulsed calls) | yes |
| StraitofGeorgia | complete | complete | yes |
| StrGeoN1 | weak | partial | yes |
| StrGeoN2 | weak | partial | yes |
| StrGeoS1 | weak | partial | yes |
| StrGeoS2 | weak | partial | yes |
| SwanChan | weak | partial | yes |
| Tekteksen | complete | complete | yes |
| WVanIsl | weak | detector-based | yes |

Agreement on allowed (complete or with caution) vs. not allowed: 32/32.

## 3. Deployments that recorded the same encounters

Önlab `SAME_GROUP` (kept on one side by hand): {'HaroStraitNorth': 'HaroStrait', 'HaroStraitSouth': 'HaroStrait'}.
Homework check_split (shared killer whale hours within one region, computed from the annotations):

- HaroStraitNorth / HaroStraitSouth: 54 shared hours
- HaroStraitNorth / orcasound_lab: 3 shared hours
- HaroStraitSouth / orcasound_lab: 3 shared hours
- LimeKiln / orcasound_lab: 3 shared hours
- StrGeoN1 / StrGeoS2: 2 shared hours

## 4. The Önlab subset under the homework split checker

Önlab subset: BarkleyCanyon, LimeKiln, Cpe_Elz, StraitofGeorgia, Tekteksen. Each deployment held out as test in turn, the rest train, background only where the homework table allows it:

| test | passed | errors | warnings |
|---|---|---|---|
| BarkleyCanyon | True | - | 2 |
| LimeKiln | True | - | 1 |
| Cpe_Elz | True | - | 2 |
| StraitofGeorgia | True | - | 1 |
| Tekteksen | True | - | 1 |

## 5. Annotation rules

Both drop file-level labels, zero-length annotations and uncertain killer whale labels (KW_certain = 0). Önlab also drops annotations with LowFreqHz >= 16 kHz because its models see 32000 Hz audio; the homework tools count them (they are not model-specific).
Annotations with LowFreqHz >= 16 kHz: 18 of 207574.
