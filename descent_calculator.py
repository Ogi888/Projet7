"""
Emergency descent path calculator.

Given current aircraft position and altitude, finds the optimal path to the
nearest suitable airport while:
  - Maintaining at least TERRAIN_CLEARANCE_FT above all obstacles
  - Minimising time (distance) flown above 10 000 ft
  - Respecting a configurable glide ratio

Algorithm
---------
1. Determine glide range from current altitude.
2. Retrieve candidate airports within that range.
3. For each candidate airport, trace a segmented path and compute:
     a) Minimum safe altitude at each waypoint (terrain + clearance)
     b) The distance that must be flown above 10 000 ft before the path
        can legally descend below FL100
4. Score paths and return the best one.
"""
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import db_manager as db

# ── Constants ────────────────────────────────────────────────────────────────

TERRAIN_CLEARANCE_FT = 2_000   # minimum separation above terrain
FL100_FT             = 10_000  # target "get below" altitude
CORRIDOR_NM          = 5.0     # terrain-scan half-width around track
DEFAULT_GLIDE_RATIO  = 15      # lift-to-drag; nm forward per 6 076 ft altitude loss
DEFAULT_SPEED_KT     = 280     # typical emergency-descent IAS
DEFAULT_VSI_FPM      = 2_000   # descent rate ft/min (emergency = 2 500–3 000)
SEGMENT_NM           = 10.0    # path resolution for terrain scan
MAX_LATERAL_DEV_NM   = 40      # max lateral detour to avoid terrain
LATERAL_STEPS        = 7       # number of trial offsets left/right

SEARCH_RADIUS_FACTOR = 0.85    # airports up to 85 % of glide range


@dataclass
class Waypoint:
    latitude:    float
    longitude:   float
    min_alt_ft:  int    = 0     # minimum safe altitude at this point
    label:       str   = ""


@dataclass
class DescentPath:
    airport:         dict
    waypoints:       List[Waypoint] = field(default_factory=list)
    min_alt_fl100_nm: float = 0.0   # nm flown above FL100 on this path
    direct_distance_nm: float = 0.0
    score:           float = 0.0    # lower is better
    terrain_clear:   bool  = True   # True if path clears all terrain


# ── Geometry helpers ─────────────────────────────────────────────────────────

def _segments_along_track(lat1, lon1, lat2, lon2, step_nm=SEGMENT_NM):
    """Break track into list of (lat, lon) sample points."""
    total = db.haversine_nm(lat1, lon1, lat2, lon2)
    if total < 1e-3:
        return [(lat1, lon1), (lat2, lon2)]
    brg   = db.bearing(lat1, lon1, lat2, lon2)
    n     = max(2, int(total / step_nm) + 1)
    pts   = []
    for i in range(n + 1):
        d = min(total * i / n, total)
        pts.append(db.point_at(lat1, lon1, brg, d))
    return pts


def _offset_track(lat1, lon1, lat2, lon2, offset_nm):
    """
    Returns a 3-point deviation: start → mid-point offset laterally by
    offset_nm → end.  Positive offset = right of track.
    """
    total = db.haversine_nm(lat1, lon1, lat2, lon2)
    brg   = db.bearing(lat1, lon1, lat2, lon2)
    mid_lat, mid_lon = db.point_at(lat1, lon1, brg, total / 2)
    # perpendicular bearing
    perp = (brg + 90) % 360
    dev_lat, dev_lon = db.point_at(mid_lat, mid_lon, perp, offset_nm)
    return [(lat1, lon1), (dev_lat, dev_lon), (lat2, lon2)]


# ── Core path builder ────────────────────────────────────────────────────────

def _build_profile(waypoints_latlon, current_alt_ft, descent_rate_fpm, speed_kt):
    """
    Given a list of (lat, lon) waypoints, compute for each the minimum
    safe altitude (terrain + clearance) and the cumulative distance.
    Returns list of Waypoint objects and total nm above FL100.
    """
    wps    = []
    nm_above_fl100 = 0.0
    cum_dist = 0.0
    alt_ft   = current_alt_ft

    for i, (lat, lon) in enumerate(waypoints_latlon):
        # terrain clearance at this exact point (use 2 nm radius for point check)
        obs = db.get_obstacles_in_radius(lat, lon, CORRIDOR_NM)
        max_terrain = max((o["elevation_ft"] for o in obs), default=0)
        min_safe    = max_terrain + TERRAIN_CLEARANCE_FT

        label = ""
        if i == 0:
            label = "DEPART"
        elif i == len(waypoints_latlon) - 1:
            label = "ARRIVEE"
        else:
            label = f"WPT{i:02d}"

        wps.append(Waypoint(lat, lon, int(min_safe), label))

        # accumulate nm above FL100
        if i > 0:
            seg_nm   = db.haversine_nm(waypoints_latlon[i-1][0], waypoints_latlon[i-1][1], lat, lon)
            # time to fly segment at speed_kt → altitude loss
            seg_time_h = seg_nm / speed_kt
            alt_loss   = descent_rate_fpm * seg_time_h * 60
            avg_alt    = alt_ft - alt_loss / 2
            if avg_alt > FL100_FT:
                nm_above_fl100 += seg_nm
            alt_ft   -= alt_loss
            cum_dist += seg_nm

    return wps, nm_above_fl100


