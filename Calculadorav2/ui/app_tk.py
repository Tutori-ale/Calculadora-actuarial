from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from pathlib import Path

from actuarial.tables import load_mortality_table
from actuarial.mortality import MortalityTable
from actuarial.projections import Projection
from actuarial.products import ProductSpec, pv_beneficios
from actuarial.premiums import PremiumSpec, prima_neta
from actuarial.pricing import ExpenseSpec, tarifa


class ActuarialApp(ttk.Frame):
    def __init__(self, master: tk.Tk, *, default_excel: Path | None = None):
        super().__init__(master, padding=12)
        self.master.title("Cotizador Actuarial (Desktop • Python/Tkinter)")
        self.grid(sticky="nsew")
        self.master.columnconfigure(0, weight=1)
        self.master.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.excel_path = tk.StringVar(value=str(default_excel) if default_excel else "tabla_mortalidad.xlsx")

        # cache: {sheet: MortalityTable}
        self._mt_cache: dict[str, MortalityTable] = {}
        self._last_sheet: str | None = None

        self._build_ui()
        self._on_product_change()
        self._on_projection_change()
        self._on_prem_mode_change()

    def _build_ui(self):
        # --- Top: file + base parameters
        top = ttk.LabelFrame(self, text="Parámetros base")
        top.grid(row=0, column=0, sticky="ew", padx=2, pady=6)
        for c in range(6):
            top.columnconfigure(c, weight=1)

        ttk.Label(top, text="Excel tabla:").grid(row=0, column=0, sticky="w")
        ttk.Entry(top, textvariable=self.excel_path, width=40).grid(row=0, column=1, columnspan=3, sticky="ew", padx=4)
        ttk.Button(top, text="Buscar...", command=self._pick_excel).grid(row=0, column=4, sticky="ew", padx=4)
        ttk.Button(top, text="Recargar tabla", command=self._clear_cache).grid(row=0, column=5, sticky="ew", padx=4)

        self.sexo = tk.StringVar(value="mujeres")
        ttk.Label(top, text="Sexo:").grid(row=1, column=0, sticky="w")
        ttk.Combobox(top, textvariable=self.sexo, values=["mujeres", "hombres"], state="readonly", width=12).grid(row=1, column=1, sticky="w", padx=4)

        self.edad_x = tk.StringVar(value="30")
        ttk.Label(top, text="Edad x:").grid(row=1, column=2, sticky="w")
        ttk.Entry(top, textvariable=self.edad_x, width=8).grid(row=1, column=3, sticky="w", padx=4)

        self.i = tk.StringVar(value="0.05")
        ttk.Label(top, text="Interés i (efectivo anual):").grid(row=1, column=4, sticky="w")
        ttk.Entry(top, textvariable=self.i, width=10).grid(row=1, column=5, sticky="w", padx=4)

        # --- Product
        prod = ttk.LabelFrame(self, text="Producto")
        prod.grid(row=1, column=0, sticky="ew", padx=2, pady=6)
        for c in range(8):
            prod.columnconfigure(c, weight=1)

        self.producto = tk.StringVar(value="dotal_puro")
        ttk.Label(prod, text="Tipo:").grid(row=0, column=0, sticky="w")
        cb = ttk.Combobox(prod, textvariable=self.producto, state="readonly",
                          values=["dotal_puro", "seguro_muerte_temporal", "renta_temporal"], width=24)
        cb.grid(row=0, column=1, sticky="w", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_product_change())

        self.S0 = tk.StringVar(value="100000")
        ttk.Label(prod, text="S0 (capital):").grid(row=0, column=2, sticky="w")
        ttk.Entry(prod, textvariable=self.S0, width=14).grid(row=0, column=3, sticky="w", padx=4)

        # Dotal
        self.edad_pago = tk.StringVar(value="65")
        self.lbl_edad_pago = ttk.Label(prod, text="Edad pago:")
        self.ent_edad_pago = ttk.Entry(prod, textvariable=self.edad_pago, width=10)

        # Temporal / Renta
        self.edad_ini = tk.StringVar(value="30")
        self.edad_fin = tk.StringVar(value="40")
        self.lbl_edad_ini = ttk.Label(prod, text="Edad inicio:")
        self.ent_edad_ini = ttk.Entry(prod, textvariable=self.edad_ini, width=10)
        self.lbl_edad_fin = ttk.Label(prod, text="Edad fin (EXCLUSIVA):")
        self.ent_edad_fin = ttk.Entry(prod, textvariable=self.edad_fin, width=10)

        self.renta_modo = tk.StringVar(value="anticipada")
        self.lbl_renta = ttk.Label(prod, text="Modo renta:")
        self.cb_renta = ttk.Combobox(prod, textvariable=self.renta_modo, state="readonly",
                                     values=["anticipada", "vencida"], width=14)

        # --- Projection
        proj = ttk.LabelFrame(self, text="Proyección de S_t")
        proj.grid(row=2, column=0, sticky="ew", padx=2, pady=6)
        for c in range(8):
            proj.columnconfigure(c, weight=1)

        self.proj_mode = tk.StringVar(value="constante")
        ttk.Label(proj, text="Modo:").grid(row=0, column=0, sticky="w")
        cbp = ttk.Combobox(proj, textvariable=self.proj_mode, state="readonly",
                           values=["constante", "geometrica", "lineal_abs"], width=14)
        cbp.grid(row=0, column=1, sticky="w", padx=4)
        cbp.bind("<<ComboboxSelected>>", lambda e: self._on_projection_change())

        self.r = tk.StringVar(value="0.00")
        self.inc = tk.StringVar(value="0.00")
        self.lbl_r = ttk.Label(proj, text="r (0..1):")
        self.ent_r = ttk.Entry(proj, textvariable=self.r, width=10)
        self.lbl_inc = ttk.Label(proj, text="inc:")
        self.ent_inc = ttk.Entry(proj, textvariable=self.inc, width=10)

        # --- Premiums
        prem = ttk.LabelFrame(self, text="Primas")
        prem.grid(row=3, column=0, sticky="ew", padx=2, pady=6)
        for c in range(10):
            prem.columnconfigure(c, weight=1)

        self.prem_mode = tk.StringVar(value="PPU")
        ttk.Label(prem, text="Modo:").grid(row=0, column=0, sticky="w")
        cbm = ttk.Combobox(prem, textvariable=self.prem_mode, state="readonly",
                           values=["PPU", "Anual", "Fraccionada"], width=14)
        cbm.grid(row=0, column=1, sticky="w", padx=4)
        cbm.bind("<<ComboboxSelected>>", lambda e: self._on_prem_mode_change())

        self.term_pago = tk.StringVar(value="10")
        ttk.Label(prem, text="term_pago (años):").grid(row=0, column=2, sticky="w")
        self.ent_term_pago = ttk.Entry(prem, textvariable=self.term_pago, width=10)
        self.ent_term_pago.grid(row=0, column=3, sticky="w", padx=4)

        self.m_pag = tk.StringVar(value="12")
        ttk.Label(prem, text="m_pag (pagos/año):").grid(row=0, column=4, sticky="w")
        self.ent_m_pag = ttk.Entry(prem, textvariable=self.m_pag, width=10)
        self.ent_m_pag.grid(row=0, column=5, sticky="w", padx=4)

        # --- Expenses
        exp = ttk.LabelFrame(self, text="Gastos / Tarifa")
        exp.grid(row=4, column=0, sticky="ew", padx=2, pady=6)
        for c in range(12):
            exp.columnconfigure(c, weight=1)

        self.alpha_S = tk.StringVar(value="0.00")
        self.beta_S = tk.StringVar(value="0.00")
        self.gamma_P = tk.StringVar(value="0.00")
        self.delta_P = tk.StringVar(value="0.00")
        self.lambda_ = tk.StringVar(value="0.00")
        self.umbral = tk.StringVar(value="0.30")

        def add_row(r, c, label, var):
            ttk.Label(exp, text=label).grid(row=r, column=c, sticky="w")
            ttk.Entry(exp, textvariable=var, width=10).grid(row=r, column=c+1, sticky="w", padx=4)

        add_row(0, 0, "alpha_S (% de S0):", self.alpha_S)
        add_row(0, 2, "beta_S (% por pago):", self.beta_S)
        add_row(0, 4, "gamma_P (% 1er pago):", self.gamma_P)
        add_row(0, 6, "delta_P (% cada pago):", self.delta_P)
        add_row(0, 8, "lambda_ (margen):", self.lambda_)
        add_row(0, 10, "umbral loading:", self.umbral)

        # --- Actions + results
        act = ttk.Frame(self)
        act.grid(row=5, column=0, sticky="ew", padx=2, pady=6)
        act.columnconfigure(0, weight=1)
        ttk.Button(act, text="Cotizar", command=self._cotizar).grid(row=0, column=0, sticky="w")

        res = ttk.LabelFrame(self, text="Resultados")
        res.grid(row=6, column=0, sticky="nsew", padx=2, pady=6)
        self.rowconfigure(6, weight=1)
        res.columnconfigure(0, weight=1)
        res.rowconfigure(2, weight=1)

        self.out_vp = tk.StringVar(value="—")
        self.out_pp = tk.StringVar(value="—")
        self.out_pt = tk.StringVar(value="—")
        self.out_loading = tk.StringVar(value="—")
        self.out_riesgo = tk.StringVar(value="—")

        grid = ttk.Frame(res)
        grid.grid(row=0, column=0, sticky="ew")
        for c in range(10):
            grid.columnconfigure(c, weight=1)

        ttk.Label(grid, text="VP Beneficios:").grid(row=0, column=0, sticky="w")
        ttk.Label(grid, textvariable=self.out_vp).grid(row=0, column=1, sticky="w")
        ttk.Label(grid, text="Prima neta (por pago):").grid(row=0, column=2, sticky="w")
        ttk.Label(grid, textvariable=self.out_pp).grid(row=0, column=3, sticky="w")
        ttk.Label(grid, text="Prima tarifa (por pago):").grid(row=0, column=4, sticky="w")
        ttk.Label(grid, textvariable=self.out_pt).grid(row=0, column=5, sticky="w")
        ttk.Label(grid, text="Loading:").grid(row=0, column=6, sticky="w")
        ttk.Label(grid, textvariable=self.out_loading).grid(row=0, column=7, sticky="w")
        ttk.Label(grid, text="Riesgo:").grid(row=0, column=8, sticky="w")
        ttk.Label(grid, textvariable=self.out_riesgo).grid(row=0, column=9, sticky="w")

        ttk.Label(res, text="Detalle (supuestos y convención de edades):").grid(row=1, column=0, sticky="w", pady=(8,2))
        self.txt = tk.Text(res, height=10, wrap="word")
        self.txt.grid(row=2, column=0, sticky="nsew")
        self.txt.configure(state="disabled")

    def _pick_excel(self):
        p = filedialog.askopenfilename(title="Selecciona tabla_mortalidad.xlsx", filetypes=[("Excel", "*.xlsx")])
        if p:
            self.excel_path.set(p)
            self._clear_cache()

    def _clear_cache(self):
        self._mt_cache.clear()
        self._last_sheet = None
        messagebox.showinfo("Tabla", "Cache limpiada. Se recargará en la próxima cotización.")

    def _on_product_change(self):
        kind = self.producto.get()

        # clear grid placements first
        for w in (self.lbl_edad_pago, self.ent_edad_pago,
                  self.lbl_edad_ini, self.ent_edad_ini,
                  self.lbl_edad_fin, self.ent_edad_fin,
                  self.lbl_renta, self.cb_renta):
            w.grid_forget()

        if kind == "dotal_puro":
            self.lbl_edad_pago.grid(row=1, column=0, sticky="w", padx=(0,4), pady=(6,0))
            self.ent_edad_pago.grid(row=1, column=1, sticky="w", padx=4, pady=(6,0))
        elif kind in ("seguro_muerte_temporal", "renta_temporal"):
            self.lbl_edad_ini.grid(row=1, column=0, sticky="w", padx=(0,4), pady=(6,0))
            self.ent_edad_ini.grid(row=1, column=1, sticky="w", padx=4, pady=(6,0))
            self.lbl_edad_fin.grid(row=1, column=2, sticky="w", padx=(0,4), pady=(6,0))
            self.ent_edad_fin.grid(row=1, column=3, sticky="w", padx=4, pady=(6,0))
            if kind == "renta_temporal":
                self.lbl_renta.grid(row=1, column=4, sticky="w", padx=(0,4), pady=(6,0))
                self.cb_renta.grid(row=1, column=5, sticky="w", padx=4, pady=(6,0))

    def _on_projection_change(self):
        for w in (self.lbl_r, self.ent_r, self.lbl_inc, self.ent_inc):
            w.grid_forget()
        mode = self.proj_mode.get()
        if mode == "geometrica":
            self.lbl_r.grid(row=0, column=2, sticky="w")
            self.ent_r.grid(row=0, column=3, sticky="w", padx=4)
        elif mode == "lineal_abs":
            self.lbl_inc.grid(row=0, column=2, sticky="w")
            self.ent_inc.grid(row=0, column=3, sticky="w", padx=4)

    def _on_prem_mode_change(self):
        mode = self.prem_mode.get()
        # default: hide optional
        self.ent_term_pago.configure(state="disabled")
        self.ent_m_pag.configure(state="disabled")
        if mode == "Anual":
            self.ent_term_pago.configure(state="normal")
        elif mode == "Fraccionada":
            self.ent_term_pago.configure(state="normal")
            self.ent_m_pag.configure(state="normal")

    def _get_mt(self, sheet: str) -> MortalityTable:
        if sheet in self._mt_cache:
            return self._mt_cache[sheet]

        excel = Path(self.excel_path.get()).expanduser()
        if not excel.exists():
            raise FileNotFoundError(f"No se encontró el Excel: {excel}")

        df, rep = load_mortality_table(excel, sheet=sheet)
        if not rep.ok:
            raise ValueError("Tabla inválida:\n- " + "\n- ".join(rep.errors))
        if rep.warnings:
            messagebox.showwarning("Advertencias de tabla", "Se continuará, pero revisa:\n- " + "\n- ".join(rep.warnings))

        mt = MortalityTable.from_df(df)
        self._mt_cache[sheet] = mt
        return mt

    def _cotizar(self):
        try:
            sheet = self.sexo.get()
            mt = self._get_mt(sheet)

            x = int(self.edad_x.get())
            i = float(self.i.get())
            if i < 0:
                raise ValueError("Según supuestos estándar, i debe ser >= 0 (bloqueado en esta app).")
            if x < int(mt.df['x'].iloc[0]) or x > mt.omega:
                raise ValueError(f"Edad x fuera de tabla. Rango: [{int(mt.df['x'].iloc[0])}, {mt.omega}]")

            S0 = float(self.S0.get())
            if S0 < 0:
                raise ValueError("S0 debe ser >=0")

            # projection
            mode = self.proj_mode.get()
            if mode == "constante":
                proj = Projection("constante")
            elif mode == "geometrica":
                r = float(self.r.get())
                proj = Projection("geometrica", r=r)
            elif mode == "lineal_abs":
                inc = float(self.inc.get())
                proj = Projection("lineal_abs", inc=inc)
            else:
                raise ValueError("Modo de proyección inválido.")

            # product
            kind = self.producto.get()
            spec = ProductSpec(kind=kind, x=x, S0=S0, i=i, projection=proj)

            detalle_prod = ""
            if kind == "dotal_puro":
                edad_pago = int(self.edad_pago.get())
                spec = ProductSpec(kind=kind, x=x, S0=S0, i=i, projection=proj, edad_pago=edad_pago)
                detalle_prod = f"Dotal puro: paga en edad_pago={edad_pago} si sobrevive."
            else:
                edad_ini = int(self.edad_ini.get())
                edad_fin = int(self.edad_fin.get())
                if edad_fin <= edad_ini:
                    raise ValueError("edad_fin debe ser > edad_ini (fin EXCLUSIVO).")
                if kind == "seguro_muerte_temporal":
                    spec = ProductSpec(kind=kind, x=x, S0=S0, i=i, projection=proj, edad_ini=edad_ini, edad_fin=edad_fin, diferido_h=edad_ini-x)
                    detalle_prod = f"Seguro muerte temporal: cobertura edades [{edad_ini}, {edad_fin}) (fin EXCLUSIVO)."
                else:
                    modo_r = self.renta_modo.get()
                    spec = ProductSpec(kind=kind, x=x, S0=S0, i=i, projection=proj, edad_ini=edad_ini, edad_fin=edad_fin, renta_modo=modo_r)
                    detalle_prod = f"Renta temporal ({modo_r}): pagos en edades [{edad_ini}, {edad_fin}) (fin EXCLUSIVO)."

            vpB = pv_beneficios(mt, spec)

            # premiums
            pmode = self.prem_mode.get()
            if pmode == "PPU":
                prem = PremiumSpec(mode="PPU")
            elif pmode == "Anual":
                prem = PremiumSpec(mode="Anual", term_pago=int(self.term_pago.get()))
            else:
                prem = PremiumSpec(mode="Fraccionada", term_pago=int(self.term_pago.get()), m_pag=int(self.m_pag.get()))

            pp = prima_neta(mt, x=x, i=i, vp_beneficios=vpB, prem=prem)

            # expenses
            exp = ExpenseSpec(
                alpha_S=float(self.alpha_S.get()),
                beta_S=float(self.beta_S.get()),
                gamma_P=float(self.gamma_P.get()),
                delta_P=float(self.delta_P.get()),
                lambda_=float(self.lambda_.get()),
            )
            res = tarifa(mt, x=x, i=i, S0=S0, vp_beneficios=vpB, prem=prem, exp=exp)

            umbral = float(self.umbral.get())
            riesgo = "OK"
            if res.loading >= umbral:
                riesgo = "ALTO"

            self.out_vp.set(f"{res.vp_beneficios:,.6f}")
            self.out_pp.set(f"{res.pp_neta:,.6f}")
            self.out_pt.set(f"{res.pt_tarifa:,.6f}")
            self.out_loading.set(f"{100.0*res.loading:,.2f}%")
            self.out_riesgo.set(riesgo)

            self._set_detalle(
                mt=mt,
                sheet=sheet,
                x=x,
                i=i,
                spec=spec,
                prem=prem,
                exp=exp,
                umbral=umbral,
                riesgo=riesgo,
                detalle_prod=detalle_prod,
                vpB=vpB,
                pp=pp,
                res=res,
            )

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _set_detalle(self, *, mt, sheet, x, i, spec, prem, exp, umbral, riesgo, detalle_prod, vpB, pp, res):
        txt = []
        txt.append("SUPUESTOS Y CONVENCIONES (resumen):")
        txt.append("- Tabla discreta anual por sexo (hoja del Excel).")
        txt.append("- UDD (Uniform Distribution of Deaths) para tiempos fraccionarios en primas fraccionadas.")
        txt.append("- Convención de edades de fin: edad_fin es EXCLUSIVA en seguro temporal y renta.")
        txt.append("- Primas pagaderas en anticipado (primera a t=0) en el schedule elegido.")
        txt.append("")
        txt.append(f"TABLA: {sheet} | omega={mt.omega}")
        txt.append(f"INPUTS: x={x}, i={i}, S0={spec.S0}")
        txt.append("")
        txt.append("PRODUCTO:")
        txt.append(f"- {detalle_prod}")
        txt.append(f"- Proyección S_t: {spec.projection.mode} (r={spec.projection.r}, inc={spec.projection.inc})")
        txt.append("")
        txt.append("PRIMAS:")
        txt.append(f"- Modo: {prem.mode} | term_pago={prem.term_pago} | m_pag={prem.m_pag}")
        txt.append("")
        txt.append("GASTOS / TARIFA (una convención coherente):")
        txt.append(f"- alpha_S={exp.alpha_S} (sobre S0, inicial), beta_S={exp.beta_S} (sobre S0, cada pago)")
        txt.append(f"- gamma_P={exp.gamma_P} (sobre PT, 1er pago), delta_P={exp.delta_P} (sobre PT, cada pago)")
        txt.append(f"- lambda_={exp.lambda_} (margen sobre VP beneficios)")
        txt.append("")
        txt.append("RESULTADOS:")
        txt.append(f"- VP Beneficios = {vpB:.6f}")
        txt.append(f"- Prima neta (por pago) = {pp:.6f}")
        txt.append(f"- Prima tarifa (por pago) = {res.pt_tarifa:.6f}")
        txt.append(f"- Loading = (PT-PP)/PT = {res.loading:.6f} => {100*res.loading:.2f}%")
        txt.append(f"- Umbral loading = {umbral:.3f} => Riesgo: {riesgo}")

        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(txt))
        self.txt.configure(state="disabled")


def launch(default_excel: Path | None = None):
    root = tk.Tk()
    root.geometry("1100x700")
    ActuarialApp(root, default_excel=default_excel)
    root.mainloop()
