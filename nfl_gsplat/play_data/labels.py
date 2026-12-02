"""Derived per-row quality labels, worst-direction errors and error directions for play data."""
from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd
from scipy.stats import chi2

from nfl_gsplat.play_data.schema import (
    COV_COLUMNS,
    GAP_COLUMNS,
    GAP_COV_COLUMNS,
    LABELS,
    PlayData,
    PlayDataError,
    _cov_matrices,
)


def labels(data: PlayData, limits: Mapping[str, float] | None = None) -> pd.Series:
    """Compute one label per row of ``data.joints`` from stored facts and ``limits``."""
    joints = data.joints
    cat_dtype = pd.CategoricalDtype(LABELS)
    if len(joints) == 0:
        return pd.Series(pd.Categorical([], dtype=cat_dtype), index=joints.index)

    lim = dict(data.meta["label_limits"])
    if limits is not None:
        lim.update(limits)
    measured_level = float(lim["measured_level"])
    if not math.isfinite(measured_level) or not (0.0 < measured_level < 1.0):
        raise PlayDataError(
            f"limits['measured_level']: got {lim['measured_level']!r}, expected a finite number in (0, 1)."
        )
    moved_m = float(lim["moved_m"])
    if not math.isfinite(moved_m) or moved_m < 0.0:
        raise PlayDataError(
            f"limits['moved_m']: got {lim['moved_m']!r}, expected a finite number >= 0."
        )

    rs_na = joints["read_sideline"].isna().to_numpy(dtype=bool)
    re_na = joints["read_endzone"].isna().to_numpy(dtype=bool)
    is_unknown = rs_na & re_na

    rs_true = joints["read_sideline"].fillna(False).to_numpy(dtype=bool)
    re_true = joints["read_endzone"].fillna(False).to_numpy(dtype=bool)
    any_read = rs_true | re_true
    both_read = rs_true & re_true

    replaced_mask = np.zeros(len(joints), dtype=bool)
    if data.moves is not None and len(data.moves) > 0:
        rule_steps = {s["name"] for s in data.meta["steps"] if s["kind"] == "rule"}
        if rule_steps:
            rule_moves = data.moves[data.moves["step"].isin(rule_steps)]
            if len(rule_moves) > 0:
                dist = np.sqrt(
                    rule_moves["dx"].to_numpy(dtype=np.float64) ** 2
                    + rule_moves["dy"].to_numpy(dtype=np.float64) ** 2
                    + rule_moves["dz"].to_numpy(dtype=np.float64) ** 2
                )
                key_cols = ["frame", "object_id", "joint", "path"]
                big_keys = rule_moves.loc[dist > moved_m, key_cols].drop_duplicates()
                if len(big_keys) > 0:
                    flagged = (
                        joints[key_cols]
                        .reset_index(drop=True)
                        .merge(big_keys.assign(_replaced=True), on=key_cols, how="left", sort=False)
                    )
                    replaced_mask = flagged["_replaced"].fillna(False).to_numpy(dtype=bool)

    gap_arr = joints[list(GAP_COLUMNS)].to_numpy(dtype=np.float64)
    gap_cov_arr = joints[list(GAP_COV_COLUMNS)].to_numpy(dtype=np.float64)
    cand = both_read & np.isfinite(gap_arr).all(axis=1) & np.isfinite(gap_cov_arr).all(axis=1)
    measured_ok = np.zeros(len(joints), dtype=bool)
    if cand.any():
        g = gap_arr[cand]
        cov = _cov_matrices(gap_cov_arr[cand])
        cov_pinv = np.linalg.pinv(cov, hermitian=True)
        cov_pinv_g = np.einsum("nij,nj->ni", cov_pinv, g)
        proj_g = np.einsum("nij,nj->ni", cov, cov_pinv_g)
        in_range = np.linalg.norm(g - proj_g, axis=1) <= 1e-9 * np.maximum(1.0, np.linalg.norm(g, axis=1))
        maha_sq = np.einsum("ni,ni->n", g, cov_pinv_g)
        measured_ok[cand] = in_range & (maha_sq <= float(chi2.ppf(measured_level, df=3)))

    work = pd.DataFrame({
        "_pos": np.arange(len(joints), dtype=np.int64),
        "object_id": joints["object_id"].to_numpy(),
        "joint": joints["joint"].reset_index(drop=True),
        "path": joints["path"].to_numpy(),
        "frame": joints["frame"].to_numpy(),
        "_read": any_read.astype(np.int64),
    })
    work = work.sort_values(["object_id", "joint", "path", "frame"], kind="mergesort")
    has_read_before = work.groupby(["object_id", "joint", "path"], sort=False)["_read"].cummax().to_numpy() > 0
    has_read_after = (
        work.iloc[::-1].groupby(["object_id", "joint", "path"], sort=False)["_read"].cummax().to_numpy()[::-1] > 0
    )
    bridged_sorted = (~(work["_read"].to_numpy() > 0)) & has_read_before & has_read_after
    has_bridge = np.zeros(len(joints), dtype=bool)
    has_bridge[work["_pos"].to_numpy()] = bridged_sorted

    # Apply in reverse priority order so earlier rules win on ties:
    # 0=Unknown, 1=Replaced, 2=Measured, 3=Estimated, 4=Bridged, 5=Inferred.
    codes = np.full(len(joints), 5, dtype=np.int8)
    codes[has_bridge] = 4
    codes[any_read] = 3
    codes[measured_ok] = 2
    codes[any_read & replaced_mask] = 1
    codes[is_unknown] = 0

    return pd.Series(pd.Categorical.from_codes(codes, dtype=cat_dtype), index=joints.index)


