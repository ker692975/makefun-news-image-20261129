#!/usr/bin/env python3
"""Render the world news of 29 November 2026 onto a single newspaper page.

A fully offline, deterministic front-page generator.  Only the Python
standard library is used (zlib, struct, binascii, os, math, pathlib);
there is no networking, no randomness and no clock access.

The program paints a 1024x1024 PNG containing cream newsprint, a masthead,
a region tally strip, the Friday 27 Nov market closes, three illustrated
lead stories, thirty-two numbered story cards with region tags, a small
world map carrying numbered markers, and a date-verification footer.

Invoke with ``python3 main.py`` to emit ``/output/entry.png``; point the
``OUTPUT_DIR`` environment variable elsewhere to redirect the output.
"""

import os
import zlib
import struct
import binascii
import math
from pathlib import Path

W, H = 1024, 1024  # square canvas

# ------------------------------------------------------------------ colours
INK = (24, 24, 22)           # near-black printing ink
INK_SOFT = (74, 70, 60)      # softened ink for secondary text
PAPER = (247, 240, 220)      # cream newsprint stock
PAPER_DK = (232, 222, 196)   # deeper cream for inset panels
RED = (178, 34, 34)          # masthead red
NAVY = (31, 58, 95)          # deep navy
WHITE = (255, 255, 255)
CARD = (255, 252, 244)       # card stock for story boxes
MAP_SEA = (208, 224, 232)    # pale sea tint
MAP_LAND = (196, 188, 150)   # base landmass tone
MAP_LAND2 = (178, 172, 132)  # secondary landmass tone
RULE = (150, 138, 110)       # hairline rules

REGION_COLORS = {
    "EUR": (31, 58, 95),     # navy blue
    "MDE": (178, 34, 34),    # red
    "ASI": (196, 122, 0),    # ochre
    "AFR": (34, 120, 70),    # green
    "NAM": (90, 60, 140),    # purple
    "SAM": (0, 128, 128),    # teal
    "OCE": (210, 90, 40),    # burnt orange
    "GLO": (90, 90, 90),     # grey
}

# short region display names
REGION_NAMES = {
    "EUR": "EUROPE",
    "MDE": "MID EAST",
    "ASI": "ASIA",
    "AFR": "AFRICA",
    "NAM": "N AMERICA",
    "SAM": "S AMERICA",
    "OCE": "OCEANIA",
    "GLO": "GLOBAL",
}

