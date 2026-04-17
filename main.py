"""
Entry point for the Raspberry Pi Descent Path Indicator.

Usage
-----
    python main.py                        # GUI, manual input
    python main.py --headless             # terminal output only
    python main.py --lat 45.83 --lon 6.87 --alt 35000 --hdg 180
    python main.py --gps /dev/ttyUSB0     # live NMEA GPS feed (GUI)

Dependencies
    pip install pyserial   (only needed for --gps)
"""
import argparse
import sys
import os

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(__file__))

import descent_calculator as calc
import db_manager as db


# ── Terminal (headless) output ───────────────────────────────────────────────

def print_banner():
    print("=" * 65)
    print("  INDICATEUR DE TRAJECTOIRE DE DESCENTE D'URGENCE")
    print("  En cas de dépressurisation")
    print("=" * 65)


def terminal_report(lat, lon, alt_ft, hdg, speed_kt=280, vsi_fpm=2000):
    print_banner()
    print(f"\nPosition : {lat:+.4f}°  {lon:+.4f}°   Altitude : {alt_ft:,} ft")
    print(f"Cap : {hdg:03.0f}°   Vitesse : {speed_kt} kt   VSI : {vsi_fpm} fpm\n")

    msa = calc.min_safe_altitude_now(lat, lon)
    status = "OK" if alt_ft >= msa else "⚠ TROP BAS"
    print(f"MSA locale     : {msa:,} ft  [{status}]")

    # glide range info
    glide_nm = (alt_ft / db.FT_PER_NM) * 15
    print(f"Rayon de planée: {glide_nm:.0f} nm  (ratio 1:{15})\n")

    paths = calc.compute_descent_paths(
        lat=lat, lon=lon, altitude_ft=alt_ft,
        heading_deg=hdg, speed_kt=speed_kt, descent_rate_fpm=vsi_fpm,
    )

    if not paths:
        print("⚠⚠⚠  AUCUN AEROPORT ACCESSIBLE EN PLANEE  ⚠⚠⚠")
        print("Chercher terrain plat / piste alternative.\n")
        return

    print(f"{'─'*65}")
    print(f"  {'#':2}  {'ICAO':4}  {'Aéroport':<30}  {'Dist':>5}  {'Cap':>3}  {'>FL100':>6}  {'OK?'}")
    print(f"{'─'*65}")
    for i, p in enumerate(paths, 1):
        a   = p.airport
        ok  = "✓" if p.terrain_clear else "⚠DEV"
        print(f"  {i:2}  {a['icao']:4}  {a['name'][:30]:<30}  "
              f"{a['distance_nm']:5.0f}  {a['bearing']:03.0f}  "
              f"{p.min_alt_fl100_nm:6.0f}  {ok}")
    print(f"{'─'*65}\n")

    best = paths[0]
    apt  = best.airport
    print(f"RECOMMANDATION : {apt['icao']} – {apt['name']}")
    print(f"  Cap direct   : {apt['bearing']:03.0f}°")
    print(f"  Distance     : {apt['distance_nm']:.0f} nm")
    print(f"  Alt piste    : {apt['elevation_ft']:,} ft")
    print(f"  Terrain      : {'DIRECT OK' if best.terrain_clear else 'DEVIA NECESSAIRE'}")
    print(f"  nm > FL100   : {best.min_alt_fl100_nm:.0f} nm\n")

    print("  Waypoints :")
    for wp in best.waypoints:
        flag = "⚠" if wp.min_alt_ft > alt_ft else " "
        print(f"  {flag} {wp.label:<8}  {wp.latitude:+.4f}  {wp.longitude:+.4f}"
              f"  min alt {wp.min_alt_ft:,} ft")

    print("\n  Obstacles notables (<80 nm) :")
    obs = db.get_obstacles_in_radius(lat, lon, 80)
    for o in obs[:8]:
        flag = "⚠⚠" if o["elevation_ft"] + 2000 > alt_ft else " "
        print(f"  {flag} {o['name']:<28}  {o['distance_nm']:5.1f} nm  "
              f"cap {o['bearing']:03.0f}°  {o['elevation_ft']:,} ft")
    print()


# ── GPS thread (NMEA) ─────────────────────────────────────────────────────────

