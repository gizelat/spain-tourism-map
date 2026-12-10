"""Animated comic-style map of where tourists stay in Spain, month by month.

Data: INE table 2941 (guests in hotels, apartments, campsites, rural stays and hostels).
Run:  python comic_map.py            -> output/spain_comic_map.gif
      python comic_map.py --year 2024 --speed 1.2
"""
import argparse
import io
import os
import ssl
import warnings

import certifi
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from matplotlib import font_manager
from matplotlib.patches import Ellipse, Polygon
from PIL import Image
from shapely.affinity import translate

INE_URL = "https://www.ine.es/jaxiT3/files/t/en/csv_bdsc/2941.csv"
PROVINCES_URL = ("https://raw.githubusercontent.com/codeforgermany/click_that_hood/main/"
                 "public/data/spain-provinces.geojson")
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/bangers/Bangers-Regular.ttf"
FONT = "Bangers"

INK = "#111111"
PAPER = "#FFF8E7"
DOTS = "#BFE3F2"
YELLOW = "#FFE23D"
RED = "#E63946"
FLAG_RED, FLAG_YELLOW = "#AA151B", "#F1BF00"
BANDS = [
    (0, "under 250k", "#FFF3B0"),
    (250_000, "250k+", "#9BE3F9"),
    (500_000, "500k+", "#FF9EC4"),
    (1_000_000, "1M+", "#FFA62B"),
    (2_000_000, "2M+", RED),
]

SHORT_NAMES = {
    "Asturias, Principado de": "Asturias", "Balears, Illes": "Baleares", "Madrid, Comunidad de": "Madrid",
    "Murcia, Región de": "Murcia", "Navarra, Comunidad Foral de": "Navarra", "Rioja, La": "La Rioja",
    "Castilla - La Mancha": "Castilla-La Mancha", "Comunitat Valenciana": "Valencia",
}

# INE community code -> province codes
PROVINCES = {
    "01": ["04", "11", "14", "18", "21", "23", "29", "41"], "02": ["22", "44", "50"], "03": ["33"],
    "04": ["07"], "05": ["35", "38"], "06": ["39"], "07": ["05", "09", "24", "34", "37", "40", "42", "47", "49"],
    "08": ["02", "13", "16", "19", "45"], "09": ["08", "17", "25", "43"], "10": ["03", "12", "46"],
    "11": ["06", "10"], "12": ["15", "27", "32", "36"], "13": ["28"], "14": ["30"], "15": ["31"],
    "16": ["01", "20", "48"], "17": ["26"], "18": ["51"], "19": ["52"],
}

# hand-placed label positions (lon, lat) so the bubbles don't sit on borders
LABELS = {
    "01": (-4.6, 37.4), "02": (-0.7, 41.5), "03": (-5.9, 43.3), "04": (3.0, 38.6), "05": (-10.7, 37.35),
    "07": (-4.7, 41.8), "08": (-2.8, 39.3), "09": (1.6, 41.9), "10": (0.7, 39.4), "12": (-8.0, 42.7),
    "13": (-3.7, 40.45), "14": (-1.4, 37.95), "16": (-2.6, 43.0),
}


def ca_bundle(path="ine_ca_bundle.pem"):
    # ine.es doesn't send its intermediate cert, so requests can't verify it on its own
    if not os.path.exists(path):
        der = requests.get("http://www.cert.fnmt.es/certs/ACCOMP.crt", timeout=60).content
        with open(path, "w") as f:
            f.write(open(certifi.where()).read() + "\n" + ssl.DER_cert_to_PEM_cert(der))
    return path


def download(url, **kwargs):
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=600, **kwargs)
            r.raise_for_status()
            return r.content
        except requests.exceptions.RequestException:
            if attempt == 2:
                raise
            print("download failed, retrying...")


def load_font(path="Bangers-Regular.ttf"):
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(download(FONT_URL))
    font_manager.fontManager.addfont(path)


def load_tourists(year=None):
    raw = download(INE_URL, verify=ca_bundle())
    df = pd.read_csv(io.BytesIO(raw), sep=";", encoding="utf-8-sig", dtype=str)
    df = df.apply(lambda c: c.str.strip())
    df = df[df["Autonomous Communities and Cities"].notna()
            & df["Residence: Nivel 2"].isna()
            & (df["Guests and overnight stays"] == "Guests")]

    df["value"] = pd.to_numeric(df["Total"].str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
                                errors="coerce")
    df["code"] = df["Autonomous Communities and Cities"].str[:2]
    df["name"] = df["Autonomous Communities and Cities"].str[3:].replace(SHORT_NAMES)
    df["date"] = pd.to_datetime(df["Periodo"].str.replace("M", "-"), format="%Y-%m")

    if year is None:
        months = df.groupby(df.date.dt.year).date.nunique()
        year = months[months == 12].index.max()  # latest full year

    table = df[df.date.dt.year == year].groupby(["code", "date"])["value"].sum(min_count=1).unstack()
    names = df.drop_duplicates("code").set_index("code")["name"]
    return table, names, year


