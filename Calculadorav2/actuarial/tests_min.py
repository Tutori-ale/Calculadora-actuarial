from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from .tables import load_mortality_table
from .mortality import MortalityTable
from .projections import Projection
from .products import pv_dotal_puro, pv_renta_temporal
from .premiums import PremiumSpec, vp_primas_unitarias, prima_neta
from .pricing import ExpenseSpec, tarifa


def _dummy_df():
    # Simple 3-age table: x=0,1,2 (omega=2)
    # q0=0.2, q1=0.5, q2=1.0
    return pd.DataFrame({
        "x": [0, 1, 2],
        "q": [0.2, 0.5, 1.0],
    })


def run():
    # 1) Identidad p+q≈1
    df = _dummy_df()
    df2 = df.copy()
    # reconstruct via loader internal logic mimic:
    from .tables import _reconstruct_from_x_q  # type: ignore
    r = _reconstruct_from_x_q(df2, radix=100000.0)
    assert max(abs((r["p"] + r["q"]) - 1.0)) < 1e-12

    # 2) Reconstrucción l,d consistente
    # l0=100000, d0=20000, l1=80000, d1=40000, l2=40000, d2=40000
    assert abs(r.loc[0, "l"] - 100000.0) < 1e-6
    assert abs(r.loc[0, "d"] - 20000.0) < 1e-2
    assert abs(r.loc[1, "l"] - 80000.0) < 1e-2
    assert abs(r.loc[2, "l"] - 40000.0) < 1e-2

    mt = MortalityTable.from_df(r)

    # 3) tpx(x,0)=1 si lx>0
    assert abs(mt.tpx(0, 0.0) - 1.0) < 1e-12

    i = 0.0
    proj = Projection("constante")

    # 4) vp_dotal_constante por sumatoria coincide con E(x;t)*S
    vp_d = pv_dotal_puro(mt, x=0, edad_pago=2, S0=100.0, i=i, proj=proj)
    # With i=0, E(0;2)=p(0;2)=l2/l0=0.4
    assert abs(vp_d - 40.0) < 1e-6

    # 5) renta anticipada vs sumatoria conocida
    # renta due from edad_ini=0 to edad_fin=2 (n=2): payments at t=0 and t=1
    vp_a = pv_renta_temporal(mt, x=0, edad_ini=0, edad_fin=2, S0=100.0, i=i, proj=proj, modo="anticipada")
    # PV = 100*E(0;0)+100*E(0;1)=100*1 + 100*0.8 = 180
    assert abs(vp_a - 180.0) < 1e-6

    # 6) renta vencida vs sumatoria conocida
    vp_v = pv_renta_temporal(mt, x=0, edad_ini=0, edad_fin=2, S0=100.0, i=i, proj=proj, modo="vencida")
    # payments at t=1 and t=2: 100*p(0;1)+100*p(0;2)=100*0.8+100*0.4=120
    assert abs(vp_v - 120.0) < 1e-6

    # 7) prima neta periódica = VPbenef/VPprimas
    prem = PremiumSpec(mode="Anual", term_pago=2)
    vpP = vp_primas_unitarias(mt, x=0, i=i, prem=prem)
    pp = prima_neta(mt, x=0, i=i, vp_beneficios=vp_d, prem=prem)
    assert abs(pp - (vp_d / vpP)) < 1e-12

    # 8) loading no explota y da 0 si PT<=0
    exp = ExpenseSpec(alpha_S=0.0, beta_S=0.0, gamma_P=10.0, delta_P=0.0, lambda_=0.0)  # makes denom negative
    res = tarifa(mt, x=0, i=i, S0=100.0, vp_beneficios=vp_d, prem=prem, exp=exp)
    assert res.pt_tarifa == 0.0
    assert res.loading == 0.0

    print("OK: tests_min (8 asserts)")

if __name__ == "__main__":
    run()