def _terrain_clear(waypoints_latlon, corridor_nm=CORRIDOR_NM):
    """
    Return True if the direct segments are all clear of terrain violations
    (returns False if any segment's max terrain + clearance would exceed
    the aircraft's descent altitude at that point – simplified check).
    """
    for i in range(len(waypoints_latlon) - 1):
        lat1, lon1 = waypoints_latlon[i]
        lat2, lon2 = waypoints_latlon[i + 1]
        max_ter, _ = db.get_max_elevation_along_track(
            lat1, lon1, lat2, lon2, corridor_nm, steps=10
        )
        if max_ter > 0:
            return False, max_ter
    return True, 0


def _find_clear_path(pos_lat, pos_lon, apt_lat, apt_lon):
    """
    Try direct path first; if terrain conflict, attempt lateral offsets.
    Returns list of (lat, lon) waypoints for the best clear route,
    or direct route if none found (path marked as not clear).
    """
    direct = _segments_along_track(pos_lat, pos_lon, apt_lat, apt_lon)
    clear, blocking_elev = _terrain_clear(direct)
    if clear or blocking_elev == 0:
        return direct, True

    best_path   = direct
    best_clear  = False

    offsets = []
    for k in range(1, LATERAL_STEPS + 1):
        step = (MAX_LATERAL_DEV_NM / LATERAL_STEPS) * k
        offsets += [step, -step]

    for off_nm in offsets:
        via = _offset_track(pos_lat, pos_lon, apt_lat, apt_lon, off_nm)
        # expand the via points into fine segments
        full = []
        for j in range(len(via) - 1):
            seg = _segments_along_track(via[j][0], via[j][1], via[j+1][0], via[j+1][1])
            full.extend(seg if j == 0 else seg[1:])
        ok, _ = _terrain_clear(full)
        if ok:
            return full, True

    return best_path, False


# ── Public API ───────────────────────────────────────────────────────────────

def compute_descent_paths(
    lat: float,
    lon: float,
    altitude_ft: float,
    heading_deg: float = 0.0,
    glide_ratio: float = DEFAULT_GLIDE_RATIO,
    speed_kt: float    = DEFAULT_SPEED_KT,
    descent_rate_fpm: float = DEFAULT_VSI_FPM,
    min_rwy_ft: int    = 5_000,
    max_candidates: int = 5,
) -> List[DescentPath]:
    """
    Compute emergency descent paths from current position to candidate airports.

    Returns a list of DescentPath objects sorted by score (best first).
    Score = (nm_above_fl100 * 2) + direct_distance_nm  (lower is better).
    """
    # glide range: each foot of altitude buys (glide_ratio / FT_PER_NM) nm
    glide_range_nm = (altitude_ft / db.FT_PER_NM) * glide_ratio
    search_nm      = glide_range_nm * SEARCH_RADIUS_FACTOR

    airports = db.get_airports_in_radius(lat, lon, search_nm, min_rwy_ft)
    if not airports:
        # widen search
        airports = db.get_airports_in_radius(lat, lon, glide_range_nm * 1.1, 0)

    paths = []
    for apt in airports[:max_candidates * 2]:
        latlon_list, clear = _find_clear_path(lat, lon, apt["latitude"], apt["longitude"])
        wps, nm_fl100 = _build_profile(
            latlon_list, altitude_ft, descent_rate_fpm, speed_kt
        )
        dist_nm = db.haversine_nm(lat, lon, apt["latitude"], apt["longitude"])
        score   = nm_fl100 * 2.0 + dist_nm + (0 if clear else 500)

        paths.append(DescentPath(
            airport            = apt,
            waypoints          = wps,
            min_alt_fl100_nm   = round(nm_fl100, 1),
            direct_distance_nm = round(dist_nm, 1),
            score              = round(score, 1),
            terrain_clear      = clear,
        ))

    paths.sort(key=lambda p: p.score)
    return paths[:max_candidates]


def min_safe_altitude_now(lat, lon, radius_nm=CORRIDOR_NM):
    """Immediate minimum safe altitude (terrain + clearance) at current position."""
    obs = db.get_obstacles_in_radius(lat, lon, radius_nm)
    if not obs:
        return 0
    return max(o["elevation_ft"] for o in obs) + TERRAIN_CLEARANCE_FT
