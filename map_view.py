"""
MapPanel — graphical descent-path display.

Backend priority
----------------
1. tkintermapview   tile-based interactive map (OSM, needs network + tkinter)
2. matplotlib       vector canvas, fully offline, embedded in tkinter

Color coding (green → orange, best → worst)
--------------------------------------------
  Rank 1  #00dd44  green
  Rank 2  #88dd00  lime
  Rank 3  #dddd00  yellow
  Rank 4  #dd8800  amber
  Rank 5  #dd4400  orange
"""
import math

# ── tkinter (optional – not available in headless / test environments) ────────
try:
    import tkinter as tk
    _HAS_TK = True
except Exception:
    tk = None          # type: ignore
    _HAS_TK = False

# ── tkintermapview (optional, needs tkinter + network) ───────────────────────
try:
    import tkintermapview as _tmv
    _HAS_TMV = _HAS_TK
except Exception:
    _HAS_TMV = False

# ── matplotlib ───────────────────────────────────────────────────────────────
try:
    import matplotlib
    if _HAS_TK:
        matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    import matplotlib.patches as mpl_patches
    import matplotlib.patheffects as pe
    if _HAS_TK:
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    _HAS_MPL = True
except Exception:
    _HAS_MPL = False

# ── Constants ────────────────────────────────────────────────────────────────
BG          = "#0a0a1a"
MAP_BG      = "#0d1228"
GRID_COLOR  = "#1a2040"
WATER_COLOR = "#0d2040"

PATH_COLORS  = ["#00dd44", "#88dd00", "#dddd00", "#dd8800", "#dd4400"]
PATH_LABELS  = ["Option 1 — Meilleure", "Option 2", "Option 3", "Option 4", "Option 5"]
PATH_WIDTHS  = [3.5, 2.5, 2.0, 2.0, 2.0]
PATH_ALPHAS  = [1.0, 0.85, 0.75, 0.65, 0.60]

OBS_COLOR    = "#ff4400"
APT_COLOR_FN = lambda rank: PATH_COLORS[min(rank, len(PATH_COLORS) - 1)]
AC_COLOR     = "#ffffff"


def _zoom_for_range(dist_nm: float) -> int:
    thresholds = [(20, 11), (40, 10), (80, 9), (150, 8), (300, 7)]
    for t, z in thresholds:
        if dist_nm <= t:
            return z
    return 6


# ── Public class ─────────────────────────────────────────────────────────────

