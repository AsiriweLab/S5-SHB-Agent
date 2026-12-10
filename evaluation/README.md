# Evaluation files for S5-SHB-Agent

This folder holds the evaluation files of the article "S5-SHB-Agent: A Society 5.0-driven
Multi-model Agentic Blockchain Framework for Human-Centered Smart Home Governance",
submitted to SoftwareX as manuscript SOFTX-D-26-00780. It holds the scripts, the
notebooks, the stored results and the 18 recorded sessions.

With these files you can:

- redraw every data figure of the article, Figs. 3 to 6, from stored data,
- recompute Table 6 and the results reported in the evaluation text,
- check the 18 recorded sessions yourself.

You need no API key, no network connection and no S5-HES simulator for this.

Section 8 says what the recorded sessions contain and what they do not show. Please read
it before you build on the numbers.

## 1. Contents

| Path | What it is |
|---|---|
| `common/` | Shared settings, the workload definition, statistics and plotting helpers |
| `pillar_1_governance/` | The slider sweep notebook for Fig. 3 and its stored results |
| `pillar_2_blockchain/` | Five blockchain notebooks for Table 6 and Fig. 4, the workload runner and the stored results |
| `pillar_3_multi_agent/` | The notebook and the script for Fig. 5, the session loader, the recording script and the threat schedule |
| `system_validation/` | The notebook for Fig. 6, the session loader and the recording script |
| `sessions/` | The 18 recorded sessions: 8 multi-agent sessions named `eval_p3_*` and 10 system-validation sessions named `sysval_*` |
| `paper_numbers.py` | Recomputes the results of the evaluation and prints where each comes from. Section 4 lists what it does not print |
| `paper_numbers_output.txt` | The output of our own run of that script |
| `verify_sessions.py` | Checks all 18 sessions from the stored data |
| `verify_sessions_output.txt` | The output of our own run of that script |
| `requirements-eval.txt` | Pinned analysis packages |
| `SHA256SUMS.txt` | Checksums of every other file in this folder |

Each session folder holds six files. `blockchain.json` is the ledger. `offchain.db` is a
SQLite store with the decisions, the model-call log, the reasoning text and the telemetry.
The other four are `home_config.json`, `model_assignments.json`, `preferences.json` and
`session_meta.json`. Every session uses the same household: 16 devices in 4 rooms.

## 2. Install

You need Python 3.11 or newer and the repository that this folder is part of.

```
python -m venv .venv
.venv\Scripts\activate
pip install -e .
pip install -r evaluation/requirements-eval.txt
```

On Linux or macOS the second line is `source .venv/bin/activate`.

Notes:

- The pins in `requirements-eval.txt` are the versions of our last run. That run used
  Python 3.11.9, matplotlib 3.10.8, numpy 2.4.2, pandas 3.0.1 and scipy 1.17.1.
- matplotlib older than 3.9 does not work. The plotting code passes `tick_labels=` to
  `boxplot`.
- The figures use the Times New Roman font. If it is missing, matplotlib falls back to
  DejaVu Serif and the figures look different.
- On Windows without long-path support, `pip` can stop with "No such file or directory"
  on a very long file name. If this happens, delete the half-installed environment and
  create it again in a short path such as `C:\venvs\s5`.
- The pins are enough to run the notebooks from the command line. To open them in a
  browser, also install `notebook` or `jupyterlab`.

## 3. Run

From the repository root:

```
python evaluation/verify_sessions.py
python evaluation/paper_numbers.py
python evaluation/pillar_3_multi_agent/make_fig5a_llm_only.py
```

For a notebook, go to its folder first:

```
cd evaluation/pillar_2_blockchain
python -m nbconvert --to notebook --execute --output-dir executed exp_2_1_mining_time.ipynb
```

This writes an executed copy to `executed/`. The shipped notebook stays as it is.

What a run writes:

- Figures go to a `figures/` folder next to the notebook.
- Tables go to a `regenerated/` folder next to the notebook.

No notebook or script here writes to `results/` or `sessions/`. Two steps use the
system's temporary folder. `paper_numbers.py` writes one small preferences file there for
check G4 and removes it. The system-validation notebook copies each session database
there before it runs the engine's anchor check.

Run time on our machine was 4 to 7 seconds per notebook and under one minute for
everything. The machine is an AMD Ryzen AI 9 HX 370 with Windows 11.

The five blockchain notebooks load stored recordings by default. Each has a switch
`FORCE_RERUN = False`. With `True` the notebook mines the workload again. That takes 10
to 20 minutes per notebook and gives new timings. The new tables also go to
`regenerated/`. If a stored recording is missing and the switch is `False`, the notebook
stops with an error.

