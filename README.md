# SHRUG: program and data

Supplementary material for the paper *SHRUG: Evidence-Aware Post-Quantum Migration Prioritization under Incomplete Cryptographic Inventories* (ICISSP 2027).

Everything runs with Python 3.8 or newer and the standard library only.

## Reproduce the paper

```bash
python3 shrug_benchmark.py --scaling
```

```bash
python3 pilot_evaluation.py
```

The first command takes about 10 seconds and under 1 GB of memory; without `--scaling` it takes about 2 seconds. It compares every value it computes with the value printed in the paper and ends with a line such as `146 values compared with the paper: 146 reproduced, 0 differ`. The output of both commands is stored in `results/`.

## Where each result comes from

| Paper | Script | Output section |
|---|---|---|
| Section 5, counts of vectors, pairs and partial states | `shrug_benchmark.py` | Evaluation design |
| Table 2 and Section 6.1 | `shrug_benchmark.py` | Table 2; Single-field deletion |
| Figure 1 and Section 6.2 | `shrug_benchmark.py` | Figure 1 |
| Table 3 and Section 6.3 | `shrug_benchmark.py` | Table 3; Sensitivity conditions |
| Unequal costs and range answers | `shrug_benchmark.py` | Unequal costs and range answers |
| Verification and negative control | `shrug_benchmark.py` | Verification and negative control |
| Section 8, constraint illustration | `shrug_benchmark.py` | Constraint illustration |
| Section 4.2, width policy at d = 8 | `shrug_benchmark.py --scaling` | Width policy against the exact planner |
| Section 7, pilot table and decision results | `pilot_evaluation.py` | `results/pilot_evaluation_results.md` |

## Files

| File | Contents |
|---|---|
| `shrug_benchmark.py` | Decision layer, baselines, acquisition policies and the whole synthetic evaluation |
| `pilot_evaluation.py` | Applies the decision layer to the eight eligible lab records |
| `data/owner_values.csv` | The frozen attribute file: I, E, H, M for the eight eligible records |
| `data/owner_values.sha256` | SHA-256 digest of the frozen file; `pilot_evaluation.py` refuses to run if the file differs |
| `results/` | Output of the two commands above |

## About the data

The synthetic benchmark uses no external data. It enumerates all 625 attribute vectors and all 16 masks.

`owner_values.csv` describes eight services of an authorized lab with emulated service roles. The lab holds no operational data. Services are identified by a role label and a port (`sso1:8443`); the file contains no host names or addresses. The host scans from which the eight records were selected are not part of this material.

The values are scenario values, not measurements. The lab owner assigned them with AI assistance: Claude Opus 5.5 proposed a role and values for each record from the host labels and the scan output, and the owner checked them against a written description of the five levels and kept all 32. The file was frozen on 11 October 2026, before the evaluation that uses it was run. The assistant knew the score and the threshold, so the values are not blind to the model.
