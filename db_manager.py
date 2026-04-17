"""
Database access layer for obstacles and airports.
All distance/bearing calculations use the Haversine formula.
"""
import sqlite3
import math
import os

DB_DIR = os.path.join(os.path.dirname(__file__), "databases")
OBSTACLES_DB = os.path.join(DB_DIR, "obstacles.db")
AIRPORTS_DB  = os.path.join(DB_DIR, "airports.db")

EARTH_RADIUS_NM = 3440.065   # nautical miles
FT_PER_NM       = 6076.115


def _haversine_nm(lat1, lon1, lat2, lon2):
    """Great-circle distance in nautical miles."""
    la1, lo1, la2, lo2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = la2 - la1
    dlon = lo2 - lo1
    a = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_NM * math.asin(math.sqrt(a))


def _bearing(lat1, lon1, lat2, lon2):
    """Initial bearing in degrees (0 = N, clockwise)."""
    la1, lo1, la2, lo2 = map(math.radians, [lat1, lon1, lat2, lon2])
    x = math.sin(lo2 - lo1) * math.cos(la2)
    y = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _point_at(lat, lon, bearing_deg, dist_nm):
    """Destination point given start, bearing, distance."""
    d = dist_nm / EARTH_RADIUS_NM
    b = math.radians(bearing_deg)
    la1 = math.radians(lat)
    lo1 = math.radians(lon)
    la2 = math.asin(math.sin(la1) * math.cos(d) + math.cos(la1) * math.sin(d) * math.cos(b))
    lo2 = lo1 + math.atan2(
        math.sin(b) * math.sin(d) * math.cos(la1),
        math.cos(d) - math.sin(la1) * math.sin(la2),
    )
    return math.degrees(la2), math.degrees(lo2)


# ── Bounding-box helpers (approximate, for SQL pre-filter) ──────────────────

def _bbox(lat, lon, radius_nm):
    dlat = math.degrees(radius_nm / EARTH_RADIUS_NM)
    dlon = math.degrees(radius_nm / (EARTH_RADIUS_NM * math.cos(math.radians(lat)) + 1e-9))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


# ── Public API ───────────────────────────────────────────────────────────────

def get_obstacles_in_radius(lat, lon, radius_nm):
    """
    Returns list of dicts for obstacles within radius_nm of (lat, lon).
    Each dict: {name, latitude, longitude, elevation_ft, distance_nm, bearing}
    """
    s_lat, n_lat, w_lon, e_lon = _bbox(lat, lon, radius_nm)
    conn = sqlite3.connect(OBSTACLES_DB)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute(
        """SELECT name, latitude, longitude, elevation_ft FROM obstacles
           WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?""",
        (s_lat, n_lat, w_lon, e_lon),
    )
    results = []
    for row in c.fetchall():
        d = _haversine_nm(lat, lon, row["latitude"], row["longitude"])
        if d <= radius_nm:
            results.append({
                "name":         row["name"],
                "latitude":     row["latitude"],
                "longitude":    row["longitude"],
                "elevation_ft": row["elevation_ft"],
                "distance_nm":  round(d, 1),
                "bearing":      round(_bearing(lat, lon, row["latitude"], row["longitude"]), 1),
            })
    conn.close()
    results.sort(key=lambda x: x["distance_nm"])
    return results


def get_max_elevation_along_track(lat1, lon1, lat2, lon2, corridor_nm=5.0, steps=20):
    """
    Returns the maximum obstacle elevation (ft) within `corridor_nm` of the
    direct track from (lat1,lon1) to (lat2,lon2), sampled at `steps` intervals.
    Also returns the obstacle name.
    """
    total_nm = _haversine_nm(lat1, lon1, lat2, lon2)
    brg      = _bearing(lat1, lon1, lat2, lon2)
    max_elev = 0
    max_name = "terrain"

    conn = sqlite3.connect(OBSTACLES_DB)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    for i in range(steps + 1):
        frac = i / max(steps, 1)
        mid_lat, mid_lon = _point_at(lat1, lon1, brg, total_nm * frac)
        s_lat, n_lat, w_lon, e_lon = _bbox(mid_lat, mid_lon, corridor_nm)
        c.execute(
            """SELECT name, latitude, longitude, elevation_ft FROM obstacles
               WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?""",
            (s_lat, n_lat, w_lon, e_lon),
        )
        for row in c.fetchall():
            d = _haversine_nm(mid_lat, mid_lon, row["latitude"], row["longitude"])
            if d <= corridor_nm and row["elevation_ft"] > max_elev:
                max_elev = row["elevation_ft"]
                max_name = row["name"]

    conn.close()
    return max_elev, max_name


def get_airports_in_radius(lat, lon, radius_nm, min_rwy_ft=5000):
    """
    Returns list of dicts for airports within radius_nm.
    Each dict: {icao, name, latitude, longitude, elevation_ft,
                longest_rwy_ft, country, distance_nm, bearing}
    """
    s_lat, n_lat, w_lon, e_lon = _bbox(lat, lon, radius_nm)
    conn = sqlite3.connect(AIRPORTS_DB)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute(
        """SELECT * FROM airports
           WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?
             AND longest_rwy_ft >= ?""",
        (s_lat, n_lat, w_lon, e_lon, min_rwy_ft),
    )
    results = []
    for row in c.fetchall():
        d = _haversine_nm(lat, lon, row["latitude"], row["longitude"])
        if d <= radius_nm:
            results.append({
                "icao":            row["icao"],
                "name":            row["name"],
                "latitude":        row["latitude"],
                "longitude":       row["longitude"],
                "elevation_ft":    row["elevation_ft"],
                "longest_rwy_ft":  row["longest_rwy_ft"],
                "country":         row["country"],
                "distance_nm":     round(d, 1),
                "bearing":         round(_bearing(lat, lon, row["latitude"], row["longitude"]), 1),
            })
    conn.close()
    results.sort(key=lambda x: x["distance_nm"])
    return results


# Re-export utilities needed by other modules
haversine_nm = _haversine_nm
bearing      = _bearing
point_at     = _point_at
