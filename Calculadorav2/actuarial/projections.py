from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Mode = Literal["constante", "geometrica", "lineal_abs"]


@dataclass(frozen=True)
class Projection:
    mode: Mode
    r: float = 0.0     # only for geometrica
    inc: float = 0.0   # only for lineal_abs

    def S(self, S0: float, t: float) -> float:
        if S0 < 0:
            raise ValueError("S0 debe ser >=0")
        if t < 0:
            raise ValueError("t debe ser >=0")

        if self.mode == "constante":
            return float(S0)
        if self.mode == "geometrica":
            if not (0.0 <= self.r <= 1.0):
                raise ValueError("r debe estar en [0,1].")
            return float(S0 * ((1.0 + self.r) ** t))
        if self.mode == "lineal_abs":
            return float(S0 + self.inc * t)
        raise ValueError(f"Modo de proyección desconocido: {self.mode}")
