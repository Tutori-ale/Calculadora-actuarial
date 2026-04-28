from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

import numpy as np

from .mortality import MortalityTable


PremiumMode = Literal["PPU", "Anual", "Fraccionada"]


@dataclass(frozen=True)
class PremiumSpec:
    mode: PremiumMode
    term_pago: int = 1        # number of years premiums are paid (for Anual/Fraccionada)
    m_pag: int = 1            # payments per year (for Fraccionada)

    def validate(self) -> None:
        if self.mode == "PPU":
            return
        if self.term_pago <= 0:
            raise ValueError("term_pago debe ser >=1.")
        if self.mode == "Fraccionada":
            if self.m_pag <= 0:
                raise ValueError("m_pag debe ser >=1.")


def vp_primas_unitarias(mt: MortalityTable, *, x: int, i: float, prem: PremiumSpec) -> float:
    """PV of a stream of unit premiums (amount=1 per payment) payable in advance.

    - PPU: single premium at t=0 => PV=1
    - Anual: payments at t=0,1,...,term_pago-1 => PV = sum_{t=0}^{term_pago-1} E(x;t)
    - Fraccionada: m payments/year for term_pago years, at times j/m for j=0..m*term_pago-1.
      Each payment is 1 (unit), so PV = sum v^{j/m} p(x;j/m). Uses UDD for p.
    """
    if i < 0:
        raise ValueError("i debe ser >=0 según supuestos estándar.")
    prem.validate()
    if prem.mode == "PPU":
        return 1.0

    v = 1.0 / (1.0 + i)

    if prem.mode == "Anual":
        return float(sum(mt.Ex_t(x, float(t), i) / (v ** 0) for t in range(prem.term_pago)))  # Ex_t already includes v^t

    if prem.mode == "Fraccionada":
        m = prem.m_pag
        total = 0.0
        for j in range(m * prem.term_pago):
            t = j / m
            total += mt.tpx(x, t) * (v ** t)
        return float(total)

    raise ValueError("Modo de prima no reconocido.")


def prima_neta(mt: MortalityTable, *, x: int, i: float, vp_beneficios: float, prem: PremiumSpec) -> float:
    """Net premium amount per payment."""
    vpP = vp_primas_unitarias(mt, x=x, i=i, prem=prem)
    if vpP <= 0:
        return 0.0
    return float(vp_beneficios / vpP)
