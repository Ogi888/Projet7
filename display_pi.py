"""
Raspberry Pi display — Emergency Descent Path Indicator.

Layout
------
┌──────────────────────────────────────────────────────────────┐
│  ⚠ DEPRESSURISATION – DESCENTE D'URGENCE ⚠          13:45  │
│  Pos: 45.830°N 006.870°E   Alt: 35,000 ft   Cap: 180°       │
│  MSA locale: 17,774 ft  [OK]                                 │
├─────────────────────────────────┬────────────────────────────┤
│                                 │ MEILLEURE OPTION            │
│         CARTE / MAP             │ LFML – Marseille Provence   │
│   (matplotlib ou OSM tiles)     │ 142 nm  Cap 185°            │
│                                 │ nm>FL100 : 38 nm            │
│  ● green path  rank 1           ├────────────────────────────┤
│  ● lime  path  rank 2           │ WAYPOINTS                   │
│  ● yellow path rank 3           │ DEPART   45.83N  6.87E     │
│  ● amber path  rank 4           │ WPT01    ...               │
│  ● orange path rank 5           ├────────────────────────────┤
│                                 │ OBSTACLES (<80 nm)          │
│                                 │ ⚠ Mont Blanc  15,774ft     │
├─────────────────────────────────┴────────────────────────────┤
│ Lat[45.83] Lon[6.87] Alt[35000] Cap[180] Vit[280] VSI[2000] │
│                                                   [CALCULER] │
└──────────────────────────────────────────────────────────────┘
"""
import tkinter as tk
from tkinter import font as tkfont
import threading
import time

import descent_calculator as calc
import db_manager as db
from map_view import MapPanel, PATH_COLORS, PATH_LABELS

# ── Colour palette ───────────────────────────────────────────────────────────
BG       = "#0a0a1a"
FG_TITLE = "#ff4040"
FG_WARN  = "#ffaa00"
FG_OK    = "#00dd66"
FG_INFO  = "#80c8ff"
FG_DIM   = "#606080"
FG_WHITE = "#e0e0e0"

PANEL_BG = "#0d1228"
SEP_COLOR = "#252545"


