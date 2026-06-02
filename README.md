# ATSC Pilot Frequency Export Tool

This utility pulls over‑the‑air TV station data from RabbitEars.info and converts
each RF channel into its corresponding ATSC 1.0 pilot frequency. The results can be
exported in two formats:

- **CHIRP CSV** – suitable for import into CHIRP for scanners and handheld radios  
- **MCP‑F6** – memory file format used by the Kenwood TH‑F6A via MCP‑F6

The program includes a simple curses‑based interface for selecting a TV market
and choosing the output format.

---

## Features

- Scrapes market and station data directly from RabbitEars.info  
- Computes ATSC pilot frequencies for all valid RF channels  
- Rounds frequencies to the nearest valid TH‑F6A tuning step  
- Exports:
  - CHIRP‑compatible CSV  
  - MCP‑F6 memory file (TH‑F6A)  
- Terminal UI with search filtering  
- GPLv3‑licensed

---

## Requirements

- Python 3.8 or newer
- `requests`
- `beautifulsoup4`
- A terminal that supports curses