class MapPanel:
    """
    Drop-in tkinter widget wrapping a geographic map.
    Use `.pack(**kw)` or `.grid(**kw)` to place it.

    Call `update_map(lat, lon, alt_ft, paths, obstacles)` to refresh.
    """

    def __init__(self, parent, width: int = 700, height: int = 500):
        self._w = width
        self._h = height
        self._obstacles: list = []

        self.frame = tk.Frame(parent, bg=BG, width=width, height=height)  # type: ignore[union-attr]

        if _HAS_TMV:
            self._backend = "tmv"
            self._build_tmv()
        elif _HAS_MPL:
            self._backend = "mpl"
            self._build_mpl()
        else:
            self._backend = "none"
            tk.Label(                                                       # type: ignore[union-attr]
                self.frame,
                text="Carte indisponible\n(pip install matplotlib tkintermapview)",
                bg=BG, fg="#606080", font=("Courier", 11),
            ).pack(expand=True)

    # convenience geometry wrappers
    def pack(self, **kw):  self.frame.pack(**kw)
    def grid(self, **kw):  self.frame.grid(**kw)

    # ── tkintermapview backend ───────────────────────────────────────────────

    def _build_tmv(self):
        self._map      = _tmv.TkinterMapView(self.frame, width=self._w, height=self._h, corner_radius=0)
        self._map.pack(fill="both", expand=True)
        self._path_refs   = []
        self._marker_refs = []

    def _update_tmv(self, lat, lon, alt_ft, paths):
        for r in self._path_refs:   r.delete()
        for r in self._marker_refs: r.delete()
        self._path_refs.clear()
        self._marker_refs.clear()

        self._map.set_position(lat, lon)
        if paths:
            self._map.set_zoom(_zoom_for_range(max(p.direct_distance_nm for p in paths)))

        # Draw worst → best (best rendered last = on top)
        for i, path in enumerate(reversed(paths)):
            rank  = len(paths) - 1 - i
            color = PATH_COLORS[min(rank, len(PATH_COLORS) - 1)]
            lw    = PATH_WIDTHS[min(rank, len(PATH_WIDTHS) - 1)]
            coords = [(wp.latitude, wp.longitude) for wp in path.waypoints]
            if len(coords) >= 2:
                r = self._map.set_path(coords, color=color, width=int(lw))
                self._path_refs.append(r)

        for i, path in enumerate(paths):
            apt   = path.airport
            color = APT_COLOR_FN(i)
            r = self._map.set_marker(
                apt["latitude"], apt["longitude"],
                text=f"{apt['icao']}  {apt['distance_nm']:.0f} nm",
                marker_color_circle=color, marker_color_outside=color,
            )
            self._marker_refs.append(r)

        r = self._map.set_marker(
            lat, lon,
            text=f"  ✈  {int(alt_ft):,} ft",
            marker_color_circle=AC_COLOR, marker_color_outside="#0055ff",
        )
        self._marker_refs.append(r)

    # ── matplotlib backend ───────────────────────────────────────────────────

    def _build_mpl(self):
        self._fig = Figure(
            figsize=(self._w / 100, self._h / 100), dpi=100,
            facecolor=BG, tight_layout=True,
        )
        self._ax = self._fig.add_subplot(111, facecolor=MAP_BG)
        self._canvas_mpl = FigureCanvasTkAgg(self._fig, master=self.frame)
        self._canvas_mpl.get_tk_widget().pack(fill="both", expand=True)

    def _update_mpl(self, lat, lon, alt_ft, paths):
        self._ax.clear()
        _populate_axes(self._ax, lat, lon, alt_ft, paths, self._obstacles)
        self._fig.tight_layout(pad=0.4)
        self._canvas_mpl.draw()

    # ── Public update ────────────────────────────────────────────────────────

    def update_map(self, lat: float, lon: float, alt_ft: float,
                   paths: list, obstacles: list = None):
        if obstacles is not None:
            self._obstacles = obstacles
        if self._backend == "tmv":
            self._update_tmv(lat, lon, alt_ft, paths)
        elif self._backend == "mpl":
            self._update_mpl(lat, lon, alt_ft, paths)


# ── Drawing helpers ──────────────────────────────────────────────────────────

def _draw_compass(ax):
    """Minimal N indicator in the top-left of the axes."""
    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    cx = xlim[0] + (xlim[1] - xlim[0]) * 0.04
    cy = ylim[1] - (ylim[1] - ylim[0]) * 0.06
    r  = (ylim[1] - ylim[0]) * 0.025
    ax.annotate(
        "", xy=(cx, cy + r), xytext=(cx, cy - r * 0.4),
        arrowprops=dict(arrowstyle="-|>", color="#aabbcc", lw=1.2),
        zorder=10,
    )
    ax.text(cx, cy + r * 1.6, "N", ha="center", va="bottom",
            color="#aabbcc", fontsize=7, fontweight="bold", zorder=10)


