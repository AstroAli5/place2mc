"""The whole Earth in one Minecraft world, at one block a metre: where any latitude and longitude goes.

UTM (Universal Transverse Mercator): 60 zones, each 6 degrees of longitude wide, each a transverse Mercator projection
true to scale within about 0.1 % (scale 0.9996 on the zone's middle line). In Minecraft the zones sit side by side
along X, a million blocks each, so all 60 fit inside the world border (29,999,984): zone 1 is centred on
X = -29,500,000, zone 60 on X = 29,500,000. Z is north-south: Z = -northing (north is -Z in Minecraft), with the
equator at Z = 0 and the southern hemisphere's northings taken from the equator, not from UTM's 10,000 km false
northing. UTM covers 80 degrees south to 84 degrees north; the poles are not in it.

A place is built in an 800 x 800 cell of this grid (50 x 50 chunks), so places never overlap and the cells of one
zone join up. A zone is 1,250 cells wide, so no cell crosses into the next zone.

Formulas: the Krüger series (Karney 2011) on WGS 84, as in the UTM article's "From latitude, longitude to UTM
coordinates" and back; tests/check_earth.py compares them with PROJ."""
import math

A_AXIS, F = 6378137.0, 1 / 298.257223563       # WGS 84
K0, E0 = 0.9996, 500000.0
ZONE_WIDTH = 1_000_000                          # Minecraft blocks along X for each UTM zone
CELL = 800                                      # one built place: 800 x 800 blocks, 50 x 50 chunks
LAT_MIN, LAT_MAX = -80.0, 84.0

_n = F / (2 - F)
_A = A_AXIS / (1 + _n) * (1 + _n ** 2 / 4 + _n ** 4 / 64)
_ALPHA = (_n / 2 - 2 * _n ** 2 / 3 + 5 * _n ** 3 / 16 + 41 * _n ** 4 / 180,
          13 * _n ** 2 / 48 - 3 * _n ** 3 / 5 + 557 * _n ** 4 / 1440,
          61 * _n ** 3 / 240 - 103 * _n ** 4 / 140,
          49561 * _n ** 4 / 161280)
_BETA = (_n / 2 - 2 * _n ** 2 / 3 + 37 * _n ** 3 / 96 - _n ** 4 / 360,
         _n ** 2 / 48 + _n ** 3 / 15 - 437 * _n ** 4 / 1440,
         17 * _n ** 3 / 480 - 37 * _n ** 4 / 840,
         4397 * _n ** 4 / 161280)
_DELTA = (2 * _n - 2 * _n ** 2 / 3 - 2 * _n ** 3 + 116 * _n ** 4 / 45,
          7 * _n ** 2 / 3 - 8 * _n ** 3 / 5 - 227 * _n ** 4 / 45,
          56 * _n ** 3 / 15 - 136 * _n ** 4 / 35,
          4279 * _n ** 4 / 630)
_C = 2 * math.sqrt(_n) / (1 + _n)


def zone_of(lon):
    """The UTM zone (1 to 60) of a longitude: plain 6-degree zones."""
    return int(math.floor((lon + 180) / 6)) % 60 + 1


def central_meridian(zone):
    return (zone - 1) * 6 - 177


def utm(lat, lon, zone=None):
    """(easting, signed northing, zone): metres; the northing counts from the equator (negative to the south)."""
    zone = zone or zone_of(lon)
    phi, lam = math.radians(lat), math.radians(lon - central_meridian(zone))
    t = math.sinh(math.atanh(math.sin(phi)) - _C * math.atanh(_C * math.sin(phi)))
    xi, eta = math.atan2(t, math.cos(lam)), math.atanh(math.sin(lam) / math.sqrt(1 + t * t))
    e = eta + sum(a * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, a in enumerate(_ALPHA, 1))
    n = xi + sum(a * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, a in enumerate(_ALPHA, 1))
    return E0 + K0 * _A * e, K0 * _A * n, zone