def load_regions():
    prov = gpd.read_file(PROVINCES_URL)
    prov["code"] = prov.cod_prov.map({p: c for c, ps in PROVINCES.items() for p in ps})
    geo = prov.dissolve(by="code").geometry.buffer(0.02).buffer(-0.02).simplify(0.01).buffer(0)
    geo["05"] = translate(geo["05"], 5.5, 6.5)  # move the Canaries up next to the mainland
    return geo


def band_colour(v):
    return [c for low, _, c in BANDS if v >= low][-1]


def fmt(v):
    return f"{v / 1e6:.1f}M" if v >= 1e6 else f"{v / 1e3:.0f}K"


def starburst(ax, x, y, r_out, r_in, points=14, **kw):
    a = np.linspace(0, 2 * np.pi, 2 * points, endpoint=False)
    r = np.where(np.arange(2 * points) % 2 == 0, r_out, r_in) * (1 + 0.08 * np.sin(a * 3))
    ax.add_patch(Polygon(np.c_[x + r * np.cos(a), y + r * np.sin(a) * 1.25], closed=True, **kw))


def spanish_flag(ax, x, y, w, h):
    t = np.linspace(0, 1, 40)
    xs = x + t * w
    wave = 0.008 * np.sin(t * 3 * np.pi) * t
    for top, bottom, c in [(0, 0.25, FLAG_RED), (0.25, 0.75, FLAG_YELLOW), (0.75, 1, FLAG_RED)]:
        pts = np.r_[np.c_[xs, y - top * h + wave], np.c_[xs[::-1], (y - bottom * h + wave)[::-1]]]
        ax.add_patch(Polygon(pts, closed=True, facecolor=c, edgecolor="none", zorder=6))
    edge = np.r_[np.c_[xs, y + wave], np.c_[xs[::-1], (y - h + wave)[::-1]]]
    ax.add_patch(Polygon(edge + [0.006, -0.006], closed=True, facecolor=INK, edgecolor="none", zorder=5))
    ax.add_patch(Polygon(edge, closed=True, facecolor="none", edgecolor=INK, lw=2.6, zorder=7))
    ax.plot([x, x], [y + 0.012, y - h - 0.09], color=INK, lw=4, solid_capstyle="round", zorder=7)
    ax.add_patch(Ellipse((x, y + 0.014), 0.014, 0.0112, facecolor=YELLOW, edgecolor=INK, lw=2, zorder=8))