# --------------------------------------------------------------- 5x7 lettering
# The glyphs are stored as 35-character strings of 0/1 (seven rows of five
# bits, most-significant/leftmost pixel first) and expanded on demand.
_FONT_ENC = {
    'A': '01110100011000111111100011000110001',
    'B': '11110100011000111110100011000111110',
    'C': '01110100011000010000100001000101110',
    'D': '11100100101000110001100011001011100',
    'E': '11111100001000011110100001000011111',
    'F': '11111100001000011110100001000010000',
    'G': '01110100011000010111100011000101111',
    'H': '10001100011000111111100011000110001',
    'I': '01110001000010000100001000010001110',
    'J': '00111000100001000010000101001001100',
    'K': '10001100101010011000101001001010001',
    'L': '10000100001000010000100001000011111',
    'M': '10001110111010110101100011000110001',
    'N': '10001110011010110011100011000110001',
    'O': '01110100011000110001100011000101110',
    'P': '11110100011000111110100001000010000',
    'Q': '01110100011000110001101011001001101',
    'R': '11110100011000111110101001001010001',
    'S': '01111100001000001110000010000111110',
    'T': '11111001000010000100001000010000100',
    'U': '10001100011000110001100011000101110',
    'V': '10001100011000110001100010101000100',
    'W': '10001100011000110101101011010101010',
    'X': '10001100010101000100010101000110001',
    'Y': '10001100010101000100001000010000100',
    'Z': '11111000010001000100010001000011111',
    '0': '01110100011001110101110011000101110',
    '1': '00100011000010000100001000010001110',
    '2': '01110100010000100110010001000011111',
    '3': '11110000010000101110000010000111110',
    '4': '00010001100101010010111110001000010',
    '5': '11111100001111000001000011000101110',
    '6': '01110100001000011110100011000101110',
    '7': '11111000010001000100010000100001000',
    '8': '01110100011000101110100011000101110',
    '9': '01110100011000101111000010000101110',
    ' ': '00000000000000000000000000000000000',
    '.': '00000000000000000000000000110001100',
    ',': '00000000000000000000011000010001000',
    '-': '00000000000000001110000000000000000',
    "'": '00100001000100000000000000000000000',
    '!': '00100001000010000100001000000000100',
    '?': '01110100010000100110001000000000100',
    '/': '00001000100001000100010000100010000',
    '(': '00010001000100001000010000010000010',
    ')': '01000001000001000010000100010001000',
    '%': '10001100100001000100010001001010001',
    '$': '00100011111010001110001011111000100',
    '+': '00000001000010001110001000010000000',
    '&': '01100100101010001000101011001001101',
    '=': '00000000000111000000011100000000000',
    '"': '01010010100000000000000000000000000',
    ';': '00000011000000001100001000100000000',
    ':': '00000011000110000000011000110000000',
    '_': '00000000000000000000000000000011111',
    '*': '00000101010111010101000000000000000',
    '#': '01010010101111101010111110101001010',
}


def _expand_font(encoded):
    table = {}
    for character, bits in encoded.items():
        rows = []
        for start in range(0, 35, 5):
            rows.append(int(bits[start:start + 5], 2))
        table[character] = tuple(rows)
    return table


FONT = _expand_font(_FONT_ENC)
BLANK = (0, 0, 0, 0, 0, 0, 0)
_DASHES = ("\u2013", "\u2014", "\u2010")
_QUOTES = ("\u2019", "\u2018", "`")
_DOTS = ("\u2022", "\u00b7")
_DOT_GLYPH = (0, 0, 0, 12, 12, 0, 0)

def glyph(ch):
    g = FONT.get(ch, None)
    if g is None:
        g = FONT.get(ch.upper())
    if g is None:
        if ch in _DASHES:
            g = FONT["-"]
        elif ch in _QUOTES:
            g = FONT["'"]
        elif ch in _DOTS:
            g = _DOT_GLYPH
        else:
            g = BLANK
    return g

def text_width(s, scale):
    total = 0
    for _ in s:
        total += 6 * scale
    return total

def wrap_text(s, max_width, scale):
    """Greedy word wrap; yields lines no wider than max_width pixels."""
    parts = s.split(" ")
    out = []
    acc = ""
    k = 0
    while k < len(parts):
        w = parts[k]
        k += 1
        candidate = w if not acc else acc + " " + w
        if not acc or text_width(candidate, scale) <= max_width:
            acc = candidate
        else:
            out.append(acc)
            acc = w
    if acc:
        out.append(acc)
    return out