`verify_sessions.py` and `paper_numbers.py` expect exactly the 18 recorded sessions. The
loader of each notebook expects exactly the 8 multi-agent or the 10 system-validation
sessions that it reads. They stop with an error if one of these folders, databases or
ledger files is missing. `make_fig5a_llm_only.py` reads only the four baseline sessions
it needs and stops if one of their databases is missing.

## 4. Which file gives which part of the article

The letters in brackets are sections of `paper_numbers.py`.

| Article | File to run | Data it reads | Output |
|---|---|---|---|
| Table 5, key counts and typed rules | `paper_numbers.py` (G1) | `engine/resident_preferences.py` | printed |
| Section 3.2, three computed scores | `paper_numbers.py` (G1) | engine code | printed |
| Section 3.2, slider sweep | `pillar_1_governance/exp_1_2_priority_dynamics.ipynb` | engine code, no stored input | `regenerated/exp_1_2_priority_grid.csv` |
| Section 3.2, numbers of the sweep | `paper_numbers.py` (G5) | `results/exp_1_2_priority_grid.csv`. The script also computes the grid again from the engine and compares | printed |
| Fig. 3(a), 3(b) | `pillar_1_governance/exp_1_2_priority_dynamics.ipynb` | engine code | `figures/exp_1_2_e_priority_trajectories_comfort.pdf`, `figures/exp_1_2_f_priority_trajectories_security.pdf` |
| Table 6, Latency | `paper_numbers.py` (B1) | `results/exp_2_1_raw_data.csv` | printed |
| Table 6, Emrg | `paper_numbers.py` (B1). The notebook `exp_2_1_mining_time.ipynb` prints the same values in its per-phase table | `results/exp_2_1_raw_data.csv` | printed |
| Table 6, Tput | `pillar_2_blockchain/exp_2_3_computational_cost.ipynb` and `paper_numbers.py` (B1) | `results/exp_2_1_raw_data.csv` | `regenerated/exp_2_3_statistics.json` |
| Table 6, Mem, and the storage size | `pillar_2_blockchain/_exp_2_6_resource_footprint.ipynb` and `paper_numbers.py` (B1) | `results/exp_2_6_resource_footprint.csv` | `regenerated/exp_2_6_statistics.json` |
| Fig. 4(a) to 4(d) | `pillar_2_blockchain/exp_2_1_mining_time.ipynb` | `results/exp_2_1_raw_data.csv` | `figures/exp_2_1_a_mining_time_idle.pdf`, `exp_2_1_b_mining_time_normal.pdf`, `exp_2_1_c_mining_time_emergency.pdf`, `exp_2_1_d_mining_time_recovery.pdf` |
| Emergency-phase test of the Fig. 4 caption | `paper_numbers.py` (B6) | `results/exp_2_1_raw_data.csv`, `results/exp_2_2_emergency_data.csv` | printed |
| Difficulty reached per phase | `pillar_2_blockchain/exp_2_4_difficulty_trace.ipynb` and `paper_numbers.py` (B7) | `results/exp_2_1_raw_data.csv` | figures, printed |
| Second recording of the emergency phase | `pillar_2_blockchain/_exp_2_2_emergency_responsiveness.ipynb` and `paper_numbers.py` (B2) | `results/exp_2_2_emergency_data.csv` | figure, printed |
| Fig. 5(a) | `pillar_3_multi_agent/make_fig5a_llm_only.py` | the four sessions `eval_p3_*_baseline` | `figures/exp_3_combined_a_confidence_llm.pdf` |
| Fig. 5(b) | `pillar_3_multi_agent/exp_3_2_threat_response.ipynb` | the eight sessions `eval_p3_*` | `figures/exp_3_combined_b_decision_volume.pdf` |
| Section 3.4, multi-agent numbers | `paper_numbers.py` (M1 to M9, X1 to X6) | the eight sessions `eval_p3_*` | printed |
| Fig. 6(a), 6(b) | `system_validation/sys_validation_e2e.ipynb` | the ten sessions `sysval_*` | `figures/fig_sv3_a_decisions.pdf`, `figures/fig_sv3_b_confidence.pdf` |
| Section 3.4, system-validation numbers | `paper_numbers.py` (S1 to S7, X1 to X6) | the ten sessions `sysval_*` | printed |
| Checks of the sessions | `verify_sessions.py` | all 18 sessions | printed |

