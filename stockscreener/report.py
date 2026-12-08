"""Screener row serialisation shared by the site builder (site.py)."""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd


COLS = [
    "ticker", "name", "sector", "price", "target_avg", "upside", "n_analysts", "pe", "fwd_pe", "pe_vs_sector",
    "rev_growth", "eps_growth", "ret_12_1", "ret_3m", "rec_mean", "zacks", "smart_score",
    "q_rev_yoy", "q_rev_qoq", "surprise_last", "net_margin", "fcf_margin", "margin_chg", "beats_4",
    "s_momentum", "s_value", "s_growth", "s_upside", "s_quality", "s_consensus", "buy_score", "signal",
    "next_earnings", "score_rank", "chk", "chk_pass", "chk_total", "qdata", "list_rank",
]


def _records(df: pd.DataFrame) -> list[dict]:
    d = df.copy()
    for c in COLS:
        if c not in d:
            d[c] = np.nan
    out = []
    for rec in d[COLS].to_dict("records"):
        clean = {}
        for k, v in rec.items():
            if isinstance(v, (list, dict)):
                clean[k] = v
            elif isinstance(v, (pd.Timestamp, datetime)):
                clean[k] = None if pd.isna(v) else v.strftime("%Y-%m-%d")
            elif isinstance(v, (float, np.floating)):
                clean[k] = None if not np.isfinite(v) else round(float(v), 4)
            elif isinstance(v, np.integer):
                clean[k] = int(v)
            else:
                clean[k] = v
        out.append(clean)
    return out