class DescentDisplay:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Descent Path Indicator — Dépressurisation")
        self.root.configure(bg=BG)
        self.root.geometry("1200x760")
        self.root.resizable(True, True)

        self._mono  = tkfont.Font(family="Courier", size=10)
        self._big   = tkfont.Font(family="Courier", size=11, weight="bold")
        self._huge  = tkfont.Font(family="Courier", size=13, weight="bold")
        self._small = tkfont.Font(family="Courier", size=9)

        # State
        self.lat      = 45.83
        self.lon      = 6.87
        self.alt_ft   = 35_000.0
        self.hdg_deg  = 180.0
        self.speed_kt = 280.0
        self.vsi_fpm  = 2_000.0
        self.paths    = []

        self._build_ui()
        self._tick()

    # ── UI layout ────────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Top status bar ────────────────────────────────────────────────────
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=8, pady=(6, 2))

        tk.Label(top, text="⚠  DEPRESSURISATION – DESCENTE D'URGENCE  ⚠",
                 bg=BG, fg=FG_TITLE, font=self._huge).pack(side="left")
        self._lbl_time = tk.Label(top, text="", bg=BG, fg=FG_DIM, font=self._mono)
        self._lbl_time.pack(side="right")

        pos_bar = tk.Frame(self.root, bg=BG)
        pos_bar.pack(fill="x", padx=8)
        self._lbl_pos = tk.Label(pos_bar, text="", bg=BG, fg=FG_INFO, font=self._big)
        self._lbl_pos.pack(side="left")
        self._lbl_msa = tk.Label(pos_bar, text="", bg=BG, fg=FG_OK, font=self._big)
        self._lbl_msa.pack(side="right")

        _sep(self.root)

        # ── Main area ─────────────────────────────────────────────────────────
        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=6, pady=2)
        main.columnconfigure(0, weight=3)   # map
        main.columnconfigure(1, weight=0)   # separator
        main.columnconfigure(2, weight=1)   # info panel
        main.rowconfigure(0, weight=1)

        # Map panel
        self._map_panel = MapPanel(main, width=780, height=520)
        self._map_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        # Vertical separator
        tk.Frame(main, bg=SEP_COLOR, width=1).grid(row=0, column=1, sticky="ns")

        # Right info panel
        right = tk.Frame(main, bg=BG)
        right.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        right.rowconfigure(2, weight=1)
        right.rowconfigure(4, weight=1)
        right.columnconfigure(0, weight=1)

        # Legend strip
        self._legend_frame = tk.Frame(right, bg=PANEL_BG, bd=0)
        self._legend_frame.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self._build_legend()

        _sep(right, orient="h")

        # Best option details
        lf_best = tk.LabelFrame(right, text=" MEILLEURE OPTION ",
                                bg=PANEL_BG, fg=FG_DIM, font=self._small)
        lf_best.grid(row=1, column=0, sticky="ew", pady=(4, 2))
        self._lbl_best = tk.Label(lf_best, text="Calcul en cours…",
                                  bg=PANEL_BG, fg=FG_OK, font=self._big,
                                  justify="left", anchor="w", wraplength=340)
        self._lbl_best.pack(fill="x", padx=4, pady=2)

        _sep(right, orient="h")

        # Waypoints
        lf_wpt = tk.LabelFrame(right, text=" WAYPOINTS ",
                               bg=PANEL_BG, fg=FG_DIM, font=self._small)
        lf_wpt.grid(row=2, column=0, sticky="nsew", pady=(2, 2))
        lf_wpt.rowconfigure(0, weight=1)
        lf_wpt.columnconfigure(0, weight=1)
        self._txt_wpt = _scrolled_text(lf_wpt, self._mono, PANEL_BG, FG_WHITE)
        self._txt_wpt.grid(row=0, column=0, sticky="nsew")

        _sep(right, orient="h")

        # Obstacles
        lf_obs = tk.LabelFrame(right, text=" OBSTACLES (<80 nm) ",
                               bg=PANEL_BG, fg=FG_DIM, font=self._small)
        lf_obs.grid(row=4, column=0, sticky="nsew", pady=(2, 0))
        lf_obs.rowconfigure(0, weight=1)
        lf_obs.columnconfigure(0, weight=1)
        self._txt_obs = _scrolled_text(lf_obs, self._mono, PANEL_BG, FG_WARN)
        self._txt_obs.grid(row=0, column=0, sticky="nsew")

        # ── Bottom input bar ─────────────────────────────────────────────────
        _sep(self.root)
        self._build_inputs()

    # ── Legend strip ─────────────────────────────────────────────────────────

    def _build_legend(self):
        for widget in self._legend_frame.winfo_children():
            widget.destroy()
        tk.Label(self._legend_frame, text="Code couleur :", bg=PANEL_BG,
                 fg=FG_DIM, font=self._small).pack(side="left", padx=(4, 2))
        for i, (color, label) in enumerate(zip(PATH_COLORS, PATH_LABELS)):
            # coloured swatch
            canvas = tk.Canvas(self._legend_frame, width=18, height=12,
                                bg=PANEL_BG, highlightthickness=0)
            canvas.create_rectangle(2, 3, 16, 9, fill=color, outline=color)
            canvas.pack(side="left", padx=1)
            tk.Label(self._legend_frame, text=f"{i+1}", bg=PANEL_BG,
                     fg=color, font=self._small).pack(side="left", padx=(0, 6))

    # ── Input bar ────────────────────────────────────────────────────────────

    def _build_inputs(self):
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=8, pady=4)

        fields = [
            ("Lat",     "45.83"),
            ("Lon",     "6.87"),
            ("Alt ft",  "35000"),
            ("Cap °",   "180"),
            ("Vit kt",  "280"),
            ("VSI fpm", "2000"),
        ]
        self._entries = {}
        for i, (lbl, default) in enumerate(fields):
            tk.Label(bar, text=lbl, bg=BG, fg=FG_DIM,
                     font=self._small).grid(row=0, column=i * 2, padx=(4, 1), sticky="e")
            e = tk.Entry(bar, width=7, bg="#111130", fg=FG_WHITE,
                         insertbackground=FG_WHITE, font=self._small,
                         relief="flat", highlightbackground=SEP_COLOR, highlightthickness=1)
            e.insert(0, default)
            e.grid(row=0, column=i * 2 + 1, padx=(0, 4))
            self._entries[lbl] = e
            e.bind("<Return>", lambda _e: self._on_calculate())

        tk.Button(
            bar, text="  CALCULER  ", bg="#cc2222", fg="white",
            font=self._big, command=self._on_calculate,
            relief="flat", padx=6, pady=2, activebackground="#aa1111",
        ).grid(row=0, column=len(fields) * 2, padx=12)

    # ── Clock / position refresh (every second) ──────────────────────────────

    def _tick(self):
        self._lbl_time.config(text=time.strftime("  %H:%M:%S  "))
        self._lbl_pos.config(
            text=(f"Pos: {_fmt_lat(self.lat)}  {_fmt_lon(self.lon)}"
                  f"   Alt: {int(self.alt_ft):,} ft   Cap: {self.hdg_deg:03.0f}°")
        )
        msa = calc.min_safe_altitude_now(self.lat, self.lon)
        if msa == 0:
            self._lbl_msa.config(text="MSA locale: —", fg=FG_DIM)
        else:
            ok = self.alt_ft >= msa
            self._lbl_msa.config(
                text=f"MSA locale: {msa:,} ft  {'[OK]' if ok else '[⚠ TROP BAS]'}",
                fg=FG_OK if ok else FG_TITLE,
            )
        self.root.after(1_000, self._tick)

    # ── Rendering ────────────────────────────────────────────────────────────

    def _render_info(self):
        if not self.paths:
            return

        best = self.paths[0]
        apt  = best.airport
        clr_txt = "DIRECT — terrain OK" if best.terrain_clear else "⚠ DEVIATION terrain"
        clr_fg  = FG_OK if best.terrain_clear else FG_WARN
        self._lbl_best.config(fg=clr_fg, text=(
            f"{apt['icao']} – {apt['name']}\n"
            f"Distance : {apt['distance_nm']:.0f} nm    Cap : {apt['bearing']:03.0f}°\n"
            f"Alt piste : {apt['elevation_ft']:,} ft\n"
            f"nm > FL100 : {best.min_alt_fl100_nm:.0f} nm\n"
            f"{clr_txt}"
        ))

        # Waypoints
        lines = []
        for wp in best.waypoints:
            flag = "⚠" if wp.min_alt_ft > self.alt_ft else " "
            lines.append(
                f"{flag}{wp.label:<8} {_fmt_lat(wp.latitude)}\n"
                f"         {_fmt_lon(wp.longitude)}\n"
                f"         min {wp.min_alt_ft:,} ft"
            )
        # Secondary options summary
        if len(self.paths) > 1:
            lines.append("\nAutres options :")
            for i, p in enumerate(self.paths[1:], 2):
                color_name = ["lime", "jaune", "ambré", "orange"][min(i-1, 3)]
                a = p.airport
                lines.append(
                    f"  {i}.({color_name}) {a['icao']:4} {a['distance_nm']:4.0f}nm"
                    f" {a['bearing']:03.0f}° score:{p.score:.0f}"
                )
        _set_text(self._txt_wpt, "\n".join(lines))

        # Obstacles
        obs = db.get_obstacles_in_radius(self.lat, self.lon, 80)
        if not obs:
            _set_text(self._txt_obs, "Aucun obstacle dans 80 nm.")
        else:
            obs_lines = []
            for o in obs[:18]:
                below = o["elevation_ft"] + 2_000 > self.alt_ft
                flag  = "⚠⚠" if below else " "
                obs_lines.append(
                    f"{flag} {o['name'][:22]:<22}\n"
                    f"   {o['distance_nm']:5.1f} nm  {o['bearing']:03.0f}°  {o['elevation_ft']:,} ft"
                )
            _set_text(self._txt_obs, "\n".join(obs_lines))

        # Update map
        obs_all = db.get_obstacles_in_radius(self.lat, self.lon, 200)
        self._map_panel.update_map(self.lat, self.lon, self.alt_ft,
                                   self.paths, obs_all)

    # ── User interaction ─────────────────────────────────────────────────────

    def _on_calculate(self):
        try:
            self.lat      = float(self._entries["Lat"].get())
            self.lon      = float(self._entries["Lon"].get())
            self.alt_ft   = float(self._entries["Alt ft"].get())
            self.hdg_deg  = float(self._entries["Cap °"].get())
            self.speed_kt = float(self._entries["Vit kt"].get())
            self.vsi_fpm  = float(self._entries["VSI fpm"].get())
        except ValueError:
            self._lbl_best.config(fg=FG_TITLE, text="Erreur : saisie numérique invalide.")
            return

        self._lbl_best.config(fg=FG_DIM, text="Calcul en cours…")
        threading.Thread(target=self._compute, daemon=True).start()

    def _compute(self):
        paths = calc.compute_descent_paths(
            lat=self.lat, lon=self.lon, altitude_ft=self.alt_ft,
            heading_deg=self.hdg_deg, speed_kt=self.speed_kt,
            descent_rate_fpm=self.vsi_fpm,
        )
        self.paths = paths
        self.root.after(0, self._render_info)

    # ── GPS live feed ────────────────────────────────────────────────────────

    def update_gps(self, lat, lon, alt_ft, hdg_deg=None):
        """Called from a GPS reader thread."""
        self.lat    = lat
        self.lon    = lon
        self.alt_ft = alt_ft
        if hdg_deg is not None:
            self.hdg_deg = hdg_deg
        self.root.after(0, self._compute)