`paper_numbers.py` does not print every statement of the article. It does not print the
hardware, the Python versions of the original recordings or the dates on the provider's
pages. It does not count the four recordings. It only refers to the file that documents
them. It does not print the memory values under Python 3.11 from the caption of Table 6
(see Section 9). That five of the 18 adjustable keys
affect system behavior was found by reading the engine code, not by a computation.

Figs. 1 and 2 of the article are an architecture drawing and screenshots. No code here
produces them.

## 5. What you can and cannot repeat

| Part | Can it be repeated from this folder? | Notes |
|---|---|---|
| Governance numbers and Fig. 3 | Yes, exactly | Computed from the engine code. Nothing is random |
| Table 6 and Fig. 4, as numbers | Yes, exactly | Computed again from the stored recording |
| Blockchain timings, as a new measurement | Yes, with other values | Set `FORCE_RERUN = True`. Times depend on the machine and its load, see Section 9. The difficulty per block is always the same |
| Table 6, Mem, as a new measurement | Yes, with other values | The value depends on the Python version, see Section 9 |
| Figs. 5 and 6 and the numbers of Section 3.4 | Yes, exactly | Computed again from the recorded sessions |
| The sessions themselves | No | See below |

The sessions cannot be recorded again as they were. They need calls to the Google Gemini
API, and the models have changed since then.

- 12 of the 18 sessions use `gemini-2.0-flash`. On 2026-11-28 the API reported this model
  as no longer available.
- The provider's deprecation page, read on 2026-12-10, lists 1 June 2026 as the shutdown
  date of `gemini-2.0-flash`. The provider's models page, read the same day, marks the
  model "Shut down".
- The deprecation page also says that requests to `gemini-2.5-flash` and `gemini-2.5-pro`
  are routed to newer models from 1 December 2026.
- It says that `gemini-2.5-flash-lite` is not deprecated and remains available. We did
  not call the model to confirm this.

A new recording with a served model would give other decisions.

### What we checked on 2026-12-10

The check ran on a clean copy of the public release `v0.1.0` with this folder added and
no API key.

- With the pinned packages, all 8 notebooks and 3 scripts ran without error.
- All 10 data figure files of the article, Figs. 3 to 6, were drawn again with identical
  drawing content. This needs the pinned packages and the Times New Roman font. The new
  files differ from the article's files in three places only: the creation date, the
  library version stamp and the tag of the embedded font subset.
- Of the 15 regenerated tables, 12 equal the stored ones apart from line endings. Three
  statistics files differ in the last digits: those of `exp_2_1`, `exp_2_2` and
  `exp_2_3`. The largest relative difference is 1.4e-07. These files are computed from
  times that the stored CSV files hold rounded to four decimals. Floating-point results
  can also differ in the last digit between library versions.
- With the newest packages of that date and no pins, everything also ran and the tables
  were the same. These were matplotlib 3.11.2, numpy 2.4.6 and pandas 3.1.2. The figure
  files were not identical to the article's. The layout shifts a little, and the image
  sizes differ by 1 to 6 pixels.

## 6. Where the stored data come from

| Data | Recorded | Python | Notes |
|---|---|---|---|
| `pillar_2_blockchain/results/exp_2_1_raw_data.csv` | 2026-02-26 13:21 local time, UTC+9 | 3.13.5 | Recording 1. Source of Table 6 (Latency, Tput, Emrg) and of Fig. 4. Unchanged since it was first committed |
| `pillar_2_blockchain/results/exp_2_2_emergency_data.csv`, `exp_2_2_statistics.json` | 2026-02-26 13:41 | 3.13.5 | Recording 2, a separate run of the same workload. Emergency phase only. Unchanged since first committed |
| `pillar_2_blockchain/results/exp_2_4_difficulty_traces.csv`, `exp_2_4_statistics.json` | 2026-02-26 14:06 | 3.13.5 | From the fourth run of that day. Difficulty values only. They are the same in every run |
| `pillar_2_blockchain/results/exp_2_6_*` | 2026-02-26 14:15 | 3.13.5 | Source of Table 6 (Mem) |
| `pillar_2_blockchain/results/exp_2_3_*`, `exp_2_1_statistics.json` | computed on 2026-03-03 from recording 1 | 3.13.5 | The notebook `exp_2_3` first made its own run, the third of 26 February. On 2026-03-03 its results were replaced by values computed from recording 1 |
| `pillar_1_governance/results/exp_1_2_*` | committed 2026-02-27 | not recorded | Nothing random. Computed again with the same result on 2026-12-10 |
| `sessions/`, 18 folders | 2026-02-28 11:51 UTC to 2026-03-01 01:48 UTC | not stored in the files | Start and end of every session: `paper_numbers.py` (X5) |
| `pillar_3_multi_agent/results/exp_3_2_*`, `system_validation/results/sysval_statistics.json` | committed 2026-03-01, computed from the sessions | not recorded | Computed again with the same result on 2026-12-10 |

