# Data

## Sources

| What | Where it comes from | In this repo? |
|---|---|---|
| Collated annotations `Annotations.csv` (207,574 rows, 32 deployments, 10 providers) | DCLDE 2027 killer whale dataset, US National Centers for Environmental Information (NCEI); described in Palmer et al. 2025 | no (48 MB): set `DCLDE_ANNOTATIONS` in `.env` |
| Dataset paper: Palmer et al. (2025), *A Public Dataset of Annotated Orcinus orca Acoustic Signals for Detection and Ecotype Classification*, Scientific Data, [doi:10.1038/s41597-025-05281-5](https://doi.org/10.1038/s41597-025-05281-5), CC BY 4.0 | full text from the Europe PMC REST API (PMC12229703) by `scripts/fetch_paper.py`; nature.com serves scripts a bot challenge, so it is not used | parsed text only: `data/paper/*.json`, `table1.csv`, `table2.csv` |
| Hand-verified deployment table | `scripts/build_deployments.py` (Table 1 + corrections + labels read from the text) | `data/deployments.csv`, `data/corrections.csv` |
| LLM-extracted deployment table (Part 1) | `python -m dclde_agent.extract --variant direct\|evidence` | `results/extraction/<variant>/deployments_extracted.csv` |
| Test set (34 items) | `scripts/make_testset.py` (answers computed with pandas from the CSV) | `data/testset.jsonl` |
| Held-out test set (20 items, written after the agent was frozen) | `scripts/make_heldout.py` (same method) | `data/testset_heldout.jsonl` |
| SQLite database | `python -m dclde_agent.db` | no (re-created) |

No audio is used or stored: the project only works with annotation metadata.

## Database (`data/dclde.sqlite`)

- `annotations`: the CSV with snake_case columns (`soundfile, dataset, provider, class_species, kw, kw_certain,
  ecotype, annotation_level, begin_s, end_s, low_hz, high_hz, utc, file_ok`) plus `duration_s`. UTC is stored as
  `YYYY-MM-DD HH:MM:SS`.
- `deployments`: `data/deployments.csv`.

The tools open the database read-only (`mode=ro`).

## Counting rules (used by the tools, the test set and reported in every count)

- **Usable** annotation: not file-level (Orcasound non-SRKW labels have no start/end time) and duration > 0
  (23 call-level annotations have zero length).
- **Uncertain** killer whale label: `KW_certain = 0` (841 rows: Tekteksen 449, WVanIsl 151, NorthBc 86, LimeKiln 75, BoundaryPass 62,
  StraitofGeorgia 18).
  `KW_certain = NA` counts as certain: it only occurs for ONC (BarkleyCanyon), whose section states that no uncertain
  killer whale calls were included.
- Counts are rows. For DFO (PAMGuard detection-level data) harmonics of one call can be separate rows.

## Columns of `data/deployments.csv`

| column | meaning |
|---|---|
| dataset, provider | names as in `Annotations.csv` |
| site / region | same instrument position / area close enough to record the same encounter (hand-assigned from coordinates and the paper's descriptions; DFO locations are not public) |
| location, lat, lon, depth_m, fs_khz, recorder, first/last_annotation, total_annotations, preprocessing, annotation_level | Table 1 of the paper after corrections |
| lowpass_khz | frequency above which the audio is filtered or attenuated, if the paper states one |
| kw_annotation | `complete` (pulsed calls and whistles strongly annotated), `pulsed_calls_only`, `weak` |
| other_annotation | `weak`, `file_level`, `none` |
| uncertain_kw | `flagged` (kept with KW_certain = 0), `excluded`, `not_stated` |
| detector_preselected | an automatic detector chose what the analysts annotated |
| evidence, notes | quote / reason behind the labels; unresolved conflicts and caveats |

## Errors and conflicts found in the paper

Hand verification (`scripts/build_deployments.py`, log in `data/corrections.csv`) found that the paper's tables
do not always match the annotation file or its own text:

**Table 1 (corrected)**
- Dataset names differ from the CSV: `LmKln` → LimeKiln, `BerkleyCanyon` → BarkleyCanyon, `NorthBC` → NorthBc,
  `StrGeosS2` → StrGeoS2, and the second Strait of Georgia North deployment is printed as `StrGeoN1` (it is StrGeoN2).
- LimeKiln sample rate 150 kHz → 250 kHz (text says 250 kHz; annotations reach 125 kHz, impossible at 150 kHz).
- BoundaryPass total 2,121 → 2,021 (CSV).
- RB_67424266 longitude 149.53 → −149.53; its recorder ST300-674242**67** → 67424266.
- Field_SondTrap depth 8–10 m → 20–30 m (text: the SoundTrap used after 16 June 2021 was deployed at 20–30 m).
- Spelling: Barkley Canyon, Port Townsend, Hinchinbrook Entrance, Swanson Channel, British Columbia, icListen.

**Text vs. Table 1 (kept, explained in `notes` or `evidence`)**
- BoundaryPass: text 96 kHz, table 128 kHz; annotations reach 49.3 kHz (> 48 kHz Nyquist of 96 kHz), so 128 kHz.
- StraitofGeorgia: 64 kHz until 2017, 128 kHz afterwards (annotations reach 61.9 kHz).
- BarkleyCanyon depth 40 m (table) vs. 168 m (text); Tekteksen 128 kHz (table) vs. 64 or 55 kHz (text), depth 27 vs. 18 m.
- Field_HTI / Field_SondTrap: annotations reach 24 kHz although Fs is given as 24 kHz (Nyquist 12 kHz).
- ONC: the provider section says killer whale whistles were completely annotated, Technical Validation says ONC
  considered only pulsed calls. The table uses the cautious value `pulsed_calls_only`.
- Table 1 lists "None" as pre-processing for the JASCO deployments although the text says PAMlab detectors found
  the encounters; the same holds for SIO (Triton click detector) and Orcasound (pre-labelled by a high-recall
  classifier). `detector_preselected` follows the text (true); only the JASCO rows mention this in `notes`.
- Field_HTI / Field_SondTrap: Table 1 lists PAMGuard WM, but the text describes the detector only for the moored
  hydrophones; the focal follows are labelled `detector_preselected` = false (not mentioned in `notes`).
- SIMRES: the text says "a high pass filter with reduced apparent sound intensities above 50 kHz"; this is read as a
  50 kHz low-pass (`lowpass_khz` = 50).
- DFO CRP: the text does not call the labels weak in so many words; `weak` is inferred from "all detections ... were
  reviewed" (calls the detector missed have no label), as for DFO WDLP, whose text says weak.
- Orcasound (found in the final check, 12 December): the text says files with the `OS` and `1562344334` prefixes
  were sampled at 20 kHz and 9 kHz with a low-pass filter; only the `rpi` files are 48 kHz with the 16.5 kHz
  low-pass. In orcasound_lab, 601 of the 1,316 annotations come from `OS` or `1562344334` files. The table keeps
  Table 1's 48 kHz / 16.5 kHz, so `check_split` gives no low-bandwidth warning for orcasound_lab. No test item
  depends on it.

**Table 2 (not used; the tools count from the CSV)**
- The class columns (KW, UndBio, Abiotic, HW) of WVanIsl and NorthBC are swapped.
- The ecotype columns of Cpe_Elz and Quin_Can are swapped (the CSV has 1,928 TKW at Cpe_Elz; Quin_Can has only
  626 killer whale annotations in total).
- BarkleyCanyon undetermined biological 887 vs. 877 in the CSV; BoundaryPass lists 27 humpback annotations that are
  not in the CSV.
- Tekteksen: the 21 non-killer-whale, non-abiotic annotations are listed as undetermined biological; in the CSV they
  are humpback.

Dates in Table 1 are local dates; they differ from the CSV's UTC dates by one day for a few DFO deployments (not errors).

## Same-encounter groups (from the annotations)

Deployments in the same region with killer whale annotations in the same UTC hour:
HaroStraitNorth–HaroStraitSouth (54 h), HaroStraitNorth/HaroStraitSouth/LimeKiln–orcasound_lab (3 h each),
StrGeoN1–StrGeoS2 (2 h). Cpe_Elz (Washington outer coast) and WVanIsl (west Vancouver Island shelf) also share
5 hours, but they are in different regions, far beyond the range at which one call can be recorded on both, so
`check_split` does not treat this as leakage. No sound file belongs to more than one deployment.