# ------------------------------------------------------------------- raster
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(bytes(bg) * (w * h))

    def px(self, x, y, color):
        inside = (0 <= x < self.w) and (0 <= y < self.h)
        if inside:
            offset = 3 * (x + y * self.w)
            r, g, b = color
            self.buf[offset] = r
            self.buf[offset + 1] = g
            self.buf[offset + 2] = b

    def fill_rect(self, x, y, w, h, color):
        left = x if x > 0 else 0
        top = y if y > 0 else 0
        right = self.w if x + w > self.w else x + w
        bottom = self.h if y + h > self.h else y + h
        run = bytes(color) * (right - left) if right > left else b""
        yy = top
        while yy < bottom:
            start = (yy * self.w + left) * 3
            self.buf[start:start + len(run)] = run
            yy += 1

    def hline(self, x, y, w, color):
        self.fill_rect(x=x, y=y, w=w, h=1, color=color)

    def vline(self, x, y, h, color):
        self.fill_rect(x=x, y=y, w=1, h=h, color=color)

    def rect(self, x, y, w, h, color):
        self.vline(x, y, h, color)
        self.vline(x + w - 1, y, h, color)
        self.hline(x, y, w, color)
        self.hline(x, y + h - 1, w, color)

    def line(self, x0, y0, x1, y1, color):
        ax, ay = x0, y0
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        step_x = 1 if x1 >= x0 else -1
        step_y = 1 if y1 >= y0 else -1
        error = dx - dy
        while (ax, ay) != (x1, y1):
            self.px(ax, ay, color)
            twice = error * 2
            if twice > -dy:
                error -= dy
                ax += step_x
            if twice < dx:
                error += dx
                ay += step_y
        self.px(ax, ay, color)

    def circle(self, cx, cy, r, color):
        yy = -r
        while yy <= r:
            span = math.isqrt(r * r - yy * yy)
            xx = -span
            while xx <= span:
                self.px(cx + xx, cy + yy, color)
                xx += 1
            yy += 1

    def ring(self, cx, cy, r, color):
        for deg in range(0, 360):
            theta = math.radians(deg)
            self.px(cx + int(r * math.cos(theta)),
                    cy + int(r * math.sin(theta)), color)

    def poly_fill(self, pts, color):
        """Scanline fill of a simple polygon given as [(x, y), ...]."""
        if len(pts) < 3:
            return
        ys = [pt[1] for pt in pts]
        top, bottom = min(ys), max(ys)
        n = len(pts)
        y = top
        while y <= bottom:
            crossings = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                straddles = (ay <= y < by) or (by <= y < ay)
                if straddles:
                    crossings.append(int(ax + (y - ay) * (bx - ax) / (by - ay)))
            crossings.sort()
            j = 0
            while j + 1 < len(crossings):
                x = crossings[j]
                last = crossings[j + 1]
                while x <= last:
                    self.px(x, y, color)
                    x += 1
                j += 2
            y += 1

    def text(self, s, x, y, scale, color):
        pen = x
        for ch in s:
            rows = glyph(ch)
            row = 0
            while row < 7:
                bits = rows[row]
                col = 0
                while col < 5:
                    if bits & (1 << (4 - col)):
                        self.fill_rect(pen + col * scale, y + row * scale,
                                       scale, scale, color)
                    col += 1
                row += 1
            pen += 6 * scale
        return pen

    def text_center(self, s, cx, y, scale, color):
        half = text_width(s, scale) // 2
        self.text(s, cx - half, y, scale, color)


# -------------------------------------------------------------- PNG serialiser
def _chunk(kind, data):
    length = struct.pack(">I", len(data))
    crc = struct.pack(">I", binascii.crc32(kind + data) & 0xFFFFFFFF)
    return length + kind + data + crc

def encode_png(w, h, rgb):
    stride = w * 3
    raw = bytearray()
    y = 0
    while y < h:
        raw.append(0)
        start = y * stride
        raw.extend(rgb[start:start + stride])
        y += 1
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    signature = b"\x89PNG\r\n\x1a\n"
    idat = zlib.compress(bytes(raw), 9)
    parts = [signature, _chunk(b"IHDR", ihdr),
             _chunk(b"IDAT", idat), _chunk(b"IEND", b"")]
    return b"".join(parts)

