from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

import numpy as np

from .mortality import MortalityTable
from .projections import Projection


ProductType = Literal["dotal_puro", "seguro_muerte_temporal", "renta_temporal"]
RentaModo = Literal["anticipada", "vencida"]


@dataclass(frozen=True)
class ProductSpec:
    kind: ProductType
    x: int
    S0: float
    i: float
    projection: Projection

    # Dotal puro
    edad_pago: Optional[int] = None

    # Seguro muerte temporal
    edad_ini: Optional[int] = None
    edad_fin: Optional[int] = None   # EXCLUSIVE
    diferido_h: int = 0              # years deferred (>=0)

    # Renta temporal
    renta_modo: RentaModo = "anticipada"


def _v(i: float) -> float:
    if i < -1.0:
        raise ValueError("i inválido (<-100%).")
    return 1.0 / (1.0 + i)


def pv_dotal_puro(mt: MortalityTable, *, x: int, edad_pago: int, S0: float, i: float, proj: Projection) -> float:
    if edad_pago < x:
        raise ValueError("edad_pago debe ser >= x.")
    t = float(edad_pago - x)
    S_t = proj.S(S0, t)
    return S_t * mt.Ex_t(x, t, i)


def pv_seguro_muerte_temporal(
    mt: MortalityTable, *,
    x: int,
    edad_ini: int,
    edad_fin: int,
    S0: float,
    i: float,
    proj: Projection,
    diferido_h: int = 0,
) -> float:
    """Term insurance on death, benefits paid end of year of death.

    Coverage years are ages [edad_ini, edad_fin) (edad_fin EXCLUSIVE).
    Deferral h means coverage starts at edad_ini = x+h (typical), but we allow explicit edad_ini too.
    """
    if edad_ini < x:
        raise ValueError("edad_ini debe ser >= x.")
    if edad_fin <= edad_ini:
        raise ValueError("edad_fin debe ser > edad_ini (fin exclusivo).")
    if diferido_h < 0:
        raise ValueError("diferido_h debe ser >=0.")

    v = _v(i)
    # duration from x to coverage start
    h = int(edad_ini - x)
    n = int(edad_fin - edad_ini)
    # ensure deferral consistent if provided
    if diferido_h != 0 and diferido_h != h:
        # we keep h as authority from edad_ini, but guardrail:
        raise ValueError("diferido_h no coincide con (edad_ini - x). Usa uno coherente.")
    pv = 0.0
    # t is duration in years from x
    for t in range(h, h + n):
        # benefit in policy year (t to t+1), indexed by duration t
        S_t = proj.S(S0, float(t - h))  # growth from start of coverage (t=h -> 0)
        pv += S_t * mt.Ax_t1(x, t, i)
    return float(pv)


def pv_renta_temporal(
    mt: MortalityTable, *,
    x: int,
    edad_ini: int,
    edad_fin: int,
    S0: float,
    i: float,
    proj: Projection,
    modo: RentaModo = "anticipada",
) -> float:
    """Temporary life annuity with projected payments.

    Payment window is ages [edad_ini, edad_fin) (edad_fin EXCLUSIVE).
    - anticipada (due): payments at t=h..h+n-1 (i.e., start of each year)
    - vencida (immediate): payments at t=h+1..h+n (end of each year)
    """
    if edad_ini < x:
        raise ValueError("edad_ini debe ser >= x.")
    if edad_fin <= edad_ini:
        raise ValueError("edad_fin debe ser > edad_ini (fin exclusivo).")
    v = _v(i)

    h = int(edad_ini - x)
    n = int(edad_fin - edad_ini)

    pv = 0.0
    if modo == "anticipada":
        # times t = h .. h+n-1
        for t in range(h, h + n):
            S_t = proj.S(S0, float(t - h))
            pv += S_t * mt.Ex_t(x, float(t), i)
    elif modo == "vencida":
        # times t = h+1 .. h+n
        for t in range(h + 1, h + n + 1):
            S_t = proj.S(S0, float((t - 1) - h))
            pv += S_t * mt.Ex_t(x, float(t), i)
    else:
        raise ValueError("modo renta inválido.")
    return float(pv)


def pv_beneficios(mt: MortalityTable, spec: ProductSpec) -> float:
    if spec.kind == "dotal_puro":
        if spec.edad_pago is None:
            raise ValueError("Falta edad_pago.")
        return pv_dotal_puro(mt, x=spec.x, edad_pago=spec.edad_pago, S0=spec.S0, i=spec.i, proj=spec.projection)

    if spec.kind == "seguro_muerte_temporal":
        if spec.edad_ini is None or spec.edad_fin is None:
            raise ValueError("Faltan edad_ini/edad_fin.")
        return pv_seguro_muerte_temporal(
            mt, x=spec.x, edad_ini=spec.edad_ini, edad_fin=spec.edad_fin,
            S0=spec.S0, i=spec.i, proj=spec.projection, diferido_h=spec.diferido_h
        )

    if spec.kind == "renta_temporal":
        if spec.edad_ini is None or spec.edad_fin is None:
            raise ValueError("Faltan edad_ini/edad_fin.")
        return pv_renta_temporal(
            mt, x=spec.x, edad_ini=spec.edad_ini, edad_fin=spec.edad_fin,
            S0=spec.S0, i=spec.i, proj=spec.projection, modo=spec.renta_modo
        )

    raise ValueError(f"Producto no soportado: {spec.kind}")
