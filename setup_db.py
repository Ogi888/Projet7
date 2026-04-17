"""
Creates and seeds the obstacles and airports SQLite databases.
Run once before using the descent path calculator.
"""
import sqlite3
import os

DB_DIR = os.path.join(os.path.dirname(__file__), "databases")


def create_obstacles_db():
    path = os.path.join(DB_DIR, "obstacles.db")
    conn = sqlite3.connect(path)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS obstacles (
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        name     TEXT NOT NULL,
        latitude  REAL NOT NULL,
        longitude REAL NOT NULL,
        elevation_ft INTEGER NOT NULL,
        type     TEXT DEFAULT 'peak'
    )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_obs_lat ON obstacles(latitude)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_obs_lon ON obstacles(longitude)")

    # European / French Alps major summits and ridges (lat, lon, elev_ft)
    peaks = [
        # French Alps
        ("Mont Blanc",          45.8326,  6.8652, 15774, "peak"),
        ("Mont Blanc du Tacul", 45.8647,  6.8876, 13937, "peak"),
        ("Mont Maudit",         45.8686,  6.8741, 14649, "peak"),
        ("Grandes Jorasses",    45.8669,  6.9992, 13806, "peak"),
        ("Aiguille Verte",      45.8993,  6.9220, 13524, "peak"),
        ("Les Droites",         45.9157,  6.9519, 13123, "peak"),
        ("Aiguille du Midi",    45.8787,  6.8877, 12605, "peak"),
        ("Dôme du Goûter",      45.8451,  6.8443, 14121, "peak"),
        # Italian/Swiss Alps
        ("Monte Rosa / Dufourspitze", 45.9371, 7.8692, 15203, "peak"),
        ("Lyskamm",             45.9201,  7.8616, 14852, "peak"),
        ("Breithorn",           45.9330,  7.7208, 13661, "peak"),
        ("Matterhorn",          45.9765,  7.6586, 14692, "peak"),
        ("Weisshorn",           46.1022,  7.7154, 14783, "peak"),
        ("Dom",                 46.1017,  7.8604, 14911, "peak"),
        ("Lenzspitze",          46.1062,  7.8674, 14088, "peak"),
        ("Nadelhorn",           46.0862,  7.8754, 14196, "peak"),
        ("Bishorn",             46.1222,  7.7156, 14730, "peak"),
        ("Dent Blanche",        46.0344,  7.6215, 14295, "peak"),
        ("Ober Gabelhorn",      46.0320,  7.6498, 13330, "peak"),
        ("Zinalrothorn",        46.0651,  7.6835, 13849, "peak"),
        ("Grand Combin",        45.9367,  7.2816, 14154, "peak"),
        ("Finsteraarhorn",      46.5370,  8.1263, 14022, "peak"),
        ("Aletschhorn",         46.4630,  7.9910, 13763, "peak"),
        ("Jungfrau",            46.5371,  7.9619, 13642, "peak"),
        ("Mönch",               46.5543,  7.9989, 13474, "peak"),
        ("Eiger",               46.5779,  8.0052, 13025, "peak"),
        ("Schreckhorn",         46.5935,  8.1140, 13379, "peak"),
        ("Wetterhorn",          46.6285,  8.1012, 12143, "peak"),
        ("Bernina",             46.3814,  9.9086, 13284, "peak"),
        ("Piz Palü",            46.3751,  9.9494, 12835, "peak"),
        ("Ortler",              46.5083, 10.5432, 12812, "peak"),
        # Pyrenees
        ("Pic d'Aneto / Aneto", 42.6310,  0.6558, 11168, "peak"),
        ("Posets",              42.6477,  0.4416, 11073, "peak"),
        ("Mont Perdu",          42.6833, -0.0333, 11007, "peak"),
        ("Vignemale",           42.7726, -0.1473, 10820, "peak"),
        ("Pic Long",            42.7798, -0.0763, 10469, "peak"),
        ("Balaïtous",           42.8444, -0.2893, 10322, "peak"),
        ("Pic du Midi d'Ossau", 42.8449, -0.4367,  9465, "peak"),
        ("Canigou",             42.5191,  2.4564,  9134, "peak"),
        # Massif Central
        ("Puy de Sancy",        45.5248,  2.8117,  6184, "peak"),
        ("Plomb du Cantal",     45.0440,  2.7633,  6086, "peak"),
        # Vosges
        ("Grand Ballon",        47.9026,  7.0993,  4671, "peak"),
        # Corsica
        ("Monte Cinto",         42.3880,  8.9365,  8878, "peak"),
        ("Monte Rotondo",       42.2294,  9.0701,  8605, "peak"),
        # Apennines
        ("Gran Sasso d'Italia", 42.4637, 13.5664,  9554, "peak"),
        ("Monte Pollino",       39.9047, 16.1822,  7379, "peak"),
        # Atlas (North Africa - useful for Mediterranean flights)
        ("Jbel Toubkal",        31.0601, -7.9149, 13671, "peak"),
        ("Djurdjura",           36.4500,  4.1000,  7572, "peak"),
        # Scandinavian peaks
        ("Galdhøpiggen",        61.6361,  8.3125,  8100, "peak"),
        ("Glittertind",         61.6539,  8.3476,  8045, "peak"),
        # Iberian Peninsula
        ("Mulhacén",            37.0539, -3.3116, 11411, "peak"),
        ("Teide",               28.2723, -16.6417, 12198, "peak"),
        ("Pico",                38.4720, -28.4020,  7713, "peak"),
    ]

    c.executemany(
        "INSERT OR IGNORE INTO obstacles (name, latitude, longitude, elevation_ft, type) VALUES (?,?,?,?,?)",
        peaks,
    )
    conn.commit()
    conn.close()
    print(f"[OK] obstacles.db créée ({len(peaks)} obstacles)")


