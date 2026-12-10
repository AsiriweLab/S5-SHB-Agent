"""
Publication-quality matplotlib defaults for evaluation figures.

Sets consistent styling across all experiment notebooks:
  - IEEE/Springer-compatible fonts and sizes
  - Colour palette accessible to colour-blind readers
  - Standard figure sizes for single/double column
  - Helper functions for common plot types (box, bar, heatmap)
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import matplotlib
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np


# ---------------------------------------------------------------------------
# Colour palette (colour-blind safe, based on Wong 2011)
# ---------------------------------------------------------------------------

COLOURS = {
    "A": "#0072B2",  # blue
    "B": "#D55E00",  # vermilion
    "C": "#009E73",  # green
    "D": "#CC79A7",  # pink
    "E": "#F0E442",  # yellow
    "F": "#56B4E9",  # sky blue
    "G": "#E69F00",  # orange
}

# Ordered list for sequential use
COLOUR_LIST = [
    "#0072B2", "#D55E00", "#009E73", "#CC79A7",
    "#F0E442", "#56B4E9", "#E69F00",
]

# Phase colours
PHASE_COLOURS = {
    "IDLE": "#B0BEC5",
    "NORMAL": "#81C784",
    "EMERGENCY": "#E57373",
    "RECOVERY": "#FFB74D",
}


# ---------------------------------------------------------------------------
# Publication style setup
# ---------------------------------------------------------------------------

def setup_publication_style() -> None:
    """Configure matplotlib for publication-quality figures.

    Call once at the start of each notebook (Cell 4).
    Uses standard IEEE/Springer-compatible settings.
    """
    plt.rcParams.update({
        # Font
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif"],
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.labelsize": 10,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,

        # Figure
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.05,

        # Lines
        "lines.linewidth": 1.5,
        "lines.markersize": 5,

        # Axes
        "axes.linewidth": 0.8,
        "axes.grid": True,
        "axes.grid.which": "major",
        "grid.alpha": 0.3,
        "grid.linewidth": 0.5,

        # Ticks
        "xtick.major.width": 0.8,
        "ytick.major.width": 0.8,
        "xtick.direction": "in",
        "ytick.direction": "in",

        # Legend
        "legend.framealpha": 0.9,
        "legend.edgecolor": "0.8",

        # Backend
        "figure.figsize": (7, 4.5),
    })


# ---------------------------------------------------------------------------
# Standard figure sizes
# ---------------------------------------------------------------------------

# Single column (IEEE: 3.5 in, Springer: ~84mm)
FIG_SINGLE = (3.5, 2.8)

# Double column (IEEE: 7 in, Springer: ~174mm)
FIG_DOUBLE = (7.0, 4.5)

# Two-panel figure
FIG_TWO_PANEL = (7.0, 3.5)

# Heatmap (wider for many columns)
FIG_HEATMAP = (7.0, 5.0)


# ---------------------------------------------------------------------------
# Helper: Box plot
# ---------------------------------------------------------------------------

def boxplot_by_config(
    data: Dict[str, List[float]],
    ylabel: str = "Time (ms)",
    title: str = "",
    figsize: Tuple[float, float] = FIG_DOUBLE,
    show_means: bool = True,
) -> Tuple[matplotlib.figure.Figure, matplotlib.axes.Axes]:
    """Create a box plot comparing multiple configurations.

    Parameters
    ----------
    data : dict mapping config label -> list of observations
    ylabel : y-axis label
    title : figure title
    figsize : figure dimensions
    show_means : overlay mean markers

    Returns
    -------
    (fig, ax) tuple
    """
    fig, ax = plt.subplots(figsize=figsize)

    labels = list(data.keys())
    values = [data[k] for k in labels]
    colours = [COLOURS.get(k, COLOUR_LIST[i % len(COLOUR_LIST)])
               for i, k in enumerate(labels)]

    bp = ax.boxplot(
        values,
        tick_labels=labels,
        patch_artist=True,
        showmeans=show_means,
        meanprops={"marker": "D", "markerfacecolor": "white",
                    "markeredgecolor": "black", "markersize": 4},
        medianprops={"color": "black", "linewidth": 1.2},
        whiskerprops={"linewidth": 0.8},
        capprops={"linewidth": 0.8},
    )

    for patch, colour in zip(bp["boxes"], colours):
        patch.set_facecolor(colour)
        patch.set_alpha(0.7)

    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)

    return fig, ax


# ---------------------------------------------------------------------------
# Helper: Grouped bar chart
# ---------------------------------------------------------------------------

def grouped_bar(
    groups: Dict[str, Dict[str, float]],
    ylabel: str = "",
    title: str = "",
    figsize: Tuple[float, float] = FIG_DOUBLE,
    error_data: Optional[Dict[str, Dict[str, float]]] = None,
) -> Tuple[matplotlib.figure.Figure, matplotlib.axes.Axes]:
    """Create a grouped bar chart.

    Parameters
    ----------
    groups : dict mapping group_name -> {config_label: value}
    ylabel : y-axis label
    title : figure title
    error_data : optional dict with same structure as groups, containing error bar values

    Returns
    -------
    (fig, ax) tuple
    """
    fig, ax = plt.subplots(figsize=figsize)

    group_names = list(groups.keys())
    config_labels = list(next(iter(groups.values())).keys())
    n_groups = len(group_names)
    n_configs = len(config_labels)
    bar_width = 0.8 / n_configs
    x = np.arange(n_groups)

    for i, cfg in enumerate(config_labels):
        values = [groups[g].get(cfg, 0) for g in group_names]
        errors = None
        if error_data:
            errors = [error_data[g].get(cfg, 0) for g in group_names]
        colour = COLOURS.get(cfg, COLOUR_LIST[i % len(COLOUR_LIST)])

        ax.bar(
            x + i * bar_width - (n_configs - 1) * bar_width / 2,
            values,
            bar_width * 0.9,
            label=cfg,
            color=colour,
            alpha=0.8,
            yerr=errors,
            capsize=3,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(group_names)
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    ax.legend()

    return fig, ax


# ---------------------------------------------------------------------------
# Helper: Phase boundary markers
# ---------------------------------------------------------------------------

def add_phase_boundaries(
    ax: matplotlib.axes.Axes,
    blocks_per_phase: List[int],
    phase_names: List[str],
    y_offset: float = 0.95,
    label_fontsize: int = 8,
) -> None:
    """Add vertical phase boundary lines and labels to an axes.

    Parameters
    ----------
    ax : matplotlib Axes
    blocks_per_phase : number of blocks in each phase
    phase_names : phase labels
    y_offset : relative y position for labels (0-1)
    label_fontsize : font size for phase name labels (default 8)
    """
    cumulative = 0
    for i, (n_blocks, name) in enumerate(zip(blocks_per_phase, phase_names)):
        if i > 0:
            ax.axvline(
                x=cumulative - 0.5,
                color="gray", linestyle="--", linewidth=0.7, alpha=0.5,
            )
        mid = cumulative + n_blocks / 2 - 0.5
        ax.text(
            mid, y_offset, name,
            transform=ax.get_xaxis_transform(),
            ha="center", va="bottom",
            fontsize=label_fontsize, fontstyle="italic", alpha=0.7,
        )
        cumulative += n_blocks


# ---------------------------------------------------------------------------
# Helper: Save figure
# ---------------------------------------------------------------------------

def save_figure(
    fig: matplotlib.figure.Figure,
    filepath: str,
    formats: Tuple[str, ...] = ("png", "pdf"),
) -> None:
    """Save figure in multiple formats for publication.

    Parameters
    ----------
    fig : matplotlib Figure
    filepath : base path without extension (e.g. 'figures/exp_2_1_boxplot')
    formats : tuple of format strings (default: png + pdf)
    """
    from pathlib import Path
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    for fmt in formats:
        fig.savefig(f"{filepath}.{fmt}", format=fmt, bbox_inches="tight")