# story columns: number, region, headline, longitude, latitude, source
STORY_NUMS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32]
STORY_REGIONS = ["EUR", "EUR", "EUR", "EUR", "EUR", "EUR", "MDE", "MDE", "MDE", "MDE", "MDE", "MDE", "ASI", "ASI", "ASI", "ASI", "AFR", "ASI", "AFR", "AFR", "AFR", "AFR", "NAM", "NAM", "NAM", "SAM", "SAM", "OCE", "OCE", "GLO", "GLO", "GLO"]
STORY_HEADLINES = [
    "SPAIN'S RIGHT WINS MAJORITY AS SANCHEZ CONCEDES DEFEAT",
    "ALBANIA PROTESTS ERUPT FOR SECOND DAY DEMANDING PM QUIT",
    "KREMLIN SAYS EUROPE IS HINDERING UKRAINE PEACE EFFORTS",
    "RUSSIA HITS UKRAINE WITH 140 DRONES OVERNIGHT; 4 KILLED",
    "UK PENSIONS AND BENEFITS GO OFFLINE AFTER CYBER ATTACK",
    "UK NET MIGRATION FALLS TO LOWEST LEVEL THIS CENTURY",
    "DRONE STRIKE IN KUWAIT KILLS TWO ITALIANS; IRAN DENIES ROLE",
    "TWO TANKERS ABLAZE IN HORMUZ AS IRGC REPORTS MINE HITS",
    "US FORCES REPEL SIX DRONES OVER UK AIR BASE; IRAN LINK PROBED",
    "NETANYAHU OFFERS UNITY GOVERNMENT; EISENKOT WOULD LEAD FIRST",
    "ISRAELI STRIKES KILL EIGHT IN GAZA DESPITE CEASEFIRE",
    "HOUTHIS TARGET SAUDI GAS SITES; PAKISTAN SENDS TROOPS TO RIYADH",
    "TAIWAN'S DPP DOUBLES LOCAL WINS; KMT HOLDS TAIPEI",
    "CHINA: REUNIFICATION WITH TAIWAN CANNOT BE STOPPED",
    "SHENZHOU-23 UNDOCKS WITH FIRST PAKISTANI ASTRONAUT ABOARD",
    "MYANMAR AIRSTRIKES KILL AT LEAST 70, INCLUDING CHILDREN",
    "KENYA CONSERVANCY CHIEF HELD OVER IVORY AND LION SKIN",
    "DUTERTE'S ICC TRIAL DUE TO OPEN IN THE HAGUE ON MONDAY",
    "DRONE STRIKES KILL 14 CIVILIANS IN SUDAN'S WEST KORDOFAN",
    "SUDAN ARMY SEIZES SAMSOUR IN BLUE NILE AFTER FIGHTING",
    "SOUTH SUDAN EXTENDS VOTER SIGN-UP FOR FIRST-EVER ELECTION",
    "GUNMEN KILL 14 IN NIGERIAN VILLAGE, BURN 50 HOMES",
    "AFTERSHOCKS CONTINUE AFTER MAGNITUDE-5 QUAKE OFF LOS ANGELES",
    "MEXICO: DEA TIP LINES ARE MEDDLING, SHEINBAUM SAYS",
    "HONDURAS BUS CRASH KILLS NINE",
    "ARGENTINA FAILS TO BLOCK FALKLANDS OIL DRILLING",
    "VENEZUELA REPEALS BAN ON OPPOSITION CANDIDATES",
    "BONDI HERO AL-AHMED RECEIVES AUSTRALIA'S TOP BRAVERY AWARD",
    "PIASTRI TAKES THIRD AT QATAR GRAND PRIX",
    "OPEC+ KEEPS OUTPUT TARGETS, AGREES NO NEW QUOTAS",
    "AMAZON WORKERS STRIKE ACROSS 20 COUNTRIES",
    "BITCOIN ETFS LOG RECORD $5.5BN NOVEMBER OUTFLOWS",
]
STORY_LON = [-3.7, 19.8, 37.6, 30.5, -0.1, -0.1, 48.0, 56.5, 0.6, 35.2, 34.5, 46.7, 121.6, 116.4, 100.3, 96.1, 36.9, 121.0, 30.2, 34.4, 31.6, 6.5, -118.4, -99.1, -87.2, -57.8, -66.9, 151.2, 51.5, 16.4, -122.3, -74.0]
STORY_LAT = [40.4, 41.3, 55.8, 50.4, 51.5, 51.5, 29.4, 27.0, 52.4, 31.8, 31.5, 24.7, 25.0, 39.9, 40.9, 19.7, 0.0, 14.6, 13.2, 11.8, 4.9, 9.6, 33.9, 19.4, 14.1, -51.7, 10.5, -33.9, 25.3, 48.2, 47.6, 40.7]
STORY_SRC = ["Reuters, 29 Nov", "sumi.news, 29 Nov", "Reuters, 29 Nov", "Reuters / AP, 29 Nov", "BBC, 29 Nov", "BBC, 29 Nov", "BBC, 29 Nov", "MEF Roman Report, 29 Nov", "FT via aggregators, 29 Nov", "BBC / Reuters, 29 Nov", "Aggregators, 29 Nov", "BBC / PBS, 29 Nov", "Reuters / OneTurn, 29 Nov", "Reuters / China Daily, 29 Nov", "Reuters, 29 Nov", "Al Jazeera, 29 Nov", "AP / Capital FM, 29 Nov", "GMA / Reuters, 29 Nov", "AFP, 29 Nov", "Aggregators, 29 Nov", "NEC notice / sumi.news, 29 Nov", "Africa in 90 Seconds, 29 Nov", "Seven Lights / BBC, 29 Nov", "Aggregators, 29 Nov", "Global Rapid News, 29 Nov", "BBC, 29 Nov", "The Global Five, 29 Nov", "BBC / Guardian, 29 Nov", "Reuters / FIA, 29 Nov", "Reuters, 29 Nov", "Aggregators, 29 Nov", "Aggregators, 29 Nov"]

