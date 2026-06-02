#!/usr/bin/env python3
# Copyright (C) 2025  <Your Name>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License version 3 as
# published by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
# -----------------------------------------------------------------------------
# Scrapes RabbitEars market data and generates either:
# ATSC Pilot Frequency Export Tool
#   - CHIRP-compatible CSV
#   - MCP-F6 (Kenwood TH-F6A) memory file
#


import curses
import csv
import requests
from bs4 import BeautifulSoup

TVQ_URL = "https://www.rabbitears.info/tvq.php"
MARKET_URL = (
    "https://www.rabbitears.info/market.php?request=print_market&mktid={mktid}"
)

# -----------------------------------------------------------------------------
# ATSC pilot frequency lookup
# -----------------------------------------------------------------------------

# Lower edge of each VHF TV channel (MHz)
LOWER_EDGE = {
    2: 54, 3: 60, 4: 66, 5: 76, 6: 82,
    7: 174, 8: 180, 9: 186, 10: 192,
    11: 198, 12: 204, 13: 210,
}

def pilot_frequency(rf_raw):
    """
    Convert an RF channel number into the ATSC pilot frequency (MHz).
    Returns None for invalid or unknown channels.
    """
    try:
        rf = int(float(str(rf_raw).strip()))
    except ValueError:
        return None

    if rf in LOWER_EDGE:
        lower = LOWER_EDGE[rf]
    elif 14 <= rf <= 36:
        lower = 470 + 6 * (rf - 14)
    else:
        return None

    return lower + 0.309


# -----------------------------------------------------------------------------
# TH-F6A step rounding
# -----------------------------------------------------------------------------

def round_to_valid_step(freq_mhz):
    """
    The TH-F6A supports 5 kHz and 12.5 kHz steps.
    Pick whichever is closer to the actual pilot frequency.
    """
    f5 = round(freq_mhz / 0.005) * 0.005
    f125 = round(freq_mhz / 0.0125) * 0.0125
    return f5 if abs(freq_mhz - f5) <= abs(freq_mhz - f125) else f125


# -----------------------------------------------------------------------------
# RabbitEars market scraping
# -----------------------------------------------------------------------------

def fetch_markets():
    """Retrieve the list of markets from RabbitEars."""
    html = requests.get(TVQ_URL).text
    soup = BeautifulSoup(html, "html.parser")

    markets = []
    for opt in soup.select("select[name=mktid] option"):
        value = opt.get("value", "").strip()
        label = opt.text.strip()
        if value:
            markets.append((value, label))
    return markets


def fetch_market_table(mktid):
    """Download the market table for a given market ID."""
    url = MARKET_URL.format(mktid=mktid)
    html = requests.get(url).text
    soup = BeautifulSoup(html, "html.parser")
    return soup.find("table")


def parse_market_table(table):
    """
    Parse the RabbitEars market table into a list of subchannel entries.
    Each entry includes RF channel, callsign, network, and city.
    """
    rows = []
    current_station = None
    current_city = None

    for tr in table.find_all("tr"):
        cells = tr.find_all("td")
        if not cells:
            continue

        # Station header row
        if len(cells) == 2 and cells[1].has_attr("colspan"):
            current_station = cells[0].get_text(strip=True)
            current_city = cells[1].get_text(strip=True)
            continue

        # Skip header rows
        if "Display" in cells[0].get_text():
            continue

        # Subchannel row
        if len(cells) == 7:
            display = cells[0].get_text(strip=True)
            rf_raw = cells[1].get_text(strip=True)
            network = cells[3].get_text(strip=True)

            # Extract subchannel number
            sub_raw = display.split("-")[1] if "-" in display else "999"

            try:
                rf = int(float(rf_raw))
            except ValueError:
                rf = 9999

            try:
                sub = int(sub_raw)
            except ValueError:
                sub = 9999

            rows.append({
                "display": display,
                "rf": rf,
                "sub": sub,
                "callsign": current_station,
                "network": network,
                "city": current_city,
            })

    rows.sort(key=lambda r: (r["rf"], r["sub"]))
    return rows


# -----------------------------------------------------------------------------
# CHIRP CSV export
# -----------------------------------------------------------------------------

def export_chirp_csv(rows, out_path):
    """
    Write a CHIRP-compatible CSV file.
    Only the lowest subchannel per RF channel is used.
    """
    per_rf = {}
    for r in rows:
        if r["rf"] == 9999:
            continue
        if r["rf"] not in per_rf or r["sub"] < per_rf[r["rf"]]["sub"]:
            per_rf[r["rf"]] = r

    unique_rows = [per_rf[rf] for rf in sorted(per_rf.keys())]

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "Location", "Name", "Frequency", "Duplex", "Offset",
            "Tone", "rToneFreq", "cToneFreq", "DtcsCode",
            "DtcsPolarity", "Mode", "TStep", "Skip", "Comment",
        ])

        loc = 1
        for r in unique_rows:
            pilot = pilot_frequency(r["rf"])
            if pilot is None:
                continue

            rounded = round_to_valid_step(pilot)

            w.writerow([
                loc,
                r["callsign"],
                f"{rounded:.6f}",
                "off",
                "0.000000",
                "",
                "88.5",
                "88.5",
                "023",
                "NN",
                "WFM",
                "5.00",
                "",
                r["network"],
            ])
            loc += 1