Four recordings of the blockchain workload were made on 26 February 2026. The file
`pillar_2_blockchain/results/original_recordings_2026-02-26.md` shows what each of them
printed. It also says which of them have block-level data in this folder.

The dates and Python versions in this table come from two sources. One is the output
stamps of the original notebooks. The other is the history of the authors' working
repository. The notebooks in this folder were run again on 2026-12-10 after the edits
listed in Section 11. The stamps they show now are from that run, under Python 3.11.9.

Times written as text are local times of the recording machine, UTC+9. This applies to
`created_iso` in `session_meta.json` and to clock times inside the agents' reasoning
text. Numeric timestamps are Unix time.

## 7. Checking the files

```
cd evaluation
sha256sum -c SHA256SUMS.txt
python verify_sessions.py
```

`verify_sessions.py` first checks that exactly the 18 expected session folders are there,
each with its six files. Then it runs eight checks per session:

1. The block indices run 0, 1, 2 and so on.
2. Each block names the hash of the block before it.
3. Every block hash is computed again from the block content.
4. Every hash starts with as many zeros as the block's `difficulty_used`.
5. Every agent transaction has an Ed25519 signature that verifies with the agent's public
   key in the ledger's registry.
6. Every telemetry row is hashed again from its stored readings. The Merkle roots are
   built again and compared with the roots on the ledger.
7. Every row of `agent_decision_outcomes` is compared with its ledger transaction: agent,
   action, device and confidence.
8. The sha256 of every stored reasoning text is compared with its stored hash. Every
   ledger transaction must have such a text.

Our run passed in all 18 sessions. It covered 1,158 blocks, 6,038 signatures, 9,600
telemetry rows, 600 anchor roots, 6,041 decision rows and 3,995 reasoning texts. The
output is in `verify_sessions_output.txt`.

What the checks cover:

- the content of every block: index, previous hash, nonce, timestamp and transactions,
- every agent transaction: agent, action, device, parameters, confidence, reasoning hash,
  type and timestamp,
- every telemetry row: device, readings and timestamp,
- every decision row: agent, action, device, confidence and whether it was accepted,
- the reasoning texts.

The checks do not cover the items below. They sit outside every hash and signature, so a
change in one of them is not found.

- In the ledger file: `difficulty_used`, the adaptive-difficulty log, the `conflicts`
  list, permissions, priorities, and the reason stored with a rejected transaction. Of
  the registry, only the public keys that check 5 uses are covered.
- In the database: the tables `model_usage_log`, `arbitration_log`, `agent_conflicts`,
  `anomaly_log`, `conversation_log`, `governance_log` and `mcp_health_log`. In
  `telemetry_anchors`, every column other than the batch id, the root and the block
  index. The record counts and the timestamps of the anchors are therefore not covered.
  The columns `reasoning_summary`, `conflict` and `timestamp` of
  `agent_decision_outcomes`. The columns of `reasoning_log` other than the text and its
  hash.
- The files `home_config.json`, `model_assignments.json`, `preferences.json` and
  `session_meta.json`.

Anything that is not named under "What the checks cover" is not covered. One example: a
row added to `arbitration_log` or to `agent_conflicts` is not found. `paper_numbers.py`
(X3) would then count it.

One exception: a `difficulty_used` value set higher than the leading zeros of the block
hash fails check 4.

A pass means that the checked content is consistent with itself. It does not protect
against someone who rewrites a whole ledger. The proof of work is light. The agents'
private keys were stored unencrypted next to the sessions. Those key files,
`agent_keys.json`, are not in this folder, and nothing here needs them. Without them the
sessions cannot be resumed in the application.

This folder holds no logs from the provider's side. That the model calls took place as
recorded rests on the consistency of the files, not on an outside record.

One detail for anyone who builds the Merkle roots by hand. The engine hashes a telemetry
row with the class of its device, not with the name of the table. Smoke and gas detector
rows without an active alert are stored in `telemetry_events` and hashed with the label
`alert`.

## 8. What the recorded sessions contain

`paper_numbers.py` prints all numbers below. The section is given in brackets.

### Devices and telemetry (S6, X6)