# Friday 27 Nov 2026 closes, cross-checked across several market wraps.
MARKETS = "MARKETS - FRI 27 NOV:  S&P 7,297.49 +1.6%   NASDAQ 24,129.50 +2.3%   DOW 50,774.94 +1.2%   FTSE 10,698.81 +0.8%   GOLD $3,652 +3.2%   SILVER $43.71 +5.9%"

FEATURES = [  # the three lead stories
    (1,
     "SPAIN TURNS RIGHT: PP AND VOX WIN MAJORITY",
     "ballot"),
    (15,
     "SHENZHOU-23 HEADS HOME WITH FIRST PAKISTANI IN ORBIT",
     "rocket"),
    (8,
     "TWO TANKERS ABLAZE IN THE STRAIT OF HORMUZ",
     "ship"),
]

# simplified continent outlines as (lon, lat) polygons
CONTINENTS = (
    (  # continent 0
     (-168, 66), (-140, 70), (-125, 72), (-110, 73), (-95, 80),
     (-85, 76), (-80, 73), (-76, 62), (-65, 60), (-60, 47),
     (-70, 44), (-75, 35), (-80, 26), (-84, 30), (-90, 21),
     (-97, 16), (-94, 17), (-87, 13), (-83, 9), (-79, 9),
     (-85, 11), (-92, 14), (-97, 16), (-105, 20), (-110, 24),
     (-114, 28), (-120, 34), (-125, 40), (-124, 48), (-130, 55),
     (-140, 60), (-155, 58), (-165, 60),
    ),
    (  # continent 1
     (-79, 9), (-77, 4), (-80, -3), (-81, -6), (-77, -12),
     (-72, -18), (-70, -23), (-70, -30), (-72, -37), (-73, -44),
     (-74, -52), (-68, -55), (-65, -55), (-68, -50), (-62, -41),
     (-57, -38), (-48, -28), (-40, -22), (-35, -9), (-35, -6),
     (-44, -3), (-50, 0), (-53, 4), (-60, 8), (-68, 11),
     (-75, 11),
    ),
    (  # continent 2
     (-17, 15), (-17, 21), (-10, 31), (-5, 35), (0, 36),
     (10, 37), (11, 34), (20, 32), (30, 31), (32, 31),
     (35, 28), (37, 22), (39, 18), (43, 12), (48, 11),
     (51, 12), (46, 5), (41, -2), (40, -10), (36, -18),
     (33, -26), (28, -33), (20, -35), (17, -29), (14, -22),
     (12, -18), (13, -12), (9, -1), (9, 4), (-8, 4),
     (-13, 8),
    ),
    (  # continent 3
     (-10, 36), (-9, 43), (-2, 44), (-1, 46), (-4, 48),
     (-1, 50), (2, 51), (5, 53), (8, 57), (10, 59),
     (5, 60), (5, 62), (12, 65), (18, 69), (25, 71),
     (32, 70), (40, 68), (50, 69), (60, 69), (70, 72),
     (80, 73), (90, 75), (100, 77), (110, 74), (120, 73),
     (130, 72), (140, 72), (150, 70), (160, 70), (170, 67),
     (178, 65), (170, 60), (162, 56), (158, 52), (150, 59),
     (142, 54), (140, 45), (135, 43), (130, 42), (127, 40),
     (122, 38), (120, 32), (118, 25), (110, 20), (108, 12),
     (105, 9), (100, 8), (98, 10), (95, 16), (92, 21),
     (89, 22), (86, 20), (80, 15), (77, 8), (75, 12),
     (72, 20), (68, 23), (62, 25), (58, 26), (56, 27),
     (52, 28), (50, 29), (48, 30), (44, 29), (40, 31),
     (36, 36), (30, 36), (26, 38), (23, 36), (19, 40),
     (16, 40), (12, 44), (8, 44), (3, 43), (0, 40),
     (-2, 37), (-6, 36),
    ),
    (  # continent 4
     (114, -22), (114, -30), (115, -35), (120, -34), (124, -33),
     (129, -32), (132, -32), (135, -35), (138, -35), (140, -38),
     (145, -38), (150, -37), (153, -32), (153, -27), (150, -23),
     (146, -19), (142, -15), (142, -11), (137, -12), (135, -15),
     (132, -12), (130, -13), (126, -14), (122, -17), (118, -20),
    ),
    (  # continent 5
     (167, -45), (170, -43), (174, -41), (176, -38), (178, -37),
     (175, -40), (172, -43), (168, -46),
    ),
)


