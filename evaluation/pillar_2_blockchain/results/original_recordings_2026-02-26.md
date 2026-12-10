# The four blockchain recordings of 26 February 2026

On 26 February 2026 the same 20-block workload (`evaluation/common/workloads.py`) was mined
four times in a row, once by each of the notebooks `exp_2_1` to `exp_2_4`. Each notebook
ran all five profiles, ten runs per profile, with the same runner
(`helpers/blockchain_runner.py`). This file records what those four runs printed.

The lines in the code blocks below are taken from the stored outputs of the four notebooks.
They are the outputs as first committed to the authors' working repository on
2026-02-26 16:25 local time. Each line is unchanged. Lines that are not needed here are
left out: rules, blank lines, file paths and further tables. The numbers in the summary
table are read from those lines by a script. They are not typed.

## Summary: mean total mining time per run (ms), per profile

| Recording | Notebook | Started (local time, UTC+9) | Python | A | B | C | D | E |
|---|---|---|---|---|---|---|---|---|
| 1 | `exp_2_1_mining_time` | 2026-02-26 13:21:32 | 3.13.5 | 385.0 | 4861.0 | 9555.6 | 92838.8 | 12738.0 |
| 2 | `exp_2_2_emergency_responsiveness` | 2026-02-26 13:41:45 | 3.13.5 | 98.6 | 1886.9 | 6050.8 | 55434.7 | 9338.1 |
| 3 | `exp_2_3_computational_cost` | 2026-02-26 13:53:58 | 3.13.5 | 82.1 | 1519.3 | 5675.3 | 54191.0 | 10166.6 |
| 4 | `exp_2_4_difficulty_trace` | 2026-02-26 14:06:02 | 3.13.5 | 89.0 | 1649.1 | 5828.8 | 40106.0 | 7323.7 |

Recording with the highest mean, per profile: A: recording 1, B: recording 1, C: recording 1, D: recording 1, E: recording 1.
Recording 1 divided by the mean of recordings 2 to 4: A 4.3, B 2.9, C 1.6, D 1.9, E 1.4.
In every recording the profiles were mined in the order A to E, all ten runs of one profile
before the next.

## What is stored in this package

| File | Recording | Content |
|---|---|---|
| `exp_2_1_raw_data.csv` | 1 | Every block of every run, all four phases: difficulty, hash attempts, mining time |
| `exp_2_2_emergency_data.csv` | 2 | Every block of the emergency phase of every run |
| `exp_2_4_difficulty_traces.csv` | 4 | Difficulty and transaction count of every block. No times |
| `exp_2_3_computational_cost.csv`, `exp_2_3_statistics.json` | 1 | Recomputed from `exp_2_1_raw_data.csv`, see below |

The two block-level files are unchanged since that first commit: yes (same git
blob then and in the current working repository).

Recordings 3 and 4 have no stored block times. For recording 3 the notebook `exp_2_3`
first saved its own results. They were replaced later: the version of the notebook
committed on 2026-03-04 is stamped 2026-03-03 21:55:00 and prints
"Loading cached results from exp_2_1_raw_data.csv...", so the stored `exp_2_3` files, and with
them the throughput column of Table 6, come from recording 1.

Table 6 and Fig. 4 of the article use recording 1.

## The literal outputs

### Recording 1: `exp_2_1_mining_time.ipynb`

Environment stamp printed by the notebook:

```
Date:       2026-02-26 13:21:32
Python:     3.13.5 (tags/v3.13.5:6cb20a2, Jun 11 2025, 16:15:46) [MSC v.1943 64 bit (AMD64)]
Platform:   Windows-11-10.0.26200-SP0
NumPy:      2.3.1
SciPy:      1.16.2
Matplotlib: 3.10.3
```

Output of the run cell:

```
  Running config A (Static d=2) ... 10 done (mean total: 385.0ms)
  Running config B (Static d=3) ... 10 done (mean total: 4861.0ms)
  Running config C (Adaptive (balanced)) ... 10 done (mean total: 9555.6ms)
  Running config D (Adaptive (aggressive)) ... 10 done (mean total: 92838.8ms)
  Running config E (Adaptive (conservative)) ... 10 done (mean total: 12738.0ms)
Total experiment time: 1205.7s
```

Per-phase table printed by the notebook (mean and standard deviation of the mining time per block, ms):

```
Table 2: Per-Phase Mining Time (mean +/- std in ms, per block)
    Phase A mean A std B mean  B std C mean   C std   D mean    D std  E mean   E std
     IDLE   7.89  9.21  89.48  94.47 994.41 1427.43 12719.05 22269.48  926.30  858.00
   NORMAL  15.24 17.28 201.99 183.04 645.10 1119.51  5818.59 15482.65 1216.47 1792.88
EMERGENCY  43.32 41.77 590.20 666.54  15.17   31.30     5.43    10.11  191.65  412.31
 RECOVERY  10.56  9.29  90.54 103.08 256.44  676.07    24.70    56.65  213.18  564.14
```