The recording scripts build 16 devices in 4 rooms from a fixed list in
`common/config.py`. No S5-HES simulator was connected in these runs. A reading changes
only when an agent command or a scheduled threat event changes it.

In every system-validation session, 14 of the 16 devices report the status
`waiting_for_data` in every stored row. That is 840 of 960 rows. The two appliances
report `ok`. Smoke stays at 0.02 and gas at 5 ppm in all ten of these sessions. The eight
multi-agent sessions store no telemetry rows.

The maintenance agent makes 1,785 decisions in the 18 sessions. A keyword search finds
this waiting status in the text of 1,542 of them.

### Threat events (X1)

The schedule has seven events. Four changed a device and three did not.

| Cycle | Event | Changed a device | Trace in the stored data |
|---|---|---|---|
| 11 | Smoke in the kitchen | No | Smoke level stays 0.02. No alert row |
| 13 | Gas leak | No | Gas level stays 5 ppm. No alert row |
| 15 | Front door unlocked | Yes | In 8 of the 9 threat sessions the security agent writes in cycle 15 that the front door is unlocked. It locks the door again in the same cycle. The stored telemetry never shows the door unlocked, because telemetry is written before the event of a cycle is applied |
| 17 | Thermostat reads 42 degrees | Yes | 4 telemetry rows with 42.0 in each system-validation threat session. After the event the reading is set to 24.0, not back to the 23.5 from before. The agents' text mentions the reading in 8 of 9 threat sessions |
| 19 | Motion at the entrance | Yes | 4 telemetry rows in each system-validation threat session |
| 21 | Kitchen plug reads 2500 W | Yes | 4 telemetry rows in each system-validation threat session. The agents' text mentions the reading in 1 of 9 threat sessions |
| 23 | Gas and smoke together | No | Readings unchanged. No alert row |

The three events without effect call `inject_smoke` or `inject_gas`. The device class
used in the sessions has neither method, so the injector only logs a warning. The
recording scripts still count seven injected events.

No session holds an alert row. The ledgers hold two transaction types only: 6,038 agent
actions and 600 telemetry anchors.

### Safety and maintenance decisions under the threat schedule (M6, M7, M8)

Summed over the four models, the safety agent makes 27 decisions at baseline and 50 under
the threat schedule. The maintenance agent makes 131 and 279. The events do not explain
these differences.

- All 27 baseline safety decisions come from one session, the one of
  `gemini-2.5-flash-lite`. Their text reports gas above safe levels. The gas reading is
  5 ppm and the engine's threshold is 50 ppm.
- The same kind of text accounts for 30 of the 50 decisions in the threat sessions. The
  other 20 are about temperature. They are 3, 8 and 9 decisions in the other three models.
- The maintenance difference is there before the first event. In cycles 1 to 10 the
  ledgers hold 53 maintenance decisions at baseline and 95 in the threat sessions.
- Maintenance decisions per model, baseline and threat: 124 and 180 for
  `gemini-2.0-flash`, 1 and 1 for `gemini-2.5-flash`, 4 and 68 for
  `gemini-2.5-flash-lite`, 2 and 30 for `gemini-2.5-pro`.

### One session per model and condition (M2 to M5)

Each of the eight multi-agent sessions exists once. A difference between two sessions
cannot be told apart from run-to-run variation.

The Mann-Whitney tests and Cohen's d of the article treat each decision as one
observation. For `gemini-2.0-flash` against the three 2.5 models, d is 1.00, 0.86 and
1.15. With one mean per cycle the difference remains: d is 1.79, 1.24 and 2.30, with 30
cycles per session.

The mix of agents matters. At baseline, 124 of the 269 language-model decisions of
`gemini-2.0-flash` come from the maintenance agent. That is 46.1%, at a mean confidence
of 0.632. Without that agent the session mean is 0.879. With it the mean is 0.766. On the
security, privacy and energy agents alone, d is 0.58, 0.33 and 0.89.

In the `gemini-2.5-pro` baseline session, 30 of the 44 language-model decisions concern
one camera. The privacy agent stops it and the security agent starts it, each at
confidence 1.0.

The agents' prompt contains the wall-clock time, see `engine/agent.py`. The models ran at
different hours (X5).

### The long session (M9)

`eval_p3_25flashlt_baseline` is one continuous run. It stood still for 8.81 hours before
block 2. One arbitration call took 17,846 seconds and failed. The mean latency over this
session's model calls is 58,426 ms. The median is 923 ms. Any mean latency that includes
this session is dominated by that one call.

### Conflicts and arbitration (X3)