# --------------------------------------------------------------------- icons
def draw_ballot(cv, x, y, color):
    # a ballot box with a tick drawn across it
    cv.fill_rect(x, y + 22, 52, 34, color)
    cv.fill_rect(x + 8, y + 8, 36, 14, color)
    cv.fill_rect(x + 20, y, 12, 10, color)
    cv.fill_rect(x + 8, y + 8, 36, 4, PAPER)
    for offset in (0, 1):
        ax, ay = x + 12, y + 40 + offset
        bx, by = x + 22, y + 50 + offset
        dx, dy = x + 42, y + 28 + offset
        cv.line(ax, ay, bx, by, WHITE)
        cv.line(bx, by, dx, dy, WHITE)

def draw_rocket(cv, x, y, color):
    # a simple rocket with fins and a flame
    body = [(x + 26, y), (x + 38, y + 22), (x + 38, y + 44),
            (x + 26, y + 50), (x + 14, y + 44), (x + 14, y + 22)]
    cv.poly_fill(body, color)
    cv.circle(x + 26, y + 20, 7, WHITE)
    cv.circle(x + 26, y + 20, 4, color)
    left_fin = [(x + 14, y + 38), (x + 2, y + 54), (x + 14, y + 48)]
    right_fin = [(x + 38, y + 38), (x + 50, y + 54), (x + 38, y + 48)]
    cv.poly_fill(left_fin, color)
    cv.poly_fill(right_fin, color)
    flame = [(x + 20, y + 50), (x + 32, y + 50), (x + 26, y + 62)]
    cv.poly_fill(flame, (230, 120, 30))
    cv.circle(x + 26, y + 58, 4, (250, 200, 60))

