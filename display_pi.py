"""
Raspberry Pi display for the emergency descent path calculator.
Uses tkinter (pre-installed on Raspberry Pi OS).

Layout
------
┌──────────────────────────────────────────────────┐
│  DEPRESSURISATION – DESCENTE D'URGENCE           │
│  Pos: 45.83°N 006.87°E   Alt: 35 000 ft          │
│  MSA: 17 774 ft (clearance terrain)              │
├──────────────────────────────────────────────────┤
│  MEILLEURE OPTION : LFML – Marseille Provence    │
│  Distance : 142 nm   Cap : 185°                  │
│  Nm au-dessus FL100 : 38 nm                      │
│  [ROUTE DIRECTE LIBRE DE TERRAIN]                │
├──────────────────────────────────────────────────┤
│  WAYPOINTS                                        │
│  WPT00  45.12°N 006.42°E  min: 15 000 ft         │
│  ...                                              │
├──────────────────────────────────────────────────┤
│  OBSTACLES PROCHES                               │
│  Mont Blanc  12 nm  15 774 ft  cap 045°          │
│  ...                                              │
└──────────────────────────────────────────────────┘
"""
import tkinter as tk
from tkinter import font as tkfont
import threading
import time
import math

import descent_calculator as calc
import db_manager as db

# ── Colour palette ───────────────────────────────────────────────────────────
BG        = "#0a0a1a"
FG_TITLE  = "#ff4040"
FG_WARN   = "#ffaa00"
FG_OK     = "#00dd66"
FG_INFO   = "#80c8ff"
FG_DIM    = "#606080"
FG_WHITE  = "#e0e0e0"
FG_HDG    = "#ffffff"

UPDATE_SEC = 5   # refresh interval when live GPS is connected


