from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np

from .mortality import MortalityTable


@dataclass
class Commutations:
    """Standard commutation functions for discrete yearly benefits/premiums.

    D_x = v^x l_x
    C_x = v^{x+1} d_x
    N_x = sum_{k=x}^{omega-1} D_k   (annuity-due)
    M_x = sum_{k=x}^{omega-1} C_k
    """
    x_min: int
    omega: int
    D: np.ndarray
    C: np.ndarray
    N: np.ndarray
    M: np.ndarray
    v: float
    i: float

    def _idx(self, x: int) -> int:
        return x - self.x_min

    def Dx(self, x: int) -> float:
        if x < self.x_min or x > self.omega:
            return 0.0
        return float(self.D[self._idx(x)])

    def Cx(self, x: int) -> float:
        if x < self.x_min or x > self.omega:
            return 0.0
        return float(self.C[self._idx(x)])

    def Nx(self, x: int) -> float:
        if x < self.x_min or x > self.omega:
            return 0.0
        return float(self.N[self._idx(x)])

    def Mx(self, x: int) -> float:
        if x < self.x_min or x > self.omega:
            return 0.0
        return float(self.M[self._idx(x)])


def build_commutations(mt: MortalityTable, i: float) -> Commutations:
    if i < 0:
        # Material usual assumes i>=0; enforce at UI level. Keep core defensive.
        raise ValueError("i debe ser >=0 para conmutados (v real).")
    v = 1.0 / (1.0 + i)

    xs = mt.df["x"].to_numpy(dtype=int)
    ls = mt.df["l"].to_numpy(dtype=float)
    ds = mt.df["d"].to_numpy(dtype=float)

    x_min = int(xs[0])
    omega = int(xs[-1])

    # Arrays indexed by age, aligned with xs
    D = (v ** xs) * ls
    C = (v ** (xs + 1)) * ds

    # N_x = sum_{k=x}^{omega-1} D_k. We'll set D_omega but exclude for N.
    # Implement by reverse cumulative sum, then subtract D_omega.
    rev_cum_D = np.cumsum(D[::-1])[::-1]
    rev_cum_C = np.cumsum(C[::-1])[::-1]

    # Exclude last age from N/M per definitions
    N = rev_cum_D.copy()
    M = rev_cum_C.copy()
    N[-1] = 0.0
    M[-1] = 0.0

    # For other ages, exclude last age's term
    if len(N) >= 2:
        N[:-1] = N[:-1] - D[-1]
        M[:-1] = M[:-1] - C[-1]

    return Commutations(x_min=x_min, omega=omega, D=D, C=C, N=N, M=M, v=v, i=i)
