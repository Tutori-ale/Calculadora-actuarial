from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple, Optional

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TableValidationReport:
    ok: bool
    warnings: Tuple[str, ...]
    errors: Tuple[str, ...]


def _validate_required_cols(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "x" not in df.columns or "q" not in df.columns:
        raise ValueError("La tabla debe contener columnas: x, q.")
    return df


def _reconstruct_from_x_q(df: pd.DataFrame, radix: float = 100000.0) -> pd.DataFrame:
    # Expect sorted unique x.
    x = df["x"].to_numpy(dtype=int)
    q = df["q"].to_numpy(dtype=float)

    l = np.zeros_like(q, dtype=float)
    d = np.zeros_like(q, dtype=float)
    p = 1.0 - q

    l[0] = radix
    for i in range(len(x)):
        d[i] = l[i] * q[i]
        if i + 1 < len(x):
            l[i + 1] = max(l[i] - d[i], 0.0)

    out = df.copy()
    out["p"] = p
    out["l"] = l
    out["d"] = d
    return out


def validate_table(df: pd.DataFrame, *, tol: float = 1e-6) -> TableValidationReport:
    warnings = []
    errors = []

    if df["x"].duplicated().any():
        errors.append("x contiene valores duplicados.")
    if not np.all(np.diff(df["x"].to_numpy(dtype=int)) > 0):
        errors.append("x debe estar estrictamente ordenado (ascendente).")

    q = df["q"].to_numpy(dtype=float)
    if np.any((q < -tol) | (q > 1.0 + tol)):
        errors.append("q debe estar en [0,1].")

    if "p" in df.columns:
        p = df["p"].to_numpy(dtype=float)
        if np.nanmax(np.abs((p + q) - 1.0)) > 1e-4:
            warnings.append("p+q no es aproximadamente 1. Se recomienda recalcular p=1-q.")
    else:
        warnings.append("No existe p. Se reconstruirá como p=1-q.")

    if "l" in df.columns and "d" in df.columns:
        l = df["l"].to_numpy(dtype=float)
        d = df["d"].to_numpy(dtype=float)

        if np.any(l < -tol):
            errors.append("l debe ser >= 0.")
        if np.any(np.diff(l) > tol):
            errors.append("l debe ser no creciente.")

        # d ≈ l*q
        approx_d = l * q
        denom = np.maximum(1.0, np.abs(approx_d))
        rel = np.nanmax(np.abs(d - approx_d) / denom)
        if rel > 5e-3:  # 0.5%
            warnings.append("d no es consistente con l*q (d≈l*q) dentro de tolerancia.")

        # l_{x+1} ≈ l_x - d_x
        if len(l) >= 2:
            approx_next = l[:-1] - d[:-1]
            denom2 = np.maximum(1.0, np.abs(approx_next))
            rel2 = np.nanmax(np.abs(l[1:] - approx_next) / denom2)
            if rel2 > 5e-3:
                warnings.append("l_{x+1} no es consistente con l_x - d_x dentro de tolerancia.")
    else:
        warnings.append("No existe l y/o d. Se reconstruirán desde x y q con radix=100000.")

    ok = len(errors) == 0
    return TableValidationReport(ok=ok, warnings=tuple(warnings), errors=tuple(errors))


def load_mortality_table(
    excel_path: Path | str,
    *,
    sheet: str,
    radix: float = 100000.0,
    tol: float = 1e-6,
) -> tuple[pd.DataFrame, TableValidationReport]:
    """Load, validate, and (if needed) reconstruct a life table.

    Expected columns: x, q, optionally p, l, d.
    If only x and q are present -> reconstruct p,l,d.
    If p,l,d are present -> validate; if inconsistencies are mild, we still proceed but emit warnings.
    """
    excel_path = Path(excel_path)
    df = pd.read_excel(excel_path, sheet_name=sheet)
    df = _validate_required_cols(df)
    df = df.dropna(subset=["x", "q"]).copy()

    # coerce
    df["x"] = df["x"].astype(int)
    df["q"] = df["q"].astype(float)

    df = df.sort_values("x").reset_index(drop=True)

    report = validate_table(df, tol=tol)
    need_rebuild = ("l" not in df.columns) or ("d" not in df.columns) or ("p" not in df.columns)

    if need_rebuild:
        df = _reconstruct_from_x_q(df[["x", "q"]], radix=radix)
        # after rebuild, validate again (should be ok)
        report2 = validate_table(df, tol=tol)
        # merge reports
        warnings = list(set(report.warnings + report2.warnings))
        errors = report.errors + report2.errors
        report = TableValidationReport(ok=(len(errors) == 0), warnings=tuple(sorted(warnings)), errors=errors)

    # If p exists but inconsistent, recompute to enforce identity (keeps q as source)
    df["p"] = 1.0 - df["q"]

    return df, report


def load_all_sexes(
    excel_path: Path | str, *,
    radix: float = 100000.0,
    tol: float = 1e-6
) -> Dict[str, Tuple[pd.DataFrame, TableValidationReport]]:
    out: Dict[str, Tuple[pd.DataFrame, TableValidationReport]] = {}
    for sheet in ("mujeres", "hombres"):
        out[sheet] = load_mortality_table(excel_path, sheet=sheet, radix=radix, tol=tol)
    return out
