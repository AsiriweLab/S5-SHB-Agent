"""Draw Fig. 5(a) of the manuscript: baseline decision confidence per Gemini variant,
for the seven language-model agents only (the machine-learning anomaly agent, which never
calls a language model, is excluded).

The plotting code is the code of panel (a) in exp_3_2_threat_response.ipynb (cell 10),
unchanged except for the agent filter. Session databases are opened read-only.

Input:  evaluation/sessions/eval_p3_<model>_baseline/offchain.db (four sessions)
Output: figures/exp_3_combined_a_confidence_llm.pdf and .png next to this script
"""
import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
PROJ = Path(__file__).resolve().parents[2].as_posix()
sys.path.insert(0, PROJ)
from evaluation.common.plotting import setup_publication_style  # noqa: E402

SESS = Path(PROJ) / "evaluation" / "sessions"
FIG_DIR = Path(__file__).resolve().parent / "figures"
FIG_DIR.mkdir(exist_ok=True)
OUT_PDF = str(FIG_DIR / "exp_3_combined_a_confidence_llm.pdf")
OUT_PNG = str(FIG_DIR / "exp_3_combined_a_confidence_llm.png")

# Same constants as the notebook (session_loader.MODEL_ORDER / MODEL_DISPLAY_NAMES and cell 1 colours)
MODEL_ORDER = ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite"]
SHORT = {"gemini-2.5-pro": "25pro", "gemini-2.5-flash": "25flash", "gemini-2.0-flash": "20flash",
         "gemini-2.5-flash-lite": "25flashlt"}
MODEL_DISPLAY_NAMES = {"gemini-2.5-pro": "Gemini 2.5 Pro", "gemini-2.5-flash": "Gemini 2.5 Flash",
                       "gemini-2.0-flash": "Gemini 2.0 Flash", "gemini-2.5-flash-lite": "Gemini 2.5 Flash Lite"}
MODEL_COLOURS = {"gemini-2.5-pro": "#0072B2", "gemini-2.5-flash": "#D55E00",
                 "gemini-2.0-flash": "#009E73", "gemini-2.5-flash-lite": "#CC79A7"}
LLM_AGENTS = ("safety-agent-001", "health-agent-002", "security-agent-003", "privacy-agent-004",
              "energy-agent-005", "climate-agent-006", "maintenance-agent-007")

# ---- Plot control variables: Panel (a) Confidence (copied from cell 10) ----
FIGA_SIZE = (7, 3)
FIGA_TITLE = ""
FIGA_TITLE_FS = 11
FIGA_XLABEL = "Model"
FIGA_YLABEL = "Confidence Score"
FIGA_AXIS_FS = 12
FIGA_TICK_FS = 12
FIGA_TICK_ROT = 0
FIGA_ANNOT_FS = 10
BOX_ALPHA = 0.7
MEAN_MARKER = "D"
MEAN_MSIZE = 5
MEDIAN_LW = 1.2

setup_publication_style()

conf_data, conf_labels, conf_colours = [], [], []
for model in MODEL_ORDER:
    db = SESS / f"eval_p3_{SHORT[model]}_baseline" / "offchain.db"
    if not db.is_file():
        raise FileNotFoundError(f"Session database not found: {db}")
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    marks = ",".join("?" * len(LLM_AGENTS))
    vals = np.array([r[0] for r in con.execute(
        f"SELECT confidence FROM agent_decision_outcomes WHERE agent_id IN ({marks})", LLM_AGENTS)])
    con.close()
    conf_data.append(vals)
    conf_labels.append(MODEL_DISPLAY_NAMES[model])
    conf_colours.append(MODEL_COLOURS[model])
    print(f"{MODEL_DISPLAY_NAMES[model]:22} n={len(vals):3} mean={vals.mean():.3f} median={np.median(vals):.3f}")

fig_a, ax_conf = plt.subplots(figsize=FIGA_SIZE)
bp = ax_conf.boxplot(
    conf_data, tick_labels=conf_labels, patch_artist=True,
    showmeans=True, vert=True,
    meanprops={"marker": MEAN_MARKER, "markerfacecolor": "white",
               "markeredgecolor": "black", "markersize": MEAN_MSIZE},
    medianprops={"color": "black", "linewidth": MEDIAN_LW},
    whiskerprops={"linewidth": 0.8},
    capprops={"linewidth": 0.8},
)
for patch, colour in zip(bp["boxes"], conf_colours):
    patch.set_facecolor(colour)
    patch.set_alpha(BOX_ALPHA)
for i, vals in enumerate(conf_data):
    mean_val = np.mean(vals)
    ax_conf.text(i + 1, mean_val + 0.02, f"{mean_val:.3f}",
                 ha="center", fontsize=FIGA_ANNOT_FS, fontweight="bold")
ax_conf.set_xlabel(FIGA_XLABEL, fontsize=FIGA_AXIS_FS)
ax_conf.set_ylabel(FIGA_YLABEL, fontsize=FIGA_AXIS_FS)
ax_conf.set_title(FIGA_TITLE, fontsize=FIGA_TITLE_FS)
ax_conf.tick_params(axis="x", rotation=FIGA_TICK_ROT, labelsize=FIGA_TICK_FS)
ax_conf.tick_params(axis="y", labelsize=FIGA_TICK_FS)
fig_a.tight_layout()
fig_a.savefig(OUT_PDF, format="pdf", bbox_inches="tight")
fig_a.savefig(OUT_PNG, format="png", bbox_inches="tight")
print("saved:", OUT_PDF)
print("saved:", OUT_PNG)