def _draw_scale(ax, ref_lat: float):
    """Approximate scale bar at bottom-right."""
    import math
    xlim = ax.get_xlim()
    ylim = ax.get_ylim()
    span_deg = (xlim[1] - xlim[0]) * 0.2   # 20 % of visible width
    span_nm  = span_deg * math.cos(math.radians(ref_lat)) * 60
    bar_nm   = _nice_round(span_nm)
    bar_deg  = bar_nm / (math.cos(math.radians(ref_lat)) * 60)

    x1 = xlim[1] - (xlim[1] - xlim[0]) * 0.05
    x0 = x1 - bar_deg
    y  = ylim[0] + (ylim[1] - ylim[0]) * 0.03
    ax.plot([x0, x1], [y, y], color="#7080a0", linewidth=2, zorder=10,
            solid_capstyle="butt")
    ax.plot([x0, x0], [y - (ylim[1]-ylim[0])*0.005, y + (ylim[1]-ylim[0])*0.005],
            color="#7080a0", linewidth=1.5, zorder=10)
    ax.plot([x1, x1], [y - (ylim[1]-ylim[0])*0.005, y + (ylim[1]-ylim[0])*0.005],
            color="#7080a0", linewidth=1.5, zorder=10)
    ax.text((x0 + x1) / 2, y + (ylim[1]-ylim[0])*0.014,
            f"{bar_nm:.0f} nm", ha="center", color="#7080a0", fontsize=6, zorder=10)


def _nice_round(x: float) -> float:
    for base in [200, 100, 50, 20, 10, 5, 2, 1]:
        v = round(x / base) * base
        if v > 0:
            return v
    return max(1, round(x))