# ── Utility helpers ──────────────────────────────────────────────────────────

def _sep(parent, orient="h"):
    if orient == "h":
        tk.Frame(parent, bg=SEP_COLOR, height=1).pack(fill="x", padx=4, pady=2)
    else:
        tk.Frame(parent, bg=SEP_COLOR, width=1).pack(fill="y", padx=2, side="left")


def _scrolled_text(parent, font, bg, fg):
    frame = tk.Frame(parent, bg=bg)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    txt = tk.Text(frame, bg=bg, fg=fg, font=font, state="disabled",
                  wrap="none", relief="flat", highlightthickness=0,
                  width=30, height=6)
    sb = tk.Scrollbar(frame, orient="vertical", command=txt.yview,
                      bg=bg, troughcolor=bg, activebackground="#303050")
    txt.configure(yscrollcommand=sb.set)
    txt.grid(row=0, column=0, sticky="nsew")
    sb.grid(row=0, column=1, sticky="ns")
    frame.pack(fill="both", expand=True, padx=2, pady=2)
    return txt


def _set_text(widget, text):
    widget.config(state="normal")
    widget.delete("1.0", "end")
    widget.insert("end", text)
    widget.config(state="disabled")


def _fmt_lat(lat):
    return f"{abs(lat):07.3f}°{'N' if lat >= 0 else 'S'}"


def _fmt_lon(lon):
    return f"{abs(lon):08.3f}°{'E' if lon >= 0 else 'W'}"


# ── Entry point ───────────────────────────────────────────────────────────────

def run():
    root = tk.Tk()
    app  = DescentDisplay(root)
    root.mainloop()
    return app


if __name__ == "__main__":
    run()