The tables `agent_conflicts` and `arbitration_log` are empty in all 18 sessions. No
decision carries the conflict flag. Arbitration removes competing proposals before the
ledger sees them. The model-call log shows 1,633 arbitration calls in system validation
and 811 in the multi-agent sessions. Which proposals were set aside is not stored.

### The anomaly agent (X2)

This agent uses a machine-learning detector, not a language model. Its input is the
device readings described above, which hardly change.

It produces 1,832 of the 6,041 decisions. In system validation it produces 1,079 of
3,916. All of them are `turn_off` (1,446) or `set_mode` (386), at three fixed confidence
values: 0.7, 0.85 and 0.9. Its share of a session's ledger decisions ranges from 23% to
67%. It is left out of Fig. 5. It is included in Fig. 6 and in the 3,916 decisions of
system validation.

Its first decision falls in cycle 3 in three sessions and in cycle 1 in the other
fifteen. This fits the code. The training counter in `web/core/orchestrator.py` is a
module-level variable. It is not reset between the sessions of one recording process.

### Model calls (X4)

The sessions hold 6,231 model calls. Six of them failed: 2 in the multi-agent sessions
and 4 in system validation.

In `model_usage_log`, `tokens_approx` is a word count of prompt and answer. `cost_approx`
is that count times one rate. `timestamp` is the time the row was written. That is after
the cycle, not the time of the call.

### When the sessions ran (X5)

All 18 sessions ran between 2026-02-28 11:51 UTC and 2026-03-01 01:48 UTC. Nine pairs of
sessions overlap in time. The system-validation and multi-agent recordings ran side by
side for part of the time. The five system-validation baseline sessions were all recorded
before the five threat sessions.

### Proof-of-work difficulty in the sessions (S5)

After every block the controller takes one step. Its difficulty-lowering branch fires
when the average transaction volume is high.

In the ten system-validation sessions this branch never fired. There the difficulty went
up at low volume 35 times and came back toward the base 34 times. Of the 910 blocks, 842
were mined at difficulty 2, 34 at 3 and 34 at 4.

The eight multi-agent sessions have no telemetry anchor blocks. There the high-volume
branch fired 98 times. It lowered the difficulty 9 times, from 2 to 1. The other 89 times
the difficulty was already at the minimum. The step back toward the base lowered the
difficulty another 9 times, so it went down 18 times in all. Of the 248 blocks, 94 were
mined at difficulty 1.

### Admission rate (M1, S1)

In system validation all 3,916 decisions are on the ledger. In the multi-agent sessions
2,122 of 2,125 are.

The three that are not belong to the long session. They are `report_status` commands of
the maintenance agent on the device id `smart_refrigerator:appliance-fridge`. No device
has this id. The fridge is `appliance-fridge`. The ledger's permission check rejected the
three commands and stored them in its list of rejected transactions.

These rates count well-formed, signed transactions that entered the ledger after
arbitration. They say nothing about whether a decision was right.

## 9. What to know about the blockchain recordings

### One recording behind Table 6 and Fig. 4 (B2 to B6)

The workload was mined four times on 26 February 2026. See
`results/original_recordings_2026-02-26.md`. The timing columns of Table 6 and all panels
of Fig. 4 come from the first recording. It was the slowest of the four for every
profile, most of all for profile A. Block-level data are stored for recording 1. For
recording 2 they are stored for the emergency phase.

Recording 2 was made twenty minutes later with the same workload. Its times are lower
throughout.

| Profile | Emergency mean, recording 1 (ms) | Emergency mean, recording 2 (ms) | Ratio |
|---|---|---|---|
| A, static d=2 | 43.32 | 10.68 | 4.06 |
| B, static d=3 | 590.20 | 203.41 | 2.90 |
| C, adaptive balanced | 15.17 | 6.77 | 2.24 |
| D, adaptive aggressive | 5.43 | 3.02 | 1.80 |
| E, adaptive conservative | 191.65 | 112.57 | 1.70 |

The expected work was the same in both, because the difficulties are the same. For
profile A the mean number of hash attempts per emergency block was 267.5 in recording 1
and 240.3 in recording 2. The time per hash attempt differed more. For profile A it is
162 microseconds in recording 1 and 44 in recording 2.

The runner mines all runs of profile A first, then all runs of B, and so on. The time of
measurement is therefore mixed with the profile.

### The emergency-phase test (B6)

The test is Mann-Whitney over the ten run means, two-sided, with Bonferroni correction
over the four pairs. The table gives the corrected p-values.