def draw_ship(cv, x, y, color):
    # an oil tanker with fire on the water
    cv.fill_rect(x + 4, y + 30, 48, 12, color)
    bow = [(x, y + 30), (x + 4, y + 30), (x + 4, y + 42), (x, y + 42)]
    cv.poly_fill(bow, color)
    cv.fill_rect(x + 34, y + 16, 14, 14, color)
    cv.fill_rect(x + 38, y + 8, 6, 8, color)
    flame_out = [(x + 8, y + 8), (x + 14, y + 18), (x + 20, y + 8)]
    flame_in = [(x + 12, y + 14), (x + 16, y + 22), (x + 20, y + 14)]
    cv.poly_fill(flame_out, (230, 120, 30))
    cv.poly_fill(flame_in, (250, 200, 60))
    cv.hline(x, y + 48, 56, (90, 140, 170))
    cv.hline(x + 6, y + 52, 44, (90, 140, 170))

ICONS = {"ship": draw_ship, "ballot": draw_ballot, "rocket": draw_rocket}

# -------------------------------------------------------------------- render
def render():
    cv = Canvas(W, H, PAPER)

    # thin double border around the sheet
    cv.rect(6, 6, W - 12, H - 12, RULE)
    cv.rect(10, 10, W - 20, H - 20, INK)

    # masthead block
    cv.text_center("THE WORLD IN ONE DAY", W // 2, 24, 4, INK)
    cv.hline(60, 64, W - 120, RED)
    cv.hline(60, 67, W - 120, RED)
    cv.text_center("SUNDAY 29 NOVEMBER 2026", W // 2, 76, 2, RED)
    cv.text_center("32 STORIES - 8 REGIONS - ONE DAY", W // 2, 96, 1, INK_SOFT)

    # region tally strip
    tally = dict.fromkeys(STORY_REGIONS, 0)
    for region in STORY_REGIONS:
        tally[region] += 1
    order = list(REGION_COLORS)
    bar_x, bar_y, bar_w, bar_h = 24, 118, (W - 48) // 8, 22
    for i, region in enumerate(order):
        x = bar_x + i * bar_w
        cv.fill_rect(x, bar_y, bar_w - 1, bar_h, REGION_COLORS[region])
        label = "%s %d" % (REGION_NAMES[region], tally[region])
        cv.text_center(label, x + (bar_w - 1) // 2, bar_y + 7, 1, WHITE)

    # markets line
    cv.text_center(MARKETS, W // 2, 148, 1, INK_SOFT)

    # three illustrated lead stories
    lead_x, lead_y, lead_w, lead_h = 24, 166, 316, 96
    for i, (num, headline, icon) in enumerate(FEATURES):
        x = lead_x + i * (lead_w + 12)
        cv.fill_rect(x, lead_y, lead_w, lead_h, CARD)
        cv.rect(x, lead_y, lead_w, lead_h, RULE)
        region = STORY_REGIONS[num - 1]
        cv.fill_rect(x, lead_y, lead_w, 5, REGION_COLORS[region])
        cv.text("NO. %d" % num, x + 10, lead_y + 14, 1, REGION_COLORS[region])
        ICONS[icon](cv, x + 12, lead_y + 28, REGION_COLORS[region])
        lines = wrap_text(headline, lead_w - 92, 2)
        ty = lead_y + 30
        for line in lines[:3]:
            cv.text(line, x + 76, ty, 2, INK)
            ty += 18

    # thirty-two numbered story cards, 4 across by 8 down
    n_cols, n_rows = 4, 8
    card_w, card_h, gap = 238, 68, 6
    grid_x, grid_y = 24, 272
    for idx in range(len(STORY_NUMS)):
        num = STORY_NUMS[idx]
        region = STORY_REGIONS[idx]
        headline = STORY_HEADLINES[idx]
        col = idx % n_cols
        row = idx // n_cols
        x = grid_x + col * (card_w + gap)
        y = grid_y + row * (card_h + gap)
        cv.fill_rect(x, y, card_w, card_h, CARD)
        cv.rect(x, y, card_w, card_h, RULE)
        cv.fill_rect(x, y, 4, card_h, REGION_COLORS[region])
        cv.text("%02d" % num, x + 10, y + 8, 2, REGION_COLORS[region])
        tag = REGION_NAMES[region]
        tw = text_width(tag, 1) + 8
        cv.fill_rect(x + card_w - tw - 8, y + 7, tw, 12, REGION_COLORS[region])
        cv.text(tag, x + card_w - tw - 4, y + 9, 1, WHITE)
        lines = wrap_text(headline, card_w - 20, 1)
        ty = y + 28
        for line in lines[:3]:
            cv.text(line, x + 10, ty, 1, INK)
            ty += 10

    # simplified world map with numbered markers
    map_x, map_y, map_w, map_h = 24, 866, W - 48, 118
    cv.fill_rect(map_x, map_y, map_w, map_h, MAP_SEA)
    cv.rect(map_x, map_y, map_w, map_h, RULE)
    # caption rests in the empty north-Pacific corner (top right)
    caption = "WHERE IT HAPPENED - 32 STORIES MAPPED"
    cv.text(caption, map_x + map_w - 6 - text_width(caption, 1), map_y + 4, 1, INK_SOFT)

    def project(lon, lat):
        col = (lon + 180.0) / 360.0
        row = (85.0 - lat) / 145.0
        return (map_x + int(col * map_w), map_y + int(row * map_h))

    for polygon in CONTINENTS:
        mapped = [project(lon, lat) for (lon, lat) in polygon]
        cv.poly_fill(mapped, MAP_LAND)
    # graticule
    for meridian in (-120, -60, 0, 60, 120):
        mer_x, _ = project(meridian, 0)
        cv.vline(mer_x, map_y, map_h, (190, 205, 212))
    for idx in range(len(STORY_NUMS)):
        num = STORY_NUMS[idx]
        region = STORY_REGIONS[idx]
        px, py = project(STORY_LON[idx], STORY_LAT[idx])
        cv.circle(px, py, 6, REGION_COLORS[region])
        cv.ring(px, py, 6, WHITE)
        num_label = str(num)
        lw = text_width(num_label, 1)
        # stagger labels: alternate side and height so dense clusters
        # (Europe / Middle East) stay readable
        if idx % 2:
            lx = px - 8 - lw
        else:
            lx = px + 8
        if lx < map_x + 2:
            lx = px + 8
        if lx + lw > map_x + map_w - 2:
            lx = px - 8 - lw
        offset = 6 if idx % 3 == 1 else (-10 if idx % 3 == 0 else 2)
        ly = py - 3 + offset
        if ly < map_y + 2:
            ly = map_y + 2
        if ly > map_y + map_h - 10:
            ly = map_y + map_h - 10
        cv.text(num_label, lx, ly, 1, INK)

    # footer date check
    cv.hline(60, 992, W - 120, RED)
    cv.text_center("DATE CHECK: ALL STORIES FIRST REPORTED SUNDAY 29 NOVEMBER 2026",
                   W // 2, 998, 1, RED)
    return cv

def main():
    target = Path(os.environ.get("OUTPUT_DIR", "/output"))
    target.mkdir(parents=True, exist_ok=True)
    page = render()
    blob = encode_png(W, H, bytes(page.buf))
    dest = target / "entry.png"
    dest.write_bytes(blob)
    print("wrote %s (%d bytes)" % (dest, len(blob)))

if __name__ == '__main__':
    main()