# -----------------------------------------------------------------------------
# MCP-F6 export (Kenwood TH-F6A)
# -----------------------------------------------------------------------------

def export_mcpf6(rows, out_path):
    """
    Write an MCP-F6 memory file.
    Frequencies are written in Hz, padded to 11 digits.
    """
    per_rf = {}
    for r in rows:
        if r["rf"] == 9999:
            continue
        if r["rf"] not in per_rf or r["sub"] < per_rf[r["rf"]]["sub"]:
            per_rf[r["rf"]] = r

    unique_rows = [per_rf[rf] for rf in sorted(per_rf.keys())]

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("__MEMORY DATA__\n")

        idx = 0
        for r in unique_rows:
            pilot = pilot_frequency(r["rf"])
            if pilot is None:
                continue

            rounded = round_to_valid_step(pilot)
            freq_hz = int(rounded * 1_000_000)

            line = (
                f"{idx:03d}\t"
                f"{freq_hz:011d}\t"
                "0\t0\t0\t0\t0\t0\t"
                "08\t08\t000\t000000000\t0\t0\t\t\t\t"
                f"{r['callsign']}"
            )

            f.write(line + "\n")
            idx += 1


# -----------------------------------------------------------------------------
# Generic curses menu
# -----------------------------------------------------------------------------

def curses_menu(stdscr, items, title="Select"):
    """
    Simple scrollable menu with search filtering.
    Items must be a list of (key, label).
    """
    curses.curs_set(1)
    stdscr.nodelay(False)
    stdscr.keypad(True)

    search = ""
    pos = 0
    top = 0

    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()

        stdscr.addstr(0, 0, f"{title}: {search[: w - 10]}")
        stdscr.addstr(1, 0, "-" * (w - 1))

        visible_height = h - 3
        filtered = [m for m in items if search.lower() in m[1].lower()]

        if pos >= len(filtered):
            pos = max(0, len(filtered) - 1)

        if pos < top:
            top = pos
        elif pos >= top + visible_height:
            top = pos - visible_height + 1

        for idx in range(top, min(top + visible_height, len(filtered))):
            key, label = filtered[idx]
            safe_label = label[: w - 4]
            y = 2 + (idx - top)

            if idx == pos:
                stdscr.addstr(y, 2, "> " + safe_label, curses.A_REVERSE)
            else:
                stdscr.addstr(y, 2, "  " + safe_label)

        key = stdscr.getch()

        if key in (27, ord("q"), ord("Q")):
            return None

        if key in (10, 13):
            return filtered[pos] if filtered else None

        if key in (curses.KEY_BACKSPACE, 127, 8):
            search = search[:-1]
            pos = 0
            top = 0
            continue

        if 32 <= key <= 126:
            search += chr(key)
            pos = 0
            top = 0
            continue

        if key == curses.KEY_UP and pos > 0:
            pos -= 1
        elif key == curses.KEY_DOWN and pos < len(filtered) - 1:
            pos += 1
        elif key == curses.KEY_PPAGE:
            pos = max(0, pos - visible_height)
        elif key == curses.KEY_NPAGE:
            pos = min(len(filtered) - 1, pos + visible_height)


# -----------------------------------------------------------------------------
# Main program
# -----------------------------------------------------------------------------

def main():
    markets = fetch_markets()
    selected = curses.wrapper(curses_menu, markets, "Select Market")

    if not selected:
        print("No selection made.")
        return

    mktid, label = selected
    print(f"Selected market: {label} (ID {mktid})")

    table = fetch_market_table(mktid)
    rows = parse_market_table(table)

    # Output format selection
    formats = [
        ("chirp", "CHIRP CSV"),
        ("mcpf6", "MCP-F6 (TH-F6A)"),
    ]

    selected_format = curses.wrapper(curses_menu, formats, "Select Output Format")
    if not selected_format:
        print("No format selected.")
        return

    fmt_key, fmt_label = selected_format

    safe_label = "".join(
        c for c in label if c.isalnum() or c in (" ", "_", "-")
    ).strip().replace(" ", "_")

    if fmt_key == "chirp":
        out_path = f"chirp_{mktid}_{safe_label}.csv"
        export_chirp_csv(rows, out_path)
    else:
        out_path = f"mcpf6_{mktid}_{safe_label}.txt"
        export_mcpf6(rows, out_path)

    print(f"Exported: {out_path}")


if __name__ == "__main__":
    main()