def latlon(easting, northing, zone):
    """The inverse of utm(): (lat, lon) in degrees."""
    xi, eta = northing / (K0 * _A), (easting - E0) / (K0 * _A)
    xi2 = xi - sum(b * math.sin(2 * j * xi) * math.cosh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    eta2 = eta - sum(b * math.cos(2 * j * xi) * math.sinh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    chi = math.asin(math.sin(xi2) / math.cosh(eta2))
    phi = chi + sum(d * math.sin(2 * j * chi) for j, d in enumerate(_DELTA, 1))
    lam = math.atan2(math.sinh(eta2), math.cos(xi2))
    return math.degrees(phi), central_meridian(zone) + math.degrees(lam)


def zone_at(x):
    """The UTM zone of a Minecraft X: zone z covers X from (z-31) to (z-30) million."""
    return min(60, max(1, int(math.floor(x / ZONE_WIDTH)) + 31))


def utm_array(lat, lon, zone):
    """utm() for numpy arrays of latitudes and longitudes, all in one zone: (easting, signed northing)."""
    import numpy as np
    phi, lam = np.radians(lat), np.radians(np.asarray(lon, dtype=float) - central_meridian(zone))
    t = np.sinh(np.arctanh(np.sin(phi)) - _C * np.arctanh(_C * np.sin(phi)))
    xi, eta = np.arctan2(t, np.cos(lam)), np.arctanh(np.sin(lam) / np.sqrt(1 + t * t))
    e = eta + sum(a * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, a in enumerate(_ALPHA, 1))
    n = xi + sum(a * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, a in enumerate(_ALPHA, 1))
    return E0 + K0 * _A * e, K0 * _A * n


def latlon_array(easting, northing, zone):
    """latlon() for numpy arrays: (lat, lon) in degrees."""
    import numpy as np
    xi, eta = np.asarray(northing, dtype=float) / (K0 * _A), (np.asarray(easting, dtype=float) - E0) / (K0 * _A)
    xi2 = xi - sum(b * np.sin(2 * j * xi) * np.cosh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    eta2 = eta - sum(b * np.cos(2 * j * xi) * np.sinh(2 * j * eta) for j, b in enumerate(_BETA, 1))
    chi = np.arcsin(np.sin(xi2) / np.cosh(eta2))
    phi = chi + sum(d * np.sin(2 * j * chi) for j, d in enumerate(_DELTA, 1))
    lam = np.arctan2(np.sinh(eta2), np.cos(xi2))
    return np.degrees(phi), central_meridian(zone) + np.degrees(lam)


def to_cell(lat, lon, origin, zone=None):
    """Where latitudes and longitudes (numpy arrays) are in blocks from a cell's north-west corner (x east, z south),
    in the cell's own zone even a little outside it, so a cell and its map data line up with the grid. zone: that of
    the cell, when origin is a little outside it (a margin round the cell)."""
    zone = zone or zone_at(origin[0])
    e, n = utm_array(lat, lon, zone)
    return (zone - 30.5) * ZONE_WIDTH + (e - E0) - origin[0], -n - origin[1]


def cell_latlon(origin, size=CELL, zone=None):
    """(lat, lon) of the middle of every block column of a cell (or any square from origin), as [z, x] arrays."""
    import numpy as np
    zone = zone or zone_at(origin[0])
    xs, zs = np.meshgrid(origin[0] + np.arange(size) + 0.5, origin[1] + np.arange(size) + 0.5)
    return latlon_array(xs - (zone - 30.5) * ZONE_WIDTH + E0, -zs, zone)


def to_mc(lat, lon):
    """Minecraft (X, Z) of a latitude and longitude (block centre not rounded). Raises ValueError near the poles."""
    if not LAT_MIN <= lat <= LAT_MAX:
        raise ValueError(f"latitude {lat:.3f} is outside UTM (80 S to 84 N)")
    e, n, zone = utm(lat, lon)
    return (zone - 30.5) * ZONE_WIDTH + (e - E0), -n


def from_mc(x, z):
    """(lat, lon) of a Minecraft X, Z: the inverse of to_mc()."""
    zone = zone_at(x)
    e = x - (zone - 30.5) * ZONE_WIDTH + E0
    return latlon(e, -z, zone)


def cell_of(x, z):
    """The cell (i, j) holding Minecraft X, Z."""
    return int(math.floor(x / CELL)), int(math.floor(z / CELL))


def cell_origin(cell):
    """The north-west corner (X, Z) of a cell."""
    return cell[0] * CELL, cell[1] * CELL


def cell_centre(cell):
    """(lat, lon) of a cell's middle."""
    x0, z0 = cell_origin(cell)
    return from_mc(x0 + CELL / 2, z0 + CELL / 2)


def cell_id(cell):
    """A name for a cell's files: c<i>_<j> with m for minus (c-36875_-6790 -> cm36875_m6790)."""
    return "c" + "_".join(("m" if v < 0 else "") + str(abs(v)) for v in cell)
