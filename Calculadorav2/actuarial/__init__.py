"""Actuarial core package (pure functions, testable).

Conventions (applied consistently across app):
- Ages are integers from mortality table.
- Durations are in years. For products with an end age (edad_fin), we interpret it as EXCLUSIVE:
    n = edad_fin - edad_ini
    years included: edad_ini, ..., edad_fin-1
- Premiums are paid in advance (first payment at t=0) on the selected schedule.
- Benefits are:
    * Pure endowment (dotal puro): paid at time t (exact), contingent on survival to t.
    * Term insurance (muerte temporal): paid at end of year of death (discrete), within coverage years.
    * Temporary annuity (renta): due (anticipada) at t=0..n-1 or immediate (vencida) at t=1..n.
- Fractional times (t not integer) use UDD (Uniform Distribution of Deaths) within each year.
"""

from .tables import load_mortality_table
from .mortality import MortalityTable