class DescentDisplay:
    def __init__(self, root: tk.Tk):
        self.root  = root
        self.root.title("Descent Path Calculator")
        self.root.configure(bg=BG)
        self.root.geometry("900x700")
        self.root.resizable(True, True)

        mono = tkfont.Font(family="Courier", size=11)
        big  = tkfont.Font(family="Courier", size=13, weight="bold")
        huge = tkfont.Font(family="Courier", size=15, weight="bold")

        self._fonts = {"mono": mono, "big": big, "huge": huge}
        self._build_ui()

        # Current state
        self.lat      = 45.83
        self.lon      = 6.87
        self.alt_ft   = 35_000
        self.hdg_deg  = 180
        self.speed_kt = 280
        self.vsi_fpm  = 2_000
        self.paths    = []

        self._refresh()

    # ── UI construction ──────────────────────────────────────────────────────

    def _build_ui(self):
        # ---- Top bar ----
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=6, pady=(6, 2))

        tk.Label(top, text="⚠ DEPRESSURISATION – DESCENTE D'URGENCE ⚠",
                 bg=BG, fg=FG_TITLE, font=self._fonts["huge"]).pack(side="left")

        self._lbl_time = tk.Label(top, text="", bg=BG, fg=FG_DIM,
                                  font=self._fonts["mono"])
        self._lbl_time.pack(side="right")

        # ---- Position bar ----
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=6)
        self._lbl_pos = tk.Label(bar, text="", bg=BG, fg=FG_INFO,
                                 font=self._fonts["big"])
        self._lbl_pos.pack(side="left")
        self._lbl_msa = tk.Label(bar, text="", bg=BG, fg=FG_WARN,
                                 font=self._fonts["big"])
        self._lbl_msa.pack(side="right")

        sep(self.root)

        # ---- Best option panel ----
        self._frame_best = tk.Frame(self.root, bg=BG)
        self._frame_best.pack(fill="x", padx=6, pady=2)
        self._lbl_best = tk.Label(self._frame_best, text="Calcul en cours…",
                                  bg=BG, fg=FG_OK, font=self._fonts["big"],
                                  justify="left", anchor="w")
        self._lbl_best.pack(fill="x")

        sep(self.root)

        # ---- Bottom panes ----
        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="both", expand=True, padx=6, pady=2)

        # Waypoints list
        lf_wpt = tk.LabelFrame(bottom, text="WAYPOINTS", bg=BG, fg=FG_DIM,
                               font=self._fonts["mono"])
        lf_wpt.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self._txt_wpt = tk.Text(lf_wpt, bg=BG, fg=FG_WHITE,
                                font=self._fonts["mono"],
                                state="disabled", width=38, wrap="none",
                                relief="flat", highlightthickness=0)
        self._txt_wpt.pack(fill="both", expand=True)

        # Obstacles list
        lf_obs = tk.LabelFrame(bottom, text="OBSTACLES PROCHES", bg=BG, fg=FG_DIM,
                               font=self._fonts["mono"])
        lf_obs.pack(side="left", fill="both", expand=True)
        self._txt_obs = tk.Text(lf_obs, bg=BG, fg=FG_WARN,
                                font=self._fonts["mono"],
                                state="disabled", width=38, wrap="none",
                                relief="flat", highlightthickness=0)
        self._txt_obs.pack(fill="both", expand=True)

        # ---- Input frame ----
        sep(self.root)
        inp = tk.Frame(self.root, bg=BG)
        inp.pack(fill="x", padx=6, pady=4)
        self._build_inputs(inp)

    def _build_inputs(self, parent):
        fields = [
            ("Lat",    "45.83"),
            ("Lon",    "6.87"),
            ("Alt ft", "35000"),
            ("Cap °",  "180"),
            ("Vit kt", "280"),
            ("VSI fpm","2000"),
        ]
        self._entries = {}
        for i, (lbl, default) in enumerate(fields):
            tk.Label(parent, text=lbl, bg=BG, fg=FG_DIM,
                     font=self._fonts["mono"]).grid(row=0, column=i*2, padx=2)
            e = tk.Entry(parent, width=7, bg="#1a1a2e", fg=FG_WHITE,
                         insertbackground=FG_WHITE, font=self._fonts["mono"])
            e.insert(0, default)
            e.grid(row=0, column=i*2+1, padx=2)
            self._entries[lbl] = e

        tk.Button(parent, text="CALCULER", bg="#cc2222", fg="white",
                  font=self._fonts["big"], command=self._on_calculate,
                  relief="flat", padx=8).grid(row=0, column=len(fields)*2, padx=8)

    # ── Rendering helpers ────────────────────────────────────────────────────

    def _set_text(self, widget, text):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", text)
        widget.config(state="disabled")

    def _refresh(self):
        self._lbl_time.config(
            text=time.strftime("  %H:%M:%S  ")
        )
        self._lbl_pos.config(
            text=(f"Pos: {_fmt_lat(self.lat)}  {_fmt_lon(self.lon)}"
                  f"   Alt: {self.alt_ft:,} ft   Cap: {self.hdg_deg:03.0f}°")
        )
        msa = calc.min_safe_altitude_now(self.lat, self.lon)
        colour = FG_OK if self.alt_ft >= msa else FG_TITLE
        self._lbl_msa.config(
            text=f"MSA: {msa:,} ft", fg=colour
        )

        if self.paths:
            self._render_paths()

        obs = db.get_obstacles_in_radius(self.lat, self.lon, 80)
        self._render_obstacles(obs)

        self.root.after(1_000, self._refresh)

    def _render_paths(self):
        best = self.paths[0]
        apt  = best.airport
        clr  = "[DIRECT – TERRAIN OK]" if best.terrain_clear else "[DEVIA TERRAIN]"
        colour = FG_OK if best.terrain_clear else FG_WARN

        self._lbl_best.config(fg=colour, text=(
            f"MEILLEURE OPTION : {apt['icao']} – {apt['name']}\n"
            f"Distance : {best.direct_distance_nm} nm   "
            f"Cap : {apt['bearing']:03.0f}°   "
            f"Alt piste : {apt['elevation_ft']:,} ft\n"
            f"Nm au-dessus FL100 : {best.min_alt_fl100_nm} nm   "
            f"Score : {best.score}   {clr}"
        ))

        wpt_lines = []
        for wp in best.waypoints:
            flag = "⚠" if wp.min_alt_ft > self.alt_ft else " "
            wpt_lines.append(
                f"{flag}{wp.label:<8} {_fmt_lat(wp.latitude)} {_fmt_lon(wp.longitude)}\n"
                f"         min alt : {wp.min_alt_ft:,} ft"
            )
        self._set_text(self._txt_wpt, "\n".join(wpt_lines))

        # secondary options
        if len(self.paths) > 1:
            lines = ["Autres options :"]
            for p in self.paths[1:]:
                a = p.airport
                lines.append(f"  {a['icao']:4}  {a['distance_nm']:5.0f} nm  "
                              f"cap {a['bearing']:03.0f}°  score {p.score}")
            self._txt_wpt.config(state="normal")
            self._txt_wpt.insert("end", "\n\n" + "\n".join(lines))
            self._txt_wpt.config(state="disabled")

    def _render_obstacles(self, obs):
        if not obs:
            self._set_text(self._txt_obs, "Aucun obstacle dans un rayon de 80 nm.")
            return
        lines = []
        for o in obs[:20]:
            flag = "⚠⚠" if o["elevation_ft"] + 2000 > self.alt_ft else ("⚠" if o["elevation_ft"] > 8000 else " ")
            lines.append(
                f"{flag} {o['name'][:22]:<22}\n"
                f"   {o['distance_nm']:5.1f} nm  {o['bearing']:03.0f}°  "
                f"{o['elevation_ft']:,} ft"
            )
        self._set_text(self._txt_obs, "\n".join(lines))

    # ── Event handlers ───────────────────────────────────────────────────────

    def _on_calculate(self):
        try:
            self.lat      = float(self._entries["Lat"].get())
            self.lon      = float(self._entries["Lon"].get())
            self.alt_ft   = float(self._entries["Alt ft"].get())
            self.hdg_deg  = float(self._entries["Cap °"].get())
            self.speed_kt = float(self._entries["Vit kt"].get())
            self.vsi_fpm  = float(self._entries["VSI fpm"].get())
        except ValueError:
            self._lbl_best.config(fg=FG_TITLE, text="Erreur : valeurs numériques invalides.")
            return

        self._lbl_best.config(fg=FG_DIM, text="Calcul en cours…")
        threading.Thread(target=self._run_calculation, daemon=True).start()

    def _run_calculation(self):
        paths = calc.compute_descent_paths(
            lat=self.lat, lon=self.lon, altitude_ft=self.alt_ft,
            heading_deg=self.hdg_deg, speed_kt=self.speed_kt,
            descent_rate_fpm=self.vsi_fpm,
        )
        self.paths = paths
        self.root.after(0, self._render_paths)

    def update_gps(self, lat, lon, alt_ft, hdg_deg=None):
        """Call from an external GPS thread to push live data."""
        self.lat   = lat
        self.lon   = lon
        self.alt_ft = alt_ft
        if hdg_deg is not None:
            self.hdg_deg = hdg_deg
        self.root.after(0, self._run_calculation)


# ── Utilities ────────────────────────────────────────────────────────────────

def sep(parent):
    tk.Frame(parent, bg="#303050", height=1).pack(fill="x", padx=6, pady=2)


def _fmt_lat(lat):
    hem = "N" if lat >= 0 else "S"
    return f"{abs(lat):07.3f}°{hem}"


def _fmt_lon(lon):
    hem = "E" if lon >= 0 else "W"
    return f"{abs(lon):08.3f}°{hem}"


# ── Entry point ───────────────────────────────────────────────────────────────

def run():
    root = tk.Tk()
    app  = DescentDisplay(root)
    root.mainloop()
    return app


if __name__ == "__main__":
    run()