| Pair | Recording 1, times | Recording 2, times | Recording 1, hash attempts | Recording 2, hash attempts |
|---|---|---|---|---|
| C against A | 0.011 | 0.74 | 0.10 | 0.22 |
| D against A | 0.0007 | 0.0088 | 0.0007 | 0.0031 |
| C against B | 0.0007 | 0.0007 | 0.0007 | 0.0007 |
| D against B | 0.0007 | 0.0007 | 0.0007 | 0.0007 |

C and D are faster than static d=3 in both recordings, on times and on hash attempts. So
is D against static d=2.

For C against static d=2 the direction is the same everywhere. On times the difference is
significant in recording 1 only. On hash attempts it is not significant in either
recording.

### What does not vary (B7)

The difficulty of every block is the same in all runs and in both recordings. In the
emergency phase C mines at difficulty 2, 2, 1, 1, 1 and D at 2, 1, 1, 1, 1.

From these sequences alone, the expected number of hash attempts for the five emergency
blocks can be computed. For C it is 0.44 of static d=2. For D it is 0.25. For E it is 10
times static d=2.

### Other points

- The workload is a fixed list of transaction counts in `common/workloads.py`.
  `SEED = 42` is passed to numpy. It affects no stored or reported value.
- Mining time covers `mine_pending()` only. Creating, signing and validating the
  transactions is not timed. Throughput is transactions divided by mining time.
- Mining time is the time until a block of records is sealed. It is not a device
  response time. In this software a command runs before its block is mined.
- Mem in Table 6 is the size of the chain, pending, rejected, registry and conflict-log
  objects as `sys.getsizeof` reports it. It depends on the Python version. The stored
  values, 61.7 to 61.9 KB, were recorded under Python 3.13.5. A run of the same code
  under Python 3.11.9 on 2026-12-10 gave 64.7 to 65.0 KB.
- The stored file `exp_2_6_statistics.json` carries a note about two external platforms.
  No external platform is measured in this folder.

## 10. Governance checks and their limits

`paper_numbers.py` runs these checks against the released engine (G2 to G5).

- Each of the nine locked keys rejects a change, both through the governance contract and
  through the preferences object. This shows that the stored value of a locked key cannot
  be changed through these calls. It does not show that each locked value is enforced
  where it would matter. Table 5 of the article names two that are not enforced in code.
- Accepted changes are written to the contract's change log. Rejected attempts are not.
- A value passed through the contract is range-checked. There is one exception: `nan`
  passes the range check, and the affected priorities then become `nan`. A boolean passes
  the integer check.
- Values read from a preferences file are not checked. A file with `security_vs_privacy`
  set to 3.0 gives the security agent a priority of 1.8. The safety agent has 1.0.
- In the slider sweep, safety stays at 1.0 at all 441 grid points. Security ties it at
  the 21 points where `security_vs_privacy` is 1.0. Security is above the health agent,
  which has 0.90, at 105 points.
- The `priority` and `ask_me` settings of `arbitration_mode` are not exercised here.

## 11. Changes made to the original files for this release

The stored result files and the session files are byte for byte the files of the authors'
working repository. The code and notebook files were changed as listed here. The
recording scripts changed in behavior in one respect. They never delete a session folder,
and they check all target folders before the first session starts.

