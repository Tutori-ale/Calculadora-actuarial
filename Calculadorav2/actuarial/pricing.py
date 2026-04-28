from __future__ import annotations

from dataclasses import dataclass

from .mortality import MortalityTable
from .premiums import PremiumSpec, vp_primas_unitarias, prima_neta


@dataclass(frozen=True)
class ExpenseSpec:
    # percentages
    alpha_S: float = 0.0   # initial % over S0
    beta_S: float = 0.0    # periodic % over S0 (each premium payment)
    gamma_P: float = 0.0   # initial % over PT (first premium)
    delta_P: float = 0.0   # periodic % over PT (each premium payment, incl. first)
    lambda_: float = 0.0   # safety margin over pure PV benefits

    def validate(self) -> None:
        for name, v in [
            ("alpha_S", self.alpha_S),
            ("beta_S", self.beta_S),
            ("gamma_P", self.gamma_P),
            ("delta_P", self.delta_P),
            ("lambda_", self.lambda_),
        ]:
            if v < 0:
                raise ValueError(f"{name} debe ser >=0.")
        if self.delta_P >= 1.0:
            raise ValueError("delta_P debe ser <1 para evitar denominador no positivo.")


@dataclass(frozen=True)
class PricingResult:
    vp_beneficios: float
    pp_neta: float
    pt_tarifa: float
    loading: float


def tarifa(
    mt: MortalityTable,
    *,
    x: int,
    i: float,
    S0: float,
    vp_beneficios: float,
    prem: PremiumSpec,
    exp: ExpenseSpec,
) -> PricingResult:
    """Compute net and tariff premium per payment, with a single coherent convention.

    We solve PT from present-value balance:

        PV(PT premiums) = (1+lambda)*PV(B) + alpha*S0 + beta*S0*PV(P_unit) + gamma*PT + delta*PT*PV(P_unit)

    Premiums are assumed paid in advance on the chosen schedule (first payment at t=0),
    consistent with vp_primas_unitarias().

    So:

        PT * PV_P = RHS + gamma*PT + delta*PT*PV_P
        PT * ( (1-delta)*PV_P - gamma ) = RHS

    where PV_P is PV of unit premium stream (amount=1 each payment).
    """
    if i < 0:
        raise ValueError("i debe ser >=0.")
    exp.validate()
    prem.validate()

    PV_P = vp_primas_unitarias(mt, x=x, i=i, prem=prem)
    PP = prima_neta(mt, x=x, i=i, vp_beneficios=vp_beneficios, prem=prem)

    RHS = (1.0 + exp.lambda_) * vp_beneficios + (exp.alpha_S * S0) + (exp.beta_S * S0) * PV_P
    denom = (1.0 - exp.delta_P) * PV_P - exp.gamma_P

    if denom <= 0:
        PT = 0.0
    else:
        PT = RHS / denom

    loading = 0.0
    if PT > 0:
        loading = (PT - PP) / PT

    return PricingResult(
        vp_beneficios=float(vp_beneficios),
        pp_neta=float(PP),
        pt_tarifa=float(PT),
        loading=float(loading),
    )