### Recording 2: `exp_2_2_emergency_responsiveness.ipynb`

Environment stamp printed by the notebook:

```
Date:       2026-02-26 13:41:45
Python:     3.13.5 (tags/v3.13.5:6cb20a2, Jun 11 2025, 16:15:46) [MSC v.1943 64 bit (AMD64)]
Platform:   Windows-11-10.0.26200-SP0
NumPy:      2.3.1
SciPy:      1.16.2
Matplotlib: 3.10.3
```

Output of the run cell:

```
  Running config A (Static d=2) ... 10 done (mean total: 98.6ms)
  Running config B (Static d=3) ... 10 done (mean total: 1886.9ms)
  Running config C (Adaptive (balanced)) ... 10 done (mean total: 6050.8ms)
  Running config D (Adaptive (aggressive)) ... 10 done (mean total: 55434.7ms)
  Running config E (Adaptive (conservative)) ... 10 done (mean total: 9338.1ms)
Total experiment time: 728.9s
```

Emergency-phase table printed by the notebook (mining time per block, ms):

```
Table 1: Emergency Phase Mining Time Summary (per block, ms)
                     Config Mean (ms) Std (ms)           95% CI Median    P95  Min     Max
             A (Static d=2)     10.68    12.09    [7.24, 14.11]   6.45  24.67 0.16   73.35
             B (Static d=3)    203.41   257.97 [130.10, 276.73] 111.13 581.04 2.28 1550.67
    C (Adaptive (balanced))      6.77    11.91    [3.39, 10.16]   0.91  31.75 0.05   49.00
  D (Adaptive (aggressive))      3.02     7.26     [0.96, 5.09]   0.77  11.82 0.04   38.07
E (Adaptive (conservative))    112.57   163.77  [66.02, 159.11]  35.99 416.24 0.92  816.23
```

### Recording 3: `exp_2_3_computational_cost.ipynb`

Environment stamp printed by the notebook:

```
Date:       2026-02-26 13:53:58
Python:     3.13.5 (tags/v3.13.5:6cb20a2, Jun 11 2025, 16:15:46) [MSC v.1943 64 bit (AMD64)]
Platform:   Windows-11-10.0.26200-SP0
NumPy:      2.3.1
SciPy:      1.16.2
Matplotlib: 3.10.3
```

Output of the run cell:

```
  Running config A (Static d=2) ... 10 done (mean total: 82.1ms)
  Running config B (Static d=3) ... 10 done (mean total: 1519.3ms)
  Running config C (Adaptive (balanced)) ... 10 done (mean total: 5675.3ms)
  Running config D (Adaptive (aggressive)) ... 10 done (mean total: 54191.0ms)
  Running config E (Adaptive (conservative)) ... 10 done (mean total: 10166.6ms)
Total experiment time: 717.3s
```

Throughput table and emergency-phase hash attempts printed by the notebook:

```
Table 2: Throughput (transactions per second)
                     Config Mean tx/s   Std             95% CI
             A (Static d=2)   1,462.8 479.6 [1,119.7, 1,805.9]
             B (Static d=3)      75.5  18.8       [62.1, 88.9]
    C (Adaptive (balanced))      20.0   4.5       [16.8, 23.2]
  D (Adaptive (aggressive))       2.2   0.8         [1.7, 2.8]
E (Adaptive (conservative))      12.7   4.7        [9.3, 16.1]
Per-Phase Mean Nonce Count
  EMERGENCY   : A=189, B=3,481, C=128, D=74, E=1,938
```

### Recording 4: `exp_2_4_difficulty_trace.ipynb`

Environment stamp printed by the notebook:

```
Date:       2026-02-26 14:06:02
Python:     3.13.5 (tags/v3.13.5:6cb20a2, Jun 11 2025, 16:15:46) [MSC v.1943 64 bit (AMD64)]
Platform:   Windows-11-10.0.26200-SP0
NumPy:      2.3.1
SciPy:      1.16.2
Matplotlib: 3.10.3
```

Output of the run cell:

```
  Running config A (Static d=2) ... 10 done (mean total: 89.0ms)
  Running config B (Static d=3) ... 10 done (mean total: 1649.1ms)
  Running config C (Adaptive (balanced)) ... 10 done (mean total: 5828.8ms)
  Running config D (Adaptive (aggressive)) ... 10 done (mean total: 40106.0ms)
  Running config E (Adaptive (conservative)) ... 10 done (mean total: 7323.7ms)
Total experiment time: 550.9s
```