def draw_month(date, table, names, geo, year):
    month = table[date]
    yearly = table.sum(axis=1).drop(["18", "19"], errors="ignore")  # leave out Ceuta and Melilla
    top3 = yearly.nlargest(3)
    total = table.values.sum()

    with plt.xkcd(scale=1.2, length=110, randomness=2):
        plt.rcParams["path.effects"] = []
        fig = plt.figure(figsize=(10.8, 13.5), dpi=100)
        fig.patch.set_facecolor(PAPER)

        # halftone background
        bg = fig.add_axes([0, 0, 1, 1], zorder=-1)
        bg.set_axis_off()
        gx, gy = np.meshgrid(np.linspace(0, 1, 46), np.linspace(0, 1, 58))
        bg.scatter(gx, gy + (np.arange(46) % 2) * 0.0087, s=30, color=DOTS, linewidths=0)
        bg.set_xlim(0, 1)
        bg.set_ylim(0, 1)

        ax = fig.add_axes([0.02, 0.16, 0.96, 0.62])
        ax.set_axis_off()
        gpd.GeoSeries([translate(geo.union_all(), 0.22, -0.22)]).plot(ax=ax, color=INK, linewidth=0)
        gpd.GeoSeries(list(geo.values)).plot(ax=ax, color=[band_colour(month[c]) for c in geo.index],
                                             edgecolor=INK, linewidth=2.6)
        x0, y0, x1, y1 = geo["05"].bounds
        ax.plot([x0 - 0.4, x1 + 0.4, x1 + 0.4, x0 - 0.4, x0 - 0.4],
                [y0 - 0.4, y0 - 0.4, y1 + 0.4, y1 + 0.4, y0 - 0.4], color=INK, lw=2)
        ax.set_aspect(1 / 0.78)
        ax.set_xlim(-13.3, 4.9)
        ax.set_ylim(33.6, 44.2)

        for code in month.nlargest(5).index:
            p = geo[code].representative_point()
            x, y = LABELS.get(code, (p.x, p.y))
            ax.text(x, y, f"{fmt(month[code])}!\n{names[code]}", ha="center", va="center", fontsize=20,
                    fontfamily=FONT, color=INK, linespacing=0.95, zorder=8,
                    bbox=dict(boxstyle="round,pad=0.35,rounding_size=0.8", fc="white", ec=INK, lw=2.4))

        fig.text(0.5, 0.968, "Visiting Spain? Skip the hot spots.", ha="center", va="center", fontsize=26,
                 fontfamily=FONT, color=INK)
        fig.text(0.5, 0.915, "3 OF SPAIN'S 17 REGIONS GET ALMOST HALF ITS TOURISTS!", ha="center", va="center",
                 fontsize=36, fontfamily=FONT, color=INK, rotation=1.5,
                 bbox=dict(boxstyle="square,pad=0.35", fc=YELLOW, ec=INK, lw=3.5))
        fig.text(0.5, 0.858, f"{', '.join(names[c] for c in top3.index[:2])} and {names[top3.index[2]]} had "
                             f"{top3.sum() / total * 100:.0f}% of {year}'s {total / 1e6:.0f}M tourists",
                 ha="center", va="center", fontsize=22, fontfamily=FONT, color=INK)

        top = fig.add_axes([0, 0, 1, 1], zorder=5)
        top.set_axis_off()
        top.set_xlim(0, 1)
        top.set_ylim(0, 1)

        starburst(top, 0.13, 0.57, 0.115, 0.083, facecolor=RED, edgecolor=INK, lw=3)
        starburst(top, 0.13, 0.57, 0.092, 0.069, facecolor=YELLOW, edgecolor=INK, lw=2)
        top.text(0.13, 0.585, date.strftime("%B").upper(), ha="center", va="center", fontsize=28,
                 fontfamily=FONT, color=INK, rotation=-6)
        top.text(0.13, 0.55, f"{month.sum() / 1e6:.1f}M tourists!", ha="center", va="center", fontsize=16,
                 fontfamily=FONT, color=INK, rotation=-6)

        spanish_flag(top, 0.79, 0.37, 0.14, 0.075)

        for i, d in enumerate(table.columns):
            x = 0.115 + i * 0.07
            now = d == date
            top.add_patch(Ellipse((x, 0.115), 0.052, 0.0416, facecolor=YELLOW if now else "white",
                                  edgecolor=INK, lw=3 if now else 1.8))
            top.text(x, 0.113, d.strftime("%b")[0], ha="center", va="center", fontsize=24 if now else 18,
                     fontfamily=FONT, color=INK)

        for i, (_, label, c) in enumerate(BANDS):
            x = 0.09 + i * 0.172
            top.add_patch(plt.Rectangle((x, 0.045), 0.035, 0.026, facecolor=c, edgecolor=INK, lw=2))
            top.text(x + 0.045, 0.058, label, ha="left", va="center", fontsize=17, fontfamily=FONT, color=INK)
        top.text(0.5, 0.012, f"Tourists in the region that month. Source: INE {year}, table 2941",
                 ha="center", va="bottom", fontsize=13, fontfamily=FONT, color="#555555")

        buf = io.BytesIO()
        fig.savefig(buf, format="png", facecolor=PAPER)
        plt.close(fig)
    return Image.open(buf).convert("RGB")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, help="defaults to the latest complete year")
    parser.add_argument("--speed", type=float, default=1.7, help="seconds per month")
    parser.add_argument("--out", default="output/spain_comic_map.gif")
    args = parser.parse_args()

    warnings.filterwarnings("ignore", module="matplotlib")  # xkcd mode complains about missing fonts
    warnings.filterwarnings("ignore", message="Geometry is in a geographic CRS")

    load_font()
    table, names, year = load_tourists(args.year)
    geo = load_regions()
    print(f"{year}: {table.values.sum() / 1e6:.1f}M tourists")

    stills = [draw_month(d, table, names, geo, year) for d in table.columns]
    palette = stills[7].quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    frames = [s.quantize(palette=palette, dither=Image.Dither.NONE) for s in stills]

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    frames[0].save(args.out, save_all=True, append_images=frames[1:], duration=int(args.speed * 1000), loop=0,
                   optimize=True)
    print("saved", args.out)


if __name__ == "__main__":
    main()
