from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd


@dataclass
class MortalityTable:
    """Discrete life table with UDD interpolation for fractional ages."""

    df: pd.DataFrame  # columns: x,q,p,l,d
    omega: int        # last integer age in table

    @classmethod
    def from_df(cls, df: pd.DataFrame) -> "MortalityTable":
        df = df.copy()
        df.columns = [str(c).strip().lower() for c in df.columns]
        for c in ("x", "q", "p", "l", "d"):
            if c not in df.columns:
                raise ValueError(f"Falta columna {c} en la tabla.")
        df = df.sort_values("x").reset_index(drop=True)
        omega = int(df["x"].iloc[-1])
        return cls(df=df, omega=omega)

    def _idx(self, age: int) -> Optional[int]:
        # df is sorted, x unique
        # use searchsorted
        xs = self.df["x"].to_numpy(dtype=int)
        i = int(np.searchsorted(xs, age))
        if i < len(xs) and xs[i] == age:
            return i
        return None

    def qx(self, age: int) -> float:
        i = self._idx(age)
        if i is None:
            return 1.0
        return float(self.df["q"].iloc[i])

    def lx_int(self, age: int) -> float:
        i = self._idx(age)
        if i is None:
            return 0.0
        return float(self.df["l"].iloc[i])

    def dx(self, age: int) -> float:
        i = self._idx(age)
        if i is None:
            return 0.0
        return float(self.df["d"].iloc[i])

    def lx(self, x: int, t: float) -> float:
        """UDD: l_{x+t} for t>=0.

        If x+t exceeds omega -> 0.
        """
        if t < 0:
            raise ValueError("t debe ser >=0")
        y = x + t
        if y > self.omega:
            return 0.0

        n = int(np.floor(t))
        s = float(t - n)
        age_n = x + n
        if age_n > self.omega:
            return 0.0
        l_n = self.lx_int(age_n)
        if l_n <= 0.0:
            return 0.0
        if s == 0.0:
            return l_n
        # within year age_n -> age_n+1
        d_n = self.dx(age_n)
        # UDD: linear decrease
        l_frac = l_n - s * d_n
        return float(max(l_frac, 0.0))

    def tpx(self, x: int, t: float) -> float:
        """p(x;t)=l(x+t)/l(x) with UDD for non-integer t."""
        l0 = self.lx_int(x)
        if l0 <= 0.0:
            return 0.0
        lt = self.lx(x, t)
        if lt <= 0.0:
            return 0.0
        return float(lt / l0)

    def Ex_t(self, x: int, t: float, i: float) -> float:
        """Pure endowment factor: E(x;t)=p(x;t)*v^t."""
        if t < 0:
            raise ValueError("t>=0")
        if i < -1.0:
            raise ValueError("i inválido (menor que -100%).")
        v = 1.0 / (1.0 + i)
        return self.tpx(x, t) * (v ** t)

    def Ax_t1(self, x: int, t: int, i: float) -> float:
        """Death discount factor for year (t to t+1): A(x;t;1)=v*E(x;t)-E(x;t+1)

        Here t is integer duration.
        """
        v = 1.0 / (1.0 + i)
        return v * self.Ex_t(x, float(t), i) - self.Ex_t(x, float(t + 1), i)
