#!/usr/bin/env python3
"""Export marts, quantify uncertainty, render figures and a static business dashboard.

The SQL pipeline must be run first:
    python scripts/run_pipeline.py
    python scripts/build_outputs.py
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

# Keep matplotlib's font cache inside the project (works in restricted environments).
os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1] / ".mplconfig"))

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "retail_membership.duckdb"
TABLES_DIR = ROOT / "outputs" / "tables"
FIG_DIR = ROOT / "outputs" / "figures"
DASHBOARD_DIR = ROOT / "dashboard"

NAVY = "#16324F"
TEAL = "#2A9D8F"
AMBER = "#E9B44C"
CORAL = "#D96C4F"
SLATE = "#7B8A9B"
LIGHT = "#D9E2EC"
INK = "#1F2933"

SEGMENT_ORDER = [
    "Champions",
    "Loyal Mainstay",
    "High-Value At Risk",
    "Mid-Value Developing",
    "Recent Low-Frequency",
    "Hibernating Low-Value",
]
SEGMENT_COLORS = {
    "Champions": NAVY,
    "Loyal Mainstay": TEAL,
    "High-Value At Risk": CORAL,
    "Mid-Value Developing": AMBER,
    "Recent Low-Frequency": "#5B8DB8",
    "Hibernating Low-Value": SLATE,
}


def configure_matplotlib() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#9AA5B1",
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": "#52606D",
            "ytick.color": "#52606D",
            "grid.color": "#E4E7EB",
            "grid.linewidth": 0.6,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def export_marts(con: duckdb.DuckDBPyConnection) -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    tables = [
        row[0]
        for row in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='marts' ORDER BY table_name"
        ).fetchall()
    ]
    for table in tables:
        df = con.execute(f'SELECT * FROM marts."{table}"').fetchdf()
        df.columns = [c.lower() for c in df.columns]
        df.to_csv(TABLES_DIR / f"{table}.csv", index=False)
    checks = con.execute("SELECT * FROM audit.quality_checks ORDER BY check_name").fetchdf()
    checks.columns = [c.lower() for c in checks.columns]
    checks.to_csv(TABLES_DIR / "quality_checks.csv", index=False)
    print(f"Exported {len(tables)} mart tables + quality checks to {TABLES_DIR.relative_to(ROOT)}")


def bootstrap_campaign_inference(con: duckdb.DuckDBPyConnection, reps: int = 5000) -> pd.DataFrame:
    """Cluster bootstrap over matched control households.

    Controls can be reused by several treated households (matching with replacement),
    so the resampling unit is the control household rather than the individual pair.
    """
    pairs = con.execute(
        """
        SELECT campaign AS campaign_id, campaign_days, control_household_key, did_daily
        FROM marts.campaign_matching_pairs
        ORDER BY campaign, target_household_key
        """
    ).fetchdf()
    rng = np.random.default_rng(20260101)
    rows = []
    for campaign, g in pairs.groupby("campaign_id", sort=True):
        clusters = g.groupby("control_household_key")["did_daily"].agg(["size", "sum"]).reset_index()
        n = clusters["size"].to_numpy(dtype=float)
        s = clusters["sum"].to_numpy(dtype=float)
        num_clusters = len(clusters)
        draws = rng.integers(0, num_clusters, size=(reps, num_clusters))
        boot_did = s[draws].sum(axis=1) / n[draws].sum(axis=1)
        lo, hi = np.quantile(boot_did, [0.025, 0.975])
        days = int(g["campaign_days"].iloc[0])
        did = float(g["did_daily"].mean())
        point_incremental = float((g["did_daily"] * g["campaign_days"]).mean())
        rows.append(
            {
                "campaign": int(campaign),
                "did_daily": did,
                "did_ci_low_daily": float(lo),
                "did_ci_high_daily": float(hi),
                "incremental_spend_per_matched_target": point_incremental,
                "ci_low_incremental": float(lo * days),
                "ci_high_incremental": float(hi * days),
                "bootstrap_reps": reps,
                "bootstrap_unit": "matched control household cluster",
            }
        )
    inference = pd.DataFrame(rows)
    con.register("campaign_inference_df", inference)
    con.execute(
        """
        CREATE OR REPLACE TABLE marts.campaign_matched_did_inference AS
        SELECT * FROM campaign_inference_df
        """
    )
    # Round the exported version for readability, keep full precision in the DuckDB table.
    (inference.round(4)).to_csv(TABLES_DIR / "campaign_matched_did_inference.csv", index=False)
    print("Bootstrap inference (cluster = matched control household, 5,000 reps)")
    print(
        inference[
            [
                "campaign",
                "did_daily",
                "did_ci_low_daily",
                "did_ci_high_daily",
                "incremental_spend_per_matched_target",
                "ci_low_incremental",
                "ci_high_incremental",
            ]
        ].round(2).to_string(index=False)
    )
    return inference


def style_axis(ax: plt.Axes, grid_axis: str = "x") -> None:
    ax.grid(axis=grid_axis, alpha=0.8)
    ax.set_axisbelow(True)


def figure_rfm_segments(con: duckdb.DuckDBPyConnection) -> None:
    df = con.execute("SELECT * FROM marts.rfm_segment_summary").fetchdf()
    df = df.set_index("segment").loc[SEGMENT_ORDER].reset_index()
    y = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(10.5, 6.0))
    h = 0.36
    b1 = ax.barh(y - h / 2, df["household_share_pct"], height=h, color=LIGHT, edgecolor="none", label="Share of households")
    b2 = ax.barh(y + h / 2, df["sales_share_pct"], height=h, color=[SEGMENT_COLORS[s] for s in df["segment"]], edgecolor="none", label="Share of net sales")
    ax.set_yticks(y)
    ax.set_yticklabels(df["segment"], fontsize=10.5)
    ax.invert_yaxis()
    ax.set_xlim(0, 52)
    ax.set_xlabel("Share of panel (%)")
    ax.set_title("Value is concentrated in a small core; a high-value group is already cooling", loc="left", pad=28)
    ax.text(0, 1.035, "Share of households vs share of net sales over the 102-week observation window (N = 2,500 households).",
            transform=ax.transAxes, fontsize=9.8, color="#52606D", ha="left")
    for bars in (b1, b2):
        for bar in bars:
            w = bar.get_width()
            ax.text(w + 0.6, bar.get_y() + bar.get_height() / 2, f"{w:.1f}%", va="center", fontsize=9, color=INK)
    ax.legend(loc="lower right", frameon=False, fontsize=9.5)
    style_axis(ax, "x")
    fig.text(0.012, 0.012, "Source: marts.rfm_segment_summary | RFM = recency, distinct baskets, net sales; quintile scores.",
             fontsize=8, color="#7B8794")
    fig.tight_layout(rect=[0, 0.025, 1, 0.98])
    fig.savefig(FIG_DIR / "01_rfm_value_segments.png", dpi=190, bbox_inches="tight")
    plt.close(fig)


def figure_promo_distribution(con: duckdb.DuckDBPyConnection) -> None:
    df = con.execute("SELECT promo_share, promo_band, segment FROM marts.promo_dependency").fetchdf()
    bands = con.execute("SELECT * FROM marts.promo_band_summary").fetchdf().set_index("promo_band")
    x = df["promo_share"].to_numpy() * 100
    fig, ax = plt.subplots(figsize=(10.2, 5.3))
    bins = np.arange(25, 76, 1.5)
    colors = []
    for left in bins[:-1]:
        center = left + (bins[1] - bins[0]) / 2
        colors.append("#9CCFD8" if center < 40 else ("#2A9D8F" if center < 60 else "#E9B44C"))
    counts, edges = np.histogram(x, bins=bins)
    ax.bar(edges[:-1], counts, width=np.diff(edges), align="edge", color=colors, edgecolor="white", linewidth=0.4)
    median = float(np.median(x))
    ax.axvline(median, color=NAVY, linestyle="--", linewidth=1.5)
    ax.text(median + 0.8, ax.get_ylim()[1] * 0.92, f"Median {median:.1f}%", color=NAVY, fontsize=10, fontweight="bold")
    ax.set_xlim(25, 75)
    ax.set_xlabel("Share of household net sales recorded on promoted lines (%)")
    ax.set_ylabel("Households")
    ax.set_title("Promotion reliance is broad-based across the membership base", loc="left", pad=28)
    ax.text(0, 1.035, "Every household is exposed to retail discounts; most sit in the 40–60% band. Coupon-linked sales are much smaller.",
            transform=ax.transAxes, fontsize=9.8, color="#52606D")
    legend = [
        Patch(facecolor="#9CCFD8", label=f"Low (<40%): {int(bands.loc['Low (<40%)', 'households'])} households"),
        Patch(facecolor="#2A9D8F", label=f"Balanced (40–60%): {int(bands.loc['Balanced (40-60%)', 'households'])} households"),
        Patch(facecolor="#E9B44C", label=f"High (60%+): {int(bands.loc['High (60%+)', 'households'])} households"),
    ]
    ax.legend(handles=legend, frameon=False, fontsize=9, loc="upper right")
    style_axis(ax, "y")
    fig.text(0.012, 0.012, "Source: marts.promo_dependency | Promo line = retail, coupon, or coupon-match discount recorded.",
             fontsize=8, color="#7B8794")
    fig.tight_layout(rect=[0, 0.025, 1, 0.98])
    fig.savefig(FIG_DIR / "02_promo_reliance_distribution.png", dpi=190, bbox_inches="tight")
    plt.close(fig)


def figure_department_promo(con: duckdb.DuckDBPyConnection) -> None:
    df = con.execute("SELECT * FROM marts.department_promo WHERE sales >= 50000 ORDER BY sales DESC").fetchdf()
    df.columns = [c.lower() for c in df.columns]
    fig, ax = plt.subplots(figsize=(10.6, 6.2))
    sizes = df["sales"] / df["sales"].max() * 1700 + 90
    ax.scatter(df["promo_sales_pct"], df["discount_depth_pct"], s=sizes, color=TEAL, alpha=0.75, edgecolors="white", linewidth=1.5, zorder=3)
    offsets = {
        "GROCERY": (-40, -4),
        "DRUG GM": (8, -12),
        "PRODUCE": (8, 4),
        "MEAT": (8, 8),
        "KIOSK-GAS": (-12, 12),
        "MEAT-PCKGD": (8, -12),
        "DELI": (8, 3),
        "PASTRY": (8, -11),
        "MISC SALES TRAN": (-18, -22),
        "NUTRITION": (8, -12),
        "SEAFOOD-PCKGD": (8, 3),
    }
    for r in df.itertuples():
        dx, dy = offsets.get(r.department, (8, 4))
        ax.annotate(r.department.title() if r.department.isupper() else r.department, (r.promo_sales_pct, r.discount_depth_pct),
                    xytext=(dx, dy), textcoords="offset points", fontsize=8.6, color=INK)
    ax.axvline(50, color="#9AA5B1", linestyle=":", linewidth=1)
    ax.axhline(15, color="#9AA5B1", linestyle=":", linewidth=1)
    ax.set_xlim(0, 104)
    ax.set_ylim(0, 29)
    ax.set_xlabel("Share of department net sales on promoted lines (%)")
    ax.set_ylabel("Average discount depth (% of gross sales)")
    ax.set_title("Promotion intensity is concentrated in specific categories — and so is its cost", loc="left", pad=28)
    ax.text(0, 1.035, "Bubble area = department net sales. Departments with at least $50K net sales. Dotted lines mark 50% promo share and 15% discount depth.",
            transform=ax.transAxes, fontsize=9.5, color="#52606D")
    style_axis(ax, "both")
    fig.text(0.012, 0.012, "Source: marts.department_promo | Discount depth = total discounts / gross sales value.",
             fontsize=8, color="#7B8794")
    fig.tight_layout(rect=[0, 0.025, 1, 0.98])
    fig.savefig(FIG_DIR / "03_department_promo_map.png", dpi=190, bbox_inches="tight")
    plt.close(fig)


def figure_campaign_funnel(con: duckdb.DuckDBPyConnection) -> None:
    df = con.execute("SELECT * FROM marts.campaign_type_funnel WHERE campaign_type <> 'All types'").fetchdf()
    order = ["TypeA", "TypeB", "TypeC"]
    df = df.set_index("campaign_type").loc[order].reset_index()
    x = np.arange(len(df))
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 5.4), gridspec_kw={"width_ratios": [1, 1]})
    colors = [NAVY, TEAL, AMBER]
    b1 = axes[0].bar(x, df["exposure_redemption_rate_pct"], color=colors, width=0.62)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(["Type A", "Type B", "Type C"])
    axes[0].set_ylabel("Household-campaign exposures redeemed (%)")
    axes[0].set_title("Redemption rate by campaign type", loc="left", fontsize=12)
    axes[0].set_ylim(0, 20)
    for bar, v in zip(b1, df["exposure_redemption_rate_pct"]):
        axes[0].text(bar.get_x() + bar.get_width()/2, v + 0.5, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=10)
    style_axis(axes[0], "y")
    b2 = axes[1].bar(x, df["repeat_share_of_redeemers_pct"], color=colors, width=0.62)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(["Type A", "Type B", "Type C"])
    axes[1].set_ylabel("Redeemers with 2+ redemptions (%)")
    axes[1].set_title("Repeat redemption among redeemers", loc="left", fontsize=12)
    axes[1].set_ylim(0, 80)
    for bar, v in zip(b2, df["repeat_share_of_redeemers_pct"]):
        axes[1].text(bar.get_x() + bar.get_width()/2, v + 1.8, f"{v:.1f}%", ha="center", fontweight="bold", fontsize=10)
    style_axis(axes[1], "y")
    fig.tight_layout(rect=[0, 0.055, 1, 0.865])
    fig.text(0.012, 0.975, "Broad-reach Type A campaigns lead on redemption and repeat engagement", fontsize=13.5, fontweight="bold", color=INK, va="top")
    fig.text(0.012, 0.918, "Funnel unit = one household × one campaign assignment. Across all 30 campaigns: 7,208 exposures; 12.3% redeemed at least once; 2,318 redemption records.",
             fontsize=9.2, color="#52606D", va="top")
    fig.text(0.012, 0.016, "Source: marts.campaign_type_funnel | Type A/B/C labels are supplied with the dataset; no causal interpretation is implied by this funnel.",
             fontsize=8, color="#7B8794")
    fig.savefig(FIG_DIR / "04_campaign_funnel.png", dpi=190, bbox_inches="tight")
    plt.close(fig)


def figure_matched_did(con: duckdb.DuckDBPyConnection) -> None:
    df = con.execute(
        """
        SELECT d.campaign AS campaign_id, d.start_day, d.end_day, d.matched_pairs,
               i.did_daily, i.did_ci_low_daily, i.did_ci_high_daily,
               i.incremental_spend_per_matched_target,
               i.ci_low_incremental, i.ci_high_incremental
        FROM marts.campaign_matched_did d
        JOIN marts.campaign_matched_did_inference i USING (campaign)
        ORDER BY d.start_day
        """
    ).fetchdf()
    df.columns = [c.lower() for c in df.columns]
    fig, ax = plt.subplots(figsize=(10.6, 5.1))
    y = np.arange(len(df))
    colors = []
    for r in df.itertuples():
        if r.ci_low_incremental > 0:
            colors.append(TEAL)
        elif r.ci_high_incremental < 0:
            colors.append(CORAL)
        else:
            colors.append(SLATE)
    ax.axvline(0, color="#52606D", linewidth=1.1, zorder=1)
    for yi, r, color in zip(y, df.itertuples(), colors):
        lo, hi = r.ci_low_incremental, r.ci_high_incremental
        ax.plot([lo, hi], [yi, yi], color=color, linewidth=2.4, solid_capstyle="round", zorder=2)
        ax.scatter(r.incremental_spend_per_matched_target, yi, s=90, color=color, edgecolor="white", linewidth=1.2, zorder=3)
        ax.text(hi + 3, yi, f"+${r.incremental_spend_per_matched_target:,.1f}  [{lo:,.1f}, {hi:,.1f}]", va="center", fontsize=9, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels([f"Campaign {int(r.campaign_id)}  (days {int(r.start_day)}–{int(r.end_day)})\n{r.matched_pairs} matched pairs" for r in df.itertuples()], fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlabel("Matched DID estimate of incremental net sales per targeted household during the campaign window (US$)")
    ax.set_xlim(-45, 135)
    ax.set_title("Matched evidence is mixed: two of five broad campaigns show a positive lift", loc="left", pad=28)
    ax.text(0, 1.045, "Dots = matched difference-in-differences; bars = 95% bootstrap CI clustered on matched control household (5,000 resamples).",
            transform=ax.transAxes, fontsize=9.4, color="#52606D")
    style_axis(ax, "x")
    legend = [
        plt.Line2D([0], [0], marker="o", color="none", markerfacecolor=TEAL, markersize=9, label="95% CI above zero"),
        plt.Line2D([0], [0], marker="o", color="none", markerfacecolor=SLATE, markersize=9, label="95% CI includes zero"),
    ]
    ax.legend(handles=legend, frameon=False, fontsize=8.8, loc="lower right")
    fig.text(0.012, 0.012, "Source: marts.campaign_matched_did / _inference | Observational matched design; not a randomised controlled trial. Campaign 18 has the smallest clean sample.",
             fontsize=8, color="#7B8794")
    fig.tight_layout(rect=[0, 0.025, 1, 0.98])
    fig.savefig(FIG_DIR / "05_campaign_matched_did.png", dpi=190, bbox_inches="tight")
    plt.close(fig)


def build_dashboard(con: duckdb.DuckDBPyConnection) -> None:
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    rfm = con.execute("SELECT * FROM marts.rfm_segment_summary").fetchdf().set_index("segment")
    rfm.columns = [c.lower() for c in rfm.columns]
    promo = con.execute("SELECT * FROM marts.promo_band_summary").fetchdf().set_index("promo_band")
    promo.columns = [c.lower() for c in promo.columns]
    overall = con.execute(
        """
        SELECT ROUND(SUM(sales_value), 2) AS net_sales,
               ROUND(100.0 * SUM(CASE WHEN is_promoted = 1 THEN sales_value ELSE 0 END) / SUM(sales_value), 1) AS promo_sales_pct,
               ROUND(AVG(CASE WHEN is_promoted = 1 THEN 1.0 ELSE 0.0 END) * 100, 1) AS promo_line_pct
        FROM intermediate.transactions_enriched
        """
    ).fetchdf().iloc[0]
    overall.index = [i.lower() for i in overall.index]
    funnel = con.execute("SELECT * FROM marts.campaign_type_funnel WHERE campaign_type = 'TypeA'").fetchdf().iloc[0]
    funnel.index = [i.lower() for i in funnel.index]
    did = con.execute(
        """
        SELECT d.campaign AS campaign_id, i.incremental_spend_per_matched_target, i.ci_low_incremental, i.ci_high_incremental
        FROM marts.campaign_matched_did d JOIN marts.campaign_matched_did_inference i USING (campaign)
        WHERE i.ci_low_incremental > 0 ORDER BY d.start_day
        """
    ).fetchdf()
    did.columns = [c.lower() for c in did.columns]
    did_text = " and ".join(
        f"Campaign {int(r.campaign_id)}: +${r.incremental_spend_per_matched_target:,.0f} (95% CI ${r.ci_low_incremental:,.0f}–${r.ci_high_incremental:,.0f})"
        for r in did.itertuples()
    )
    img = lambda name: "data:image/png;base64," + base64.b64encode((FIG_DIR / name).read_bytes()).decode("ascii")

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Retail Membership Behavior &amp; CRM Operations | Analytics Dashboard</title>
<style>
:root {{ --navy:#16324F; --teal:#2A9D8F; --amber:#E9B44C; --coral:#D96C4F; --ink:#1F2933; --muted:#5B6B7C; --bg:#F4F7FA; --line:#DCE3EA; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font-family:"Segoe UI", "Helvetica Neue", Arial, sans-serif; line-height:1.55; }}
.hero {{ background:linear-gradient(120deg,#122C44 0%,#1C4964 58%,#246B6A 100%); color:#fff; padding:46px 6vw 34px; }}
.eyebrow {{ letter-spacing:.16em; text-transform:uppercase; font-size:12px; font-weight:700; color:#9ED9D1; margin:0 0 10px; }}
h1 {{ font-size:38px; line-height:1.15; margin:0; max-width:960px; font-weight:750; }}
.sub {{ font-size:16px; max-width:980px; color:#D8E6EF; margin:14px 0 0; }}
.hero-meta {{ display:flex; flex-wrap:wrap; gap:10px; margin-top:20px; }}
.pill {{ border:1px solid rgba(255,255,255,.32); border-radius:999px; padding:5px 12px; font-size:12px; color:#EAF4F8; background:rgba(255,255,255,.07); }}
main {{ padding:28px 6vw 52px; max-width:1480px; margin:0 auto; }}
.kpis {{ display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:12px; margin-top:-48px; position:relative; z-index:2; }}
.kpi {{ background:#fff; border-radius:12px; padding:17px 16px 15px; border:1px solid var(--line); box-shadow:0 7px 22px rgba(18,44,68,.08); }}
.kpi .label {{ font-size:11px; letter-spacing:.05em; text-transform:uppercase; color:var(--muted); font-weight:700; line-height:1.35; min-height:30px; }}
.kpi .value {{ font-size:28px; font-weight:750; color:var(--navy); margin-top:7px; line-height:1.1; }}
.kpi .note {{ font-size:12px; color:var(--muted); margin-top:5px; }}
.section-head {{ display:flex; align-items:baseline; gap:12px; margin:34px 0 13px; }}
.section-head .num {{ font-size:13px; font-weight:800; color:var(--teal); letter-spacing:.08em; }}
.section-head h2 {{ font-size:23px; margin:0; color:var(--navy); }}
.grid2 {{ display:grid; grid-template-columns:1.15fr .85fr; gap:18px; align-items:start; }}
.card {{ background:#fff; border:1px solid var(--line); border-radius:14px; overflow:hidden; box-shadow:0 5px 18px rgba(18,44,68,.05); }}
.card img {{ display:block; width:100%; height:auto; }}
.insights {{ padding:20px 21px; }}
.insights h3 {{ font-size:16px; margin:0 0 11px; color:var(--navy); }}
.insights ul {{ list-style:none; padding:0; margin:0; }}
.insights li {{ position:relative; padding-left:18px; margin:0 0 12px; font-size:14px; color:#334150; }}
.insights li::before {{ content:""; position:absolute; left:0; top:8px; width:7px; height:7px; border-radius:50%; background:var(--teal); }}
.insights strong {{ color:var(--navy); }}
.action-table {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid var(--line); border-radius:14px; overflow:hidden; font-size:13px; }}
.action-table th {{ text-align:left; background:#EDF3F7; color:var(--navy); font-size:11px; letter-spacing:.05em; text-transform:uppercase; padding:11px 12px; border-bottom:1px solid var(--line); }}
.action-table td {{ vertical-align:top; padding:11px 12px; border-bottom:1px solid #E8EDF2; color:#334150; }}
.action-table tr:last-child td {{ border-bottom:none; }}
.tag {{ display:inline-block; border-radius:999px; padding:2px 9px; font-size:11px; font-weight:700; color:#fff; white-space:nowrap; }}
.method {{ background:#fff; border:1px dashed #B8C6D3; border-radius:14px; padding:19px 22px; margin-top:28px; font-size:13px; color:#465565; }}
.method h3 {{ margin:0 0 8px; font-size:15px; color:var(--navy); }}
.method p {{ margin:5px 0; }}
footer {{ padding:18px 6vw 28px; color:#66788A; font-size:12px; border-top:1px solid var(--line); background:#fff; }}
@media (max-width:1150px) {{ .kpis {{ grid-template-columns:repeat(3,1fr); }} .grid2 {{ grid-template-columns:1fr; }} }}
@media (max-width:680px) {{ h1 {{ font-size:28px; }} .kpis {{ grid-template-columns:repeat(2,1fr); }} .hero {{ padding-top:32px; }} }}
</style>
</head>
<body>
<header class="hero">
  <p class="eyebrow">SQL-first CRM &amp; Membership Analytics · Static Dashboard</p>
  <h1>Retail Membership Behavior &amp; CRM Operations</h1>
  <p class="sub">A value, promotion and campaign analytics case study on the dunnhumby <em>Complete Journey</em> household panel. Every number below is computed from hand-written SQL marts and reproducible Python visualisation scripts.</p>
  <div class="hero-meta">
    <span class="pill">2,500 households</span><span class="pill">102 weeks</span><span class="pill">2.60M transaction lines</span><span class="pill">$8.06M net sales</span><span class="pill">30 coupon campaigns</span><span class="pill">DuckDB + SQL</span>
  </div>
</header>
<main>
  <section class="kpis">
    <div class="kpi"><div class="label">Panel net sales</div><div class="value">${overall.net_sales/1e6:.2f}M</div><div class="note">2.60M line items</div></div>
    <div class="kpi"><div class="label">Champions' sales share</div><div class="value">{rfm.loc['Champions','sales_share_pct']:.1f}%</div><div class="note">{rfm.loc['Champions','household_share_pct']:.1f}% of households</div></div>
    <div class="kpi"><div class="label">Value at risk</div><div class="value">{rfm.loc['High-Value At Risk','households']}</div><div class="note">households · ${rfm.loc['High-Value At Risk','total_sales']/1e6:.2f}M sales</div></div>
    <div class="kpi"><div class="label">Promo-led net sales</div><div class="value">{overall.promo_sales_pct:.1f}%</div><div class="note">median household share 50.2%</div></div>
    <div class="kpi"><div class="label">Type A redemption</div><div class="value">{funnel.exposure_redemption_rate_pct:.1f}%</div><div class="note">{int(funnel.redeemed_exposures):,} of {int(funnel.exposures):,} exposures</div></div>
    <div class="kpi"><div class="label">High-value win-back pool</div><div class="value">${rfm.loc['High-Value At Risk','avg_household_sales']/1e3:.1f}K</div><div class="note">average historical sales / household</div></div>
  </section>

  <div class="section-head"><span class="num">01</span><h2>Who creates value — and who is slipping?</h2></div>
  <div class="grid2">
    <div class="card"><img src="{img('01_rfm_value_segments.png')}" alt="RFM segment value chart"></div>
    <div class="card insights">
      <h3>What the member base is telling us</h3>
      <ul>
        <li><strong>Champions are {rfm.loc['Champions','household_share_pct']:.1f}% of households but {rfm.loc['Champions','sales_share_pct']:.1f}% of sales.</strong> They shop about {rfm.loc['Champions','avg_baskets']:.0f} baskets each and were seen a median-like {rfm.loc['Champions','avg_recency_days']:.1f} days before the panel ended.</li>
        <li><strong>High-Value At Risk is small but expensive to lose:</strong> {rfm.loc['High-Value At Risk','households']} households ({rfm.loc['High-Value At Risk','household_share_pct']:.1f}%) still account for {rfm.loc['High-Value At Risk','sales_share_pct']:.1f}% of sales and average ${rfm.loc['High-Value At Risk','avg_household_sales']:,.0f} historically, but average {rfm.loc['High-Value At Risk','avg_recency_days']:.0f} days since their last visit.</li>
        <li><strong>Recent Low-Frequency is a small activation pool:</strong> {rfm.loc['Recent Low-Frequency','households']} households shopped recently but only ~{rfm.loc['Recent Low-Frequency','avg_baskets']:.0f} times on average; target a low-cost second/third trip.</li>
        <li><strong>Do not fund blanket discounts to Hibernating Low-Value:</strong> {rfm.loc['Hibernating Low-Value','household_share_pct']:.1f}% of households contribute only {rfm.loc['Hibernating Low-Value','sales_share_pct']:.1f}% of sales.</li>
      </ul>
    </div>
  </div>

  <div class="section-head"><span class="num">02</span><h2>Promotion dependence: broad, but not equal in cost</h2></div>
  <div class="grid2">
    <div class="card"><img src="{img('02_promo_reliance_distribution.png')}" alt="Distribution of household promotion share"></div>
    <div class="card insights">
      <h3>Implications for offer design</h3>
      <ul>
        <li><strong>Deal reliance is mainstream, not a niche:</strong> {promo.loc['Balanced (40-60%)','households']:,} households ({promo.loc['Balanced (40-60%)','household_share_pct']:.1f}%) book 40–60% of sales on promoted lines. High-reliance households ({promo.loc['High (60%+)','households']}) still spend ${promo.loc['High (60%+)','avg_household_sales']:,.0f} on average, more than low-reliance households.</li>
        <li><strong>Blanket discount cuts are risky:</strong> promoted lines carry {overall.promo_sales_pct:.1f}% of net sales and {overall.promo_line_pct:.1f}% of transaction lines. However, coupon-linked sales are only a small share of household spend — most promotion value is everyday retail discount.</li>
        <li><strong>Cost is category-specific:</strong> Meat, seafood and packaged meat combine high promo share with ~23–26% discount depth, while fuel is almost always flagged but discounted only ~3%.</li>
      </ul>
    </div>
  </div>
  <div class="card" style="margin-top:18px"><img src="{img('03_department_promo_map.png')}" alt="Department promotion and discount depth map"></div>

  <div class="section-head"><span class="num">03</span><h2>Coupon campaigns: engagement is concentrated in broad-reach Type A</h2></div>
  <div class="grid2">
    <div class="card"><img src="{img('04_campaign_funnel.png')}" alt="Campaign funnel by type"></div>
    <div class="card insights">
      <h3>Operational reading</h3>
      <ul>
        <li><strong>Type A exposures redeem at {funnel.exposure_redemption_rate_pct:.1f}%, roughly twice Type B/C.</strong> They also generate {funnel.repeat_share_of_redeemers_pct:.1f}% repeat redeemers among those who redeem and {funnel.redemptions_per_redeeming_exposure:.2f} redemptions per redeeming exposure.</li>
        <li><strong>Targeting is heavily value-skewed:</strong> the {int(funnel.unique_targeted_households):,} ever-targeted households have much higher historical spend than never-targeted households. Raw targeted-vs-untargeted comparisons would therefore overstate campaign impact.</li>
        <li><strong>Wrong question:</strong> "Which campaign got the most redemptions?" <strong>Right question:</strong> "Would these households have spent this much anyway?" That is what the matched design tests next.</li>
      </ul>
    </div>
  </div>

  <div class="section-head"><span class="num">04</span><h2>Did broad campaigns create incremental spend?</h2></div>
  <div class="grid2">
    <div class="card"><img src="{img('05_campaign_matched_did.png')}" alt="Matched difference-in-differences estimates"></div>
    <div class="card insights">
      <h3>What we can and cannot claim</h3>
      <ul>
        <li><strong>Mixed evidence:</strong> {did_text} per matched targeted household during the campaign window. The other three Type A campaigns have confidence intervals that include zero.</li>
        <li><strong>Matching fixes observable selection:</strong> before matching, clean targets spent roughly 2–3× more than clean controls in the 42-day pre-period. After matching, pre-period daily spend is balanced to within a few cents for every campaign.</li>
        <li><strong>Still not causal proof:</strong> targeting may reflect unobserved factors (e.g. upcoming life events, shopping intent). The defensible recommendation is to run a randomised holdout before scaling campaign budgets.</li>
        <li><strong>Repeat redemption is not incremental revenue:</strong> high engagement with Type A coupons is encouraging, but only a controlled test can separate incentives from selection.</li>
      </ul>
    </div>
  </div>

  <div class="section-head"><span class="num">05</span><h2>Segment action playbook</h2></div>
  <table class="action-table">
    <thead><tr><th>Priority / segment</th><th>Objective</th><th>Recommended action</th><th>Offer guidance</th><th>Primary KPI</th></tr></thead>
    <tbody>
      <tr><td><span class="tag" style="background:#16324F">1 · Champions</span></td><td>Protect &amp; grow</td><td>VIP recognition; early access to new categories; replenishment reminders; adjacent-category cross-sell.</td><td>Value-add and access, not blanket discounts.</td><td>Retention; basket size; category breadth; full-price share.</td></tr>
      <tr><td><span class="tag" style="background:#2A9D8F">2 · Loyal Mainstay</span></td><td>Grow value per household</td><td>Tiered rewards; category-expansion bundles; seasonal stock-up reminders; test offers against holdout.</td><td>Moderate targeted incentives tied to a behaviour.</td><td>Basket size; trips; 30/60-day repeat; incremental margin.</td></tr>
      <tr><td><span class="tag" style="background:#D96C4F">3 · High-Value At Risk</span></td><td>Win back before lapse</td><td>Prioritised outreach; high-value win-back offer; favourite-category reminders; diagnose lapse reasons.</td><td>Stronger personalised incentive justified by historical value.</td><td>14/30-day reactivation; recovered sales; cost per reactivation.</td></tr>
      <tr><td><span class="tag" style="background:#5B8DB8">4 · Recent Low-Frequency</span></td><td>Build a habit</td><td>Onboarding sequence; second/third-trip incentive; category discovery; replenishment reminders.</td><td>Low-cost next-trip incentive with expiry.</td><td>Second purchase rate; 30-day retention; activation cost.</td></tr>
      <tr><td><span class="tag" style="background:#E9B44C">5 · Mid-Value Developing</span></td><td>Increase frequency &amp; basket</td><td>Bundle recommendations; seasonal campaigns; controlled promotion tests.</td><td>Test small incentives vs holdout before scaling.</td><td>Incremental trips; basket value; promotion ROI.</td></tr>
      <tr><td><span class="tag" style="background:#7B8A9B">6 · Hibernating Low-Value</span></td><td>Reactivate cheaply or suppress</td><td>Low-cost automated win-back; stop costly contacts after repeat non-response.</td><td>Minimal discount depth; cap contact frequency.</td><td>Reactivation rate; cost per reactivation.</td></tr>
    </tbody>
  </table>

  <div class="method">
    <h3>Method &amp; data notes</h3>
    <p><strong>Data:</strong> dunnhumby <em>The Complete Journey</em> (public teaching dataset): 2,500 households, 2,595,732 transaction lines, 276,484 baskets, days 1–711 (WEEK_NO 1–102). Demographic table covers only 801 households, so it is intentionally not used for broad population claims.</p>
    <p><strong>Metric definitions:</strong> net sales = SALES_VALUE (after discounts). Promo sales = lines with any retail/coupon/coupon-match discount. Discount depth = discount amount / gross sales value (net + discount). RFM scores are within-panel quintiles; R uses days since last purchase relative to panel end (day 711).</p>
    <p><strong>Limitations:</strong> The panel is recruited mostly in the first ~20 weeks and has no new households afterwards; it is a mature loyalty panel, so churn/retention cannot be generalised to all customers. There is no margin or cost-to-serve data, so "value" means revenue, not profit. Campaign assignment is observational. Matched DID is exploratory; cluster bootstrap CIs are based on 5,000 resamples of matched control households.</p>
    <p><strong>Reproduce:</strong> <code>python scripts/run_pipeline.py</code> then <code>python scripts/build_outputs.py</code>. All analysis logic lives in version-controlled SQL files under <code>sql/</code>.</p>
  </div>
</main>
<footer>Retail Membership Behavior &amp; CRM Operations · End-to-end SQL analytics case study · Built with DuckDB SQL, Python and matplotlib · Data attribution: dunnhumby Source Files, The Complete Journey.</footer>
</body>
</html>"""
    (DASHBOARD_DIR / "index.html").write_text(html, encoding="utf-8")
    print(f"Wrote {DASHBOARD_DIR / 'index.html'}")


def main() -> None:
    os.chdir(ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    configure_matplotlib()
    con = duckdb.connect(str(DB_PATH))
    try:
        # Fresh inference each run. marts schema already exists from run_pipeline.
        con.execute("CREATE SCHEMA IF NOT EXISTS marts")
        inference = bootstrap_campaign_inference(con)
        export_marts(con)
        figure_rfm_segments(con)
        figure_promo_distribution(con)
        figure_department_promo(con)
        figure_campaign_funnel(con)
        figure_matched_did(con)
        build_dashboard(con)
        snap = {
            "households": int(con.execute("SELECT COUNT(*) FROM marts.household_rfm").fetchone()[0]),
            "net_sales": float(con.execute("SELECT SUM(sales_value) FROM staging.transactions").fetchone()[0]),
            "matched_pairs": int(con.execute("SELECT COUNT(*) FROM marts.campaign_matching_pairs").fetchone()[0]),
            "inference": inference.round(4).to_dict(orient="records"),
        }
        (ROOT / "outputs" / "kpi_snapshot.json").write_text(json.dumps(snap, indent=2), encoding="utf-8")
        print("Charts, tables and dashboard completed.")
    finally:
        con.close()


if __name__ == "__main__":
    main()