def _start_gps_thread(port, baud, display_app):
    """Read NMEA sentences from serial GPS and push updates to display."""
    try:
        import serial
    except ImportError:
        print("[ERREUR] pyserial non installé.  pip install pyserial")
        return

    import re

    def nmea_checksum_ok(sentence):
        if "$" not in sentence or "*" not in sentence:
            return False
        data = sentence[sentence.index("$") + 1: sentence.index("*")]
        chk  = int(sentence.split("*")[1][:2], 16)
        calc_chk = 0
        for c in data:
            calc_chk ^= ord(c)
        return calc_chk == chk

    def parse_gga(sentence):
        parts = sentence.split(",")
        if len(parts) < 10:
            return None
        try:
            raw_lat = float(parts[2])
            ns      = parts[3]
            raw_lon = float(parts[4])
            ew      = parts[5]
            lat = (int(raw_lat / 100) + (raw_lat % 100) / 60) * (1 if ns == "N" else -1)
            lon = (int(raw_lon / 100) + (raw_lon % 100) / 60) * (1 if ew == "E" else -1)
            alt_m = float(parts[9]) if parts[9] else 0
            return lat, lon, alt_m * 3.28084   # → ft
        except (ValueError, IndexError):
            return None

    def parse_rmc(sentence):
        parts = sentence.split(",")
        if len(parts) < 9:
            return None
        try:
            hdg = float(parts[8]) if parts[8] else None
            return hdg
        except ValueError:
            return None

    import threading
    alt_ft = 0
    hdg    = 0

    def reader():
        nonlocal alt_ft, hdg
        try:
            ser = serial.Serial(port, baud, timeout=2)
        except serial.SerialException as e:
            print(f"[GPS] Erreur port série : {e}")
            return
        print(f"[GPS] Connecté sur {port} @ {baud} baud")
        while True:
            try:
                line = ser.readline().decode("ascii", errors="ignore").strip()
                if not nmea_checksum_ok(line):
                    continue
                if line.startswith("$GPGGA") or line.startswith("$GNGGA"):
                    result = parse_gga(line)
                    if result:
                        lat, lon, alt_ft = result
                        display_app.update_gps(lat, lon, alt_ft, hdg)
                elif line.startswith("$GPRMC") or line.startswith("$GNRMC"):
                    h = parse_rmc(line)
                    if h is not None:
                        hdg = h
            except Exception:
                pass

    t = threading.Thread(target=reader, daemon=True)
    t.start()


# ── Main ──────────────────────────────────────────────────────────────────────

def _check_databases():
    from setup_db import create_obstacles_db, create_airports_db, DB_DIR
    import os
    obs_path = os.path.join(DB_DIR, "obstacles.db")
    apt_path = os.path.join(DB_DIR, "airports.db")
    if not os.path.exists(obs_path) or not os.path.exists(apt_path):
        print("[INFO] Création des bases de données…")
        os.makedirs(DB_DIR, exist_ok=True)
        create_obstacles_db()
        create_airports_db()


def main():
    parser = argparse.ArgumentParser(
        description="Indicateur de trajectoire de descente d'urgence"
    )
    parser.add_argument("--lat",      type=float, default=None)
    parser.add_argument("--lon",      type=float, default=None)
    parser.add_argument("--alt",      type=float, default=None,  help="Altitude ft")
    parser.add_argument("--hdg",      type=float, default=180.0, help="Cap degrés")
    parser.add_argument("--speed",    type=float, default=280.0, help="Vitesse kt")
    parser.add_argument("--vsi",      type=float, default=2000.0,help="VSI fpm")
    parser.add_argument("--headless", action="store_true",       help="Sortie texte seulement")
    parser.add_argument("--gps",      type=str,   default=None,  help="Port GPS NMEA, ex: /dev/ttyUSB0")
    parser.add_argument("--baud",     type=int,   default=9600)
    args = parser.parse_args()

    _check_databases()

    if args.headless or (args.lat is not None and args.lon is not None and args.alt is not None):
        lat   = args.lat   if args.lat  is not None else 45.83
        lon   = args.lon   if args.lon  is not None else 6.87
        alt   = args.alt   if args.alt  is not None else 35_000.0
        terminal_report(lat, lon, alt, args.hdg, args.speed, args.vsi)
        return

    # GUI mode
    import tkinter as tk
    from display_pi import DescentDisplay

    root = tk.Tk()
    app  = DescentDisplay(root)

    if args.gps:
        _start_gps_thread(args.gps, args.baud, app)

    root.mainloop()


if __name__ == "__main__":
    main()