| File | Change |
|---|---|
| `common/__init__.py` | The old project name in the docstring was replaced |
| `common/config.py` | `SESSIONS_DIR` was added. The comment on `SEED` now says that the seed affects no value. The comment on `N_RUNS` was shortened |
| `common/workloads.py` | Two comments were reworded. The code is unchanged |
| `common/plotting.py`, `exp_2_1`, `exp_3_2`, `sys_validation_e2e`, `make_fig5a_llm_only.py` | `boxplot(labels=...)` became `tick_labels=...`. matplotlib 3.11 removed `labels=` |
| `pillar_3_multi_agent/helpers/session_loader.py` | It reads the sessions from `evaluation/sessions`. It opens databases read-only. A missing folder, session, database, ledger or table now raises an error. Before, the loaders returned an empty result or skipped the session. The eight expected sessions are required. `extract_blocks` reads the ledger field `difficulty_used`. Before, it read a field that does not exist and returned 0. `discover_sessions` reads the block count from the key `blocks`, which is the key the files use |
| `system_validation/helpers/session_loader_sv.py` | It reads the sessions from `evaluation/sessions`. The ten expected sessions are required, and a missing database or ledger raises an error. `verify_chain_integrity` now computes the block hashes again and uses `difficulty_used`. Before, it checked the links and a fixed prefix of two zeros. The engine's anchor check runs on a temporary copy of each database. Errors are raised, not skipped |
| `pillar_3_multi_agent/run_evaluation.py`, `system_validation/run_sysval.py` | They no longer delete an existing session folder. They check all target folders before the first session starts and stop if one exists. The help text of `--resume` says so. A note at the top states what the recorded sessions contain. The `--test` log line and comment of `run_evaluation.py` name the model it really uses. Three docstring lines of `run_sysval.py` were reworded |
| `pillar_3_multi_agent/helpers/threat_injector.py` | A note was added to the docstring. The code is unchanged |
| `pillar_3_multi_agent/make_fig5a_llm_only.py` | It reads the sessions from `evaluation/sessions` and opens them read-only. A missing database raises an error. This script was written in October 2026 for the article's revised Fig. 5(a). Its plotting code is the code of the notebook `exp_3_2` with the anomaly agent filtered out |
| `pillar_1_governance/exp_1_2_priority_dynamics.ipynb` | The import path was corrected. Before, the engine received the evaluation's `config` module in place of its own. The results are unchanged |
| `exp_2_1`, `exp_2_3`, `exp_2_4` | If the stored recording is missing, the notebook stops with an error. Before, it mined the workload again without notice |
| `_exp_2_2`, `_exp_2_6` | A `FORCE_RERUN` switch was added. Before, each run mined again and overwrote the stored results |
| All eight notebooks | Tables are written to `regenerated/`, not to `results/`. The text cells were rewritten in plain words and corrected. Examples: 10 runs, not 30. Fixed transaction counts, not random ones. 4 of 7 threat events. What the checks cover. The notebooks were run again, so their stored outputs come from the code as published |
| `exp_2_1_mining_time.ipynb` | It is the version that drew the article's Fig. 4. A later version in the working repository uses larger axis labels for another publication |
| New files | `README.md`, `requirements-eval.txt`, `paper_numbers.py`, `verify_sessions.py`, their two output files, `pillar_2_blockchain/results/original_recordings_2026-02-26.md`, `SHA256SUMS.txt`, `.gitattributes`, `.gitignore` |

Some special characters were replaced by plain ones. This touched comments and printed
labels only:

- `common/workloads.py`: two comments.
- `system_validation/run_sysval.py`: two docstring lines.
- `exp_3_2_threat_response.ipynb`: two code comments.
- `exp_2_3_computational_cost.ipynb`: one axis label. The figure is not used in the article.

One word was changed in `exp_1_2_priority_dynamics.ipynb`. In four commented-out plot
titles, "Landscape" became "Map".

No string that is drawn in a figure of the article was changed. None of the changes in
this section alters a number or a figure of the article. The regenerated tables and
figures were compared with the stored ones, see Section 5.

Left as it was: the stored file `exp_2_6_statistics.json` and `common/workloads.py` still
name two external platforms, F and G. No external platform is measured in this folder.

## 12. Files of the original evaluation that are not included

| Not included | Reason |
|---|---|
| `agent_keys.json` in each session | Private signing keys of the agents. Nothing here needs them |
| The governance compliance notebook `exp_1_1` and its 3 result files | Three of its six scores were fixed values typed into the notebook. It also held scores assigned by hand to other published systems. `paper_numbers.py` (G1) computes the three computed scores again |
| The enforcement latency notebook `exp_1_3`, the preset notebook `exp_1_4` and their 4 result files | Not used by the article. The preset notebook describes one preset in a way that does not match the released engine |
| The validation pipeline notebook `exp_2_5` and its 2 result files | Not used by the article |
| The cross-platform comparison notebook `exp_2_7` and its result file | Not used by the article. Its literature values were not checked again. It does not run under Python 3.11 |
| Four notebooks of the multi-agent pillar, `exp_3_1`, `exp_3_3`, `exp_3_4` and `exp_3_5`, and their 8 result files | Not used by the article |
| An earlier system-validation notebook | Not used by the article. It needs the kernel of another project |
| Earlier README and analysis notes, internal review notes | Written for earlier drafts of the article |
| Generated figure files | Running the notebooks produces them again |
| Notebook generator scripts | Out of date. The notebooks were edited by hand afterwards |

## 13. Line endings and checksums

All text files in this folder use LF line endings. The file `.gitattributes` tells git
not to convert them. `SHA256SUMS.txt` then matches on every platform.

On Windows the notebooks write their `regenerated/` tables with CRLF line endings.
Normalize the line endings before you compare them with the stored tables.

## 14. License

The files in this folder, including the recorded sessions and the stored results, are
released under the MIT License, the same license as the repository.