def _populate_axes(ax, lat, lon, alt_ft, paths, obstacles):
    """
    Draw all map elements onto an existing matplotlib Axes.
    Separated from MapPanel so it can be called headlessly (tests, PDF export…).
    """
    ax.set_facecolor(MAP_BG)
    for spine in ax.spines.values():
        spine.set_edgecolor("#252545")
    ax.tick_params(colors="#5060a0", labelsize=7)
    ax.set_xlabel("Longitude", color="#3a4070", fontsize=7)
    ax.set_ylabel("Latitude",  color="#3a4070", fontsize=7)
    ax.grid(True, color=GRID_COLOR, linestyle="--", linewidth=0.4, alpha=0.8)

    # ── geographic extent ─────────────────────────────────────────────────────
    all_lats = [lat] + [wp.latitude  for p in paths for wp in p.waypoints] \
               + [p.airport["latitude"]  for p in paths]
    all_lons = [lon] + [wp.longitude for p in paths for wp in p.waypoints] \
               + [p.airport["longitude"] for p in paths]
    pad = max(0.5, max(max(all_lats) - min(all_lats),
                       max(all_lons) - min(all_lons)) * 0.18)
    ax.set_xlim(min(all_lons) - pad, max(all_lons) + pad)
    ax.set_ylim(min(all_lats) - pad, max(all_lats) + pad)
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()

    # ── obstacle glow circles ─────────────────────────────────────────────────
    for o in obstacles:
        if not (x0 <= o["longitude"] <= x1 and y0 <= o["latitude"] <= y1):
            continue
        r = o["elevation_ft"] / 364_000
        ax.add_patch(mpl_patches.Circle(
            (o["longitude"], o["latitude"]), radius=r,
            color=OBS_COLOR, alpha=0.08, zorder=1,
        ))

    # ── descent paths: worst first so best renders on top ─────────────────────
    for i, path in enumerate(reversed(paths)):
        rank  = len(paths) - 1 - i
        color = PATH_COLORS[min(rank, len(PATH_COLORS) - 1)]
        lw    = PATH_WIDTHS[min(rank, len(PATH_WIDTHS) - 1)]
        alpha = PATH_ALPHAS[min(rank, len(PATH_ALPHAS) - 1)]
        label = (PATH_LABELS[rank] if rank < len(PATH_LABELS) else f"Option {rank+1}")
        xs = [wp.longitude for wp in path.waypoints]
        ys = [wp.latitude  for wp in path.waypoints]

        if rank == 0:   # glow halo for the best path
            ax.plot(xs, ys, color=color, linewidth=lw + 4,
                    alpha=0.15, zorder=3, solid_capstyle="round")

        ax.plot(xs, ys, color=color, linewidth=lw, alpha=alpha,
                zorder=4, solid_capstyle="round",
                label=f"{label}  —  {path.airport['icao']}"
                      f"  {path.direct_distance_nm:.0f} nm"
                      f"  {'✓' if path.terrain_clear else '⚠ dév.'}")

        if len(xs) > 2:
            ax.scatter(xs[1:-1], ys[1:-1], color=color, s=18, zorder=5, alpha=alpha)

        apt = path.airport
        off_x = 0.12 if apt["longitude"] < lon else -0.12
        ax.annotate(
            f"{apt['icao']}\n{apt['distance_nm']:.0f} nm  {apt['bearing']:.0f}°",
            xy=(apt["longitude"], apt["latitude"]),
            xytext=(apt["longitude"] + off_x, apt["latitude"] + 0.08),
            color=color, fontsize=6.5, fontweight="bold",
            arrowprops=dict(arrowstyle="-", color=color, lw=0.6, alpha=0.5),
        )

    # ── obstacle markers ──────────────────────────────────────────────────────
    obs_v = [o for o in obstacles if x0 <= o["longitude"] <= x1 and y0 <= o["latitude"] <= y1]
    if obs_v:
        ax.scatter([o["longitude"] for o in obs_v], [o["latitude"] for o in obs_v],
                   marker="^", s=45, color=OBS_COLOR, zorder=6, alpha=0.85)
        for o in obs_v:
            ax.annotate(f"{o['elevation_ft']:,} ft",
                        xy=(o["longitude"], o["latitude"]),
                        xytext=(3, 5), textcoords="offset points",
                        color="#cc5500", fontsize=5.5, alpha=0.9)

    # ── airport stars ─────────────────────────────────────────────────────────
    for i, path in enumerate(paths):
        apt   = path.airport
        color = PATH_COLORS[min(i, len(PATH_COLORS) - 1)]
        ax.scatter(apt["longitude"], apt["latitude"],
                   marker="*", s=250, color=color, zorder=7,
                   edgecolors="#000000", linewidths=0.4)

    # ── aircraft marker ───────────────────────────────────────────────────────
    ax.scatter([lon], [lat], marker="^", s=220, color=AC_COLOR,
               zorder=9, edgecolors="#0044cc", linewidths=1.5)
    ax.annotate(
        f"✈  {int(alt_ft):,} ft",
        xy=(lon, lat), xytext=(8, 6), textcoords="offset points",
        color=AC_COLOR, fontsize=8, fontweight="bold",
        path_effects=[pe.withStroke(linewidth=2, foreground="#000044")],
    )

    _draw_compass(ax)
    _draw_scale(ax, lat)

    # ── legend ────────────────────────────────────────────────────────────────
    handles, _ = ax.get_legend_handles_labels()
    handles.append(Line2D([0], [0], marker="^", color="w",
                          markerfacecolor=OBS_COLOR, markersize=7,
                          label="Obstacle terrain", linestyle="None"))
    ax.legend(
        handles=handles, loc="lower left", fontsize=6.5,
        facecolor="#0d1228", edgecolor="#252545",
        labelcolor="white", framealpha=0.92,
        title="Trajectoires", title_fontsize=7,
    ).get_title().set_color("#8090c0")


def build_figure(lat: float, lon: float, alt_ft: float,
                 paths: list, obstacles: list = None,
                 figsize=(14, 9), title: str = "") -> "Figure":
    """
    Return a matplotlib Figure with the descent-path map.
    Works in headless environments (no tkinter required).
    Useful for saving PNG/PDF reports or testing.
    """
    if not _HAS_MPL:
        raise RuntimeError("matplotlib is required: pip install matplotlib")
    fig = Figure(figsize=figsize, dpi=100, facecolor="#0a0a1a", tight_layout=True)
    ax  = fig.add_subplot(111)
    _populate_axes(ax, lat, lon, alt_ft, paths, obstacles or [])
    if title:
        fig.suptitle(title, color="#ff4040", fontsize=11, y=0.99)
    return fig