def create_airports_db():
    path = os.path.join(DB_DIR, "airports.db")
    conn = sqlite3.connect(path)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS airports (
        icao         TEXT PRIMARY KEY,
        name         TEXT NOT NULL,
        latitude     REAL NOT NULL,
        longitude    REAL NOT NULL,
        elevation_ft INTEGER NOT NULL,
        longest_rwy_ft INTEGER DEFAULT 6000,
        country      TEXT
    )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_apt_lat ON airports(latitude)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_apt_lon ON airports(longitude)")

    # Major European airports (ICAO, name, lat, lon, elev_ft, rwy_ft, country)
    airports = [
        # France
        ("LFPG", "Paris Charles de Gaulle",   49.0097,   2.5479,  392, 13829, "FR"),
        ("LFPO", "Paris Orly",                48.7233,   2.3794,  292, 11975, "FR"),
        ("LFMN", "Nice Côte d'Azur",          43.6584,   7.2159,   13, 10007, "FR"),
        ("LFLL", "Lyon Saint-Exupéry",        45.7256,   5.0811,  821, 13123, "FR"),
        ("LFBO", "Toulouse Blagnac",          43.6293,   1.3638,  499, 11483, "FR"),
        ("LFBD", "Bordeaux Mérignac",         44.8283,  -0.7155,  161, 10171, "FR"),
        ("LFRS", "Nantes Atlantique",         47.1532,  -1.6108,   90,  9843, "FR"),
        ("LFMK", "Carcassonne",               43.2160,   2.3063,  433,  7218, "FR"),
        ("LFST", "Strasbourg Entzheim",       48.5383,   7.6283,  505,  7874, "FR"),
        ("LFSB", "Bâle-Mulhouse",             47.5896,   7.5299,  885,  9843, "FR"),
        ("LFML", "Marseille Provence",        43.4393,   5.2214,   74, 11483, "FR"),
        ("LFMH", "Saint-Etienne Bouthéon",    45.5406,   4.2963, 1325,  7218, "FR"),
        ("LFMT", "Montpellier Méditerranée",  43.5762,   3.9630,   17, 8858, "FR"),
        ("LFBP", "Pau Pyrénées",              43.3800,  -0.4186,  616,  9843, "FR"),
        ("LFBZ", "Biarritz Pays Basque",      43.4683,  -1.5231,   245, 9843, "FR"),
        ("LFKJ", "Ajaccio Napoléon Bonaparte",41.9236,   8.8023,   83,  7874, "FR"),
        ("LFKB", "Bastia Poretta",            42.5527,   9.4838,  116,  8530, "FR"),
        ("LFPB", "Paris Le Bourget",          48.9694,   2.4414,  217, 10827, "FR"),
        ("LFOB", "Beauvais-Tillé",            49.4544,   2.1128,  359, 10007, "FR"),
        ("LFQQ", "Lille Lesquin",             50.5620,   3.0872,  157,  9186, "FR"),
        ("LFRN", "Rennes Saint-Jacques",      48.0697,  -1.7347,  119, 8202, "FR"),
        ("LFRB", "Brest Bretagne",            48.4479,  -4.4185,  325,  9843, "FR"),
        # Switzerland
        ("LSZH", "Zurich",                   47.4647,   8.5492, 1416, 12139, "CH"),
        ("LSGG", "Genève Cointrin",           46.2380,   6.1090, 1411, 12795, "CH"),
        ("LSZB", "Berne Belp",               46.9141,   7.4989, 1674, 6562, "CH"),
        ("LSZA", "Lugano",                   46.0040,   8.9103, 915, 5774, "CH"),
        # Germany
        ("EDDF", "Frankfurt am Main",        50.0333,   8.5706,  364, 13123, "DE"),
        ("EDDM", "Munich",                   48.3537,  11.7861, 1487, 13123, "DE"),
        ("EDDB", "Berlin Brandenburg",       52.3667,  13.5033,  148, 12467, "DE"),
        ("EDDS", "Stuttgart",                48.6900,   9.2220, 1312,  9843, "DE"),
        ("EDDL", "Düsseldorf",               51.2895,   6.7668,  147, 10826, "DE"),
        ("EDDH", "Hamburg",                  53.6304,  10.0066,   53, 12139, "DE"),
        ("EDDK", "Cologne Bonn",             50.8659,   7.1427,  302, 12467, "DE"),
        # Spain
        ("LEMD", "Madrid Barajas",           40.4719,  -3.5622, 2001, 14764, "ES"),
        ("LEBL", "Barcelona El Prat",        41.2971,   2.0785,   12, 11483, "ES"),
        ("LEPA", "Palma de Majorque",        39.5516,   2.7388,   27, 10728, "ES"),
        ("LEMG", "Málaga Costa del Sol",     36.6750,  -4.4991,   52, 10499, "ES"),
        ("LEAL", "Alicante",                 38.2822,  -0.5582,  142,  9843, "ES"),
        ("LEVC", "Valencia",                 39.4893,  -0.4816,  237,  9843, "ES"),
        ("LEZL", "Séville",                  37.4180,  -5.8931,   34, 10171, "ES"),
        ("LEGR", "Grenade",                  37.1887,  -3.7775, 1860,  9186, "ES"),
        # Italy
        ("LIRF", "Rome Fiumicino",           41.8002,  12.2388,   14, 12795, "IT"),
        ("LIMC", "Milan Malpensa",           45.6306,   8.7281,  768, 12861, "IT"),
        ("LIME", "Bergamo Orio al Serio",    45.6739,   9.7044,  782,  9186, "IT"),
        ("LIPZ", "Venise Marco Polo",        45.5053,  12.3519,    7,  9843, "IT"),
        ("LIPE", "Bologne Borgo Panigale",   44.5354,  11.2887,  123,  9186, "IT"),
        ("LICC", "Catania Fontanarossa",     37.4668,  15.0664,   39,  9843, "IT"),
        ("LICJ", "Palerme Punta Raisi",      38.1759,  13.0910,   65, 10827, "IT"),
        ("LIMS", "Parme",                    44.8247,  10.2963,  164,  7218, "IT"),
        ("LIRN", "Naples Capodichino",       40.8860,  14.2908,  294,  8858, "IT"),
        ("LIEO", "Olbia Costa Smeralda",     40.8989,   9.5177,   37,  8858, "IT"),
        ("LIEA", "Alghero Fertilia",         40.6321,   8.2918,   87,  9843, "IT"),
        # UK
        ("EGLL", "London Heathrow",          51.4775,  -0.4614,   83, 12001, "UK"),
        ("EGKK", "London Gatwick",           51.1481,  -0.1903,  203, 10879, "UK"),
        ("EGSS", "London Stansted",          51.8850,   0.2350,  347,  9843, "UK"),
        ("EGGW", "London Luton",             51.8747,  -0.3683,  526,  7087, "UK"),
        ("EGCC", "Manchester",               53.3537,  -2.2750,  257,  9193, "UK"),
        ("EGPH", "Edinburgh",                55.9500,  -3.3725,  135,  8399, "UK"),
        ("EGPF", "Glasgow",                  55.8719,  -4.4330,   26,  8720, "UK"),
        # Belgium / Netherlands / Luxembourg
        ("EBBR", "Bruxelles National",       50.9014,   4.4844,  184, 11936, "BE"),
        ("EBCI", "Charleroi",                50.4592,   4.4536,  614,  8202, "BE"),
        ("EHAM", "Amsterdam Schiphol",       52.3086,   4.7639,   -11, 11483, "NL"),
        ("EBBR", "Bruxelles National",       50.9014,   4.4844,  184, 11936, "BE"),
        ("ELLX", "Luxembourg Findel",        49.6265,   6.2044, 1234,  9843, "LU"),
        # Portugal
        ("LPPT", "Lisbonne Portela",         38.7813,  -9.1359,  374, 11811, "PT"),
        ("LPFR", "Faro",                     37.0144,  -7.9659,   24, 8546, "PT"),
        ("LPPR", "Porto Francisco Sá Carneiro", 41.2481, -8.6814, 228, 11089, "PT"),
        # Austria
        ("LOWW", "Vienne Schwechat",         48.1103,  16.5697,  600, 11811, "AT"),
        ("LOWI", "Innsbruck",                47.2602,  11.3439, 1907,  6562, "AT"),
        ("LOWS", "Salzbourg",                47.7933,  13.0043, 1411,  9186, "AT"),
        # Greece
        ("LGAV", "Athènes Venizelos",        37.9364,  23.9445,  308, 13287, "GR"),
        ("LGTS", "Thessalonique",            40.5197,  22.9709,  22, 9843, "GR"),
        ("LGKR", "Corfou",                   39.6016,  19.9115,  20, 7218, "GR"),
        # North Africa
        ("DAAG", "Alger Houari Boumediene",  36.6910,   3.2154,  82, 11483, "DZ"),
        ("DTMB", "Monastir Habib Bourguiba", 35.7588,  10.7549,   14,  9843, "TN"),
        ("GMMN", "Casablanca Mohammed V",    33.3675,  -7.5900,  656, 12139, "MA"),
        ("GMME", "Rabat Salé",               34.0515,  -6.7513,  276,  9843, "MA"),
        # Israel / Middle East
        ("LLBG", "Tel Aviv Ben Gurion",      32.0114,  34.8867,  135, 13944, "IL"),
        # Scandinavia
        ("ENGM", "Oslo Gardermoen",          60.1939,  11.1004,  681, 11811, "NO"),
        ("ESSA", "Stockholm Arlanda",        59.6519,  17.9186,  137, 10833, "SE"),
        ("EKCH", "Copenhague Kastrup",       55.6180,  12.6561,   17, 11122, "DK"),
        ("EFHK", "Helsinki Vantaa",          60.3172,  24.9630,  179, 11286, "FI"),
        # Poland / Czech Rep.
        ("EPWA", "Varsovie Chopin",          52.1657,  20.9671,  362,  9843, "PL"),
        ("LKPR", "Prague Vaclav Havel",      50.1008,  14.2600, 1247,  9843, "CZ"),
        # Hungary / Romania
        ("LHBP", "Budapest Liszt Ferenc",    47.4298,  19.2611,  495, 12139, "HU"),
        ("LROP", "Bucarest Henri Coanda",    44.5722,  26.1022,  314, 11483, "RO"),
        # Russia / Ukraine
        ("UUEE", "Moscou Cheremetievo",      55.9726,  37.4146,  630, 12139, "RU"),
        ("UKKK", "Kiev Boryspil",            50.3450,  30.8942,  427, 13120, "UA"),
    ]

    c.executemany(
        "INSERT OR REPLACE INTO airports (icao, name, latitude, longitude, elevation_ft, longest_rwy_ft, country) VALUES (?,?,?,?,?,?,?)",
        airports,
    )
    conn.commit()
    conn.close()
    print(f"[OK] airports.db créée ({len(airports)} aéroports)")


if __name__ == "__main__":
    os.makedirs(DB_DIR, exist_ok=True)
    create_obstacles_db()
    create_airports_db()
    print("[OK] Bases de données initialisées.")