def error_m(joints: pd.DataFrame) -> pd.Series:
    """Worst-direction position error in metres (sqrt of largest covariance eigenvalue)."""
    if len(joints) == 0:
        return pd.Series([], index=joints.index, dtype="float64")
    cov_arr = joints[list(COV_COLUMNS)].to_numpy(dtype=np.float64)
    out = np.full(len(joints), np.nan, dtype=np.float64)
    has_cov = (~np.isnan(cov_arr).any(axis=1)) & np.isfinite(cov_arr).all(axis=1)
    if has_cov.any():
        max_eig = np.linalg.eigvalsh(_cov_matrices(cov_arr[has_cov]))[:, -1]
        valid = max_eig >= -1e-12
        vals = np.full(len(max_eig), np.nan, dtype=np.float64)
        vals[valid] = np.sqrt(np.maximum(max_eig[valid], 0.0))
        out[has_cov] = vals
    return pd.Series(out, index=joints.index, dtype="float64")


def error_direction(joints: pd.DataFrame) -> pd.DataFrame:
    """Unit eigenvector of the largest covariance eigenvalue, or NaN where null or round."""
    cols = ["dir_x", "dir_y", "dir_z"]
    if len(joints) == 0:
        return pd.DataFrame(np.empty((0, 3), dtype=np.float64), index=joints.index, columns=cols)

    cov_arr = joints[list(COV_COLUMNS)].to_numpy(dtype=np.float64)
    out = np.full((len(joints), 3), np.nan, dtype=np.float64)
    has_cov = np.isfinite(cov_arr).all(axis=1)
    if has_cov.any():
        eigvals, eigvecs = np.linalg.eigh(_cov_matrices(cov_arr[has_cov]))
        lmax = eigvals[:, -1]
        lsecond = eigvals[:, -2]
        valid = (lmax >= -1e-12) & ((lmax - lsecond) > 1e-9 * np.maximum(1.0, lmax))
        if valid.any():
            vecs = eigvecs[:, :, -1][valid]
            first_idx = np.argmax(np.abs(vecs) > 1e-12, axis=1)
            first_val = vecs[np.arange(len(vecs)), first_idx]
            vecs = np.where((first_val < 0.0)[:, None], -vecs, vecs)
            out[np.flatnonzero(has_cov)[valid]] = vecs
    return pd.DataFrame(out, index=joints.index, columns=cols)
