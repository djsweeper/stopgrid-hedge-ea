#!/usr/bin/env python3
"""
StopGridHedge Pro & CrisisAlpha CTA — Live Broker & Account Health Monitor
==========================================================================
Compares your live/demo MT5 Account History export (CSV or HTML Statement)
against our verified 10-year True M1 Backtest & 10,000-Path Bootstrap Envelopes.

Detects:
  1. Abnormal Broker Slippage / Commission / Swap Drag
  2. Live Equity & Drawdown vs Backtest 95% Confidence Band (GREEN / YELLOW / RED)
  3. Exact Quarterly Profit Vault 30% Withdrawal Amount Due

Usage:
  python3 live_audit_monitor.py --csv mt5_deals.csv --profile 6eng_comp1x --start-bal 10000
  python3 live_audit_monitor.py --html ReportHistory-12345.html --profile cent_xau_c2 --start-bal 100
  python3 live_audit_monitor.py --demo
"""

import argparse
import csv
import datetime
import html.parser
import math
import os
import re
import sys

# Verified 10-Year Backtest & 10,000-Path Bootstrap Benchmarks (Stages 15-18)
BENCHMARKS = {
    "8eng_static1x": {
        "name": "8-Eng SUPER (Static 1x)",
        "exp_cagr_pct": 16.24,
        "exp_m1_dd_pct": 21.3,
        "boot_1y_p05_mult": 0.8915,
        "boot_1y_p50_mult": 1.1184,
        "boot_1y_p95_mult": 1.4733,
        "boot_1y_p95_dd": 21.2,
        "exp_comm_per_lot": 7.0,
    },
    "6eng_comp1x": {
        "name": "6-Eng (Comp 1.0x)",
        "exp_cagr_pct": 26.01,
        "exp_m1_dd_pct": 36.5,
        "boot_1y_p05_mult": 0.8515,
        "boot_1y_p50_mult": 1.1908,
        "boot_1y_p95_mult": 1.7471,
        "boot_1y_p95_dd": 30.7,
        "exp_comm_per_lot": 7.0,
    },
    "6eng_comp15x": {
        "name": "6-Eng (Comp 1.5x)",
        "exp_cagr_pct": 40.66,
        "exp_m1_dd_pct": 45.0,
        "boot_1y_p05_mult": 0.7807,
        "boot_1y_p50_mult": 1.2936,
        "boot_1y_p95_mult": 2.3685,
        "boot_1y_p95_dd": 41.0,
        "exp_comm_per_lot": 7.0,
    },
    "xau_dual_c2": {
        "name": "XAU Dual Champ #1 (Comp 2.0x)",
        "exp_cagr_pct": 24.61,
        "exp_m1_dd_pct": 44.2,
        "boot_1y_p05_mult": 0.8441,
        "boot_1y_p50_mult": 1.1724,
        "boot_1y_p95_mult": 1.7822,
        "boot_1y_p95_dd": 32.9,
        "exp_comm_per_lot": 7.0,
    },
    "cent_xau_c2": {
        "name": "Cent $100: XAUc Dual (Comp 2.0x, Sp=2x)",
        "exp_cagr_pct": 24.10,
        "exp_m1_dd_pct": 42.9,
        "boot_1y_p05_mult": 0.8400,
        "boot_1y_p50_mult": 1.1700,
        "boot_1y_p95_mult": 1.7600,
        "boot_1y_p95_dd": 33.0,
        "exp_comm_per_lot": 0.0,
    },
    "ftmo_comm3_cta": {
        "name": "FTMO $100k: Comm-3 CTA-20D (1.5% Risk)",
        "exp_cagr_pct": 14.50,
        "exp_m1_dd_pct": 9.5,
        "boot_1y_p05_mult": 0.9250,
        "boot_1y_p50_mult": 1.1200,
        "boot_1y_p95_mult": 1.3200,
        "boot_1y_p95_dd": 9.5,
        "exp_comm_per_lot": 7.0,
    },
}


class SimpleTableParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self._in_tr = False
        self._in_cell = False
        self._cur_row = []
        self._cur_cell = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t == "tr":
            self._in_tr = True
            self._cur_row = []
        elif t in ("td", "th") and self._in_tr:
            self._in_cell = True
            self._cur_cell = []

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("td", "th") and self._in_cell:
            self._cur_row.append("".join(self._cur_cell).strip())
            self._in_cell = False
        elif t == "tr" and self._in_tr:
            if self._cur_row:
                self.rows.append(self._cur_row)
            self._in_tr = False

    def handle_data(self, data):
        if self._in_cell:
            self._cur_cell.append(data)


def parse_float(s):
    if s is None:
        return 0.0
    s = re.sub(r"[\s,$]", "", str(s)).replace("\xa0", "")
    if not s or s == "-":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_dt(s):
    s = str(s).strip()
    for fmt in ("%Y.%m.%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y.%m.%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def load_deals_csv(path):
    deals = []
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        sample = f.read(2048)
        f.seek(0)
        delim = "\t" if sample.count("\t") > sample.count(",") else (";" if sample.count(";") > sample.count(",") else ",")
        reader = csv.DictReader(f, delimiter=delim)
        for row in reader:
            low = {k.strip().lower(): v for k, v in row.items() if k}
            typ = (low.get("type") or low.get("direction") or "").lower()
            if "balance" in typ or "credit" in typ:
                continue
            dt = parse_dt(low.get("time") or low.get("date") or "")
            vol = parse_float(low.get("volume") or low.get("lots") or "0")
            comm = parse_float(low.get("commission") or "0")
            swap = parse_float(low.get("swap") or "0")
            prof = parse_float(low.get("profit") or "0")
            req_px = parse_float(low.get("order_price") or low.get("requested_price") or "0")
            fill_px = parse_float(low.get("price") or low.get("fill_price") or "0")
            if vol > 0 or abs(prof) > 0:
                deals.append(dict(dt=dt, symbol=low.get("symbol", ""), vol=vol, comm=comm, swap=swap, profit=prof, req_px=req_px, fill_px=fill_px))
    return deals


def load_deals_html(path):
    raw = None
    for enc in ("utf-16", "utf-8-sig", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as f:
                raw = f.read()
            break
        except UnicodeError:
            continue
    if raw is None:
        raise RuntimeError(f"Unable to decode HTML file {path}")
    parser = SimpleTableParser()
    parser.feed(raw)
    deals = []
    in_deals = False
    header_idx = {}
    for row in parser.rows:
        joined = " ".join(row).lower()
        if "deals" in joined and len(row) <= 3:
            in_deals = True
            header_idx = {}
            continue
        if in_deals and not header_idx and ("profit" in joined and ("volume" in joined or "symbol" in joined)):
            header_idx = {c.strip().lower(): idx for idx, c in enumerate(row)}
            continue
        if in_deals and header_idx:
            if len(row) < 6:
                if "orders" in joined or "positions" in joined or "summary" in joined:
                    break
                continue
            typ = row[header_idx.get("type", 3)].lower() if header_idx.get("type", 3) < len(row) else ""
            if "balance" in typ or "credit" in typ:
                continue
            dt = parse_dt(row[header_idx.get("time", 0)])
            vol = parse_float(row[header_idx.get("volume", 5)]) if header_idx.get("volume", 5) < len(row) else 0.0
            comm = parse_float(row[header_idx.get("commission", 8)]) if header_idx.get("commission", 8) < len(row) else 0.0
            swap = parse_float(row[header_idx.get("swap", 9)]) if header_idx.get("swap", 9) < len(row) else 0.0
            prof = parse_float(row[header_idx.get("profit", 10)]) if header_idx.get("profit", 10) < len(row) else 0.0
            sym = row[header_idx.get("symbol", 2)] if header_idx.get("symbol", 2) < len(row) else ""
            if vol > 0 or abs(prof) > 0:
                deals.append(dict(dt=dt, symbol=sym, vol=vol, comm=comm, swap=swap, profit=prof, req_px=0.0, fill_px=0.0))
    return deals


def make_demo_deals():
    base = datetime.datetime(2026, 1, 5, 9, 0, 0)
    samples = [
        (0, "XAUUSD", 0.02, -0.14, -0.35, 62.40, 2650.00, 2650.22),
        (4, "XAUUSD", 0.04, -0.28, -0.80, -34.10, 2665.00, 2665.28),
        (5, "XAUUSD", 0.08, -0.56, -0.95, 118.50, 2680.00, 2680.18),
        (11, "USDJPY", 0.03, -0.21, -0.10, 48.20, 154.20, 154.22),
        (18, "LIGHTCMDUSD", 0.01, -0.07, -0.25, 84.00, 72.40, 72.44),
        (25, "XAUUSD", 0.02, -0.14, -0.20, 71.30, 2710.00, 2710.25),
        (36, "BRENTCMDUSD", 0.01, -0.07, -0.30, 66.80, 76.10, 76.15),
        (48, "XAUUSD", 0.04, -0.28, -0.60, 142.00, 2745.00, 2745.20),
        (65, "USDJPY", 0.03, -0.21, -0.15, 55.40, 152.80, 152.81),
        (88, "XAUUSD", 0.02, -0.14, -0.22, 92.60, 2790.00, 2790.19),
    ]
    return [
        dict(dt=base + datetime.timedelta(days=d), symbol=s, vol=v, comm=c, swap=sw, profit=p, req_px=rq, fill_px=fl)
        for d, s, v, c, sw, p, rq, fl in samples
    ]


def audit_live(deals, profile_key, start_bal, vault_skim_pct=30.0):
    bm = BENCHMARKS[profile_key]
    if not deals:
        print("ERROR: No trading deals found in file.")
        return 1

    bal = start_bal
    peak = start_bal
    max_dd_pct = 0.0
    tot_vol = 0.0
    tot_comm = 0.0
    tot_swap = 0.0
    gross_win = 0.0
    gross_loss = 0.0
    n_win = 0
    slips = []

    dts = [d["dt"] for d in deals if d["dt"] is not None]
    days_elapsed = max(1, (max(dts) - min(dts)).days) if len(dts) >= 2 else 30

    for d in deals:
        net = d["profit"] + d["comm"] + d["swap"]
        bal += net
        tot_vol += d["vol"]
        tot_comm += d["comm"]
        tot_swap += d["swap"]
        if net > 0:
            gross_win += net
            n_win += 1
        elif net < 0:
            gross_loss += (-net)
        if bal > peak:
            peak = bal
        if peak > 0:
            max_dd_pct = max(max_dd_pct, (peak - bal) / peak * 100.0)
        if d["req_px"] > 0 and d["fill_px"] > 0:
            slips.append(abs(d["fill_px"] - d["req_px"]))

    ret_pct = (bal / start_bal - 1.0) * 100.0
    pf = gross_win / gross_loss if gross_loss > 1e-9 else float("inf")
    realized_comm_per_lot = abs(tot_comm) / max(1e-6, tot_vol)
    frac_yr = max(0.05, days_elapsed / 365.25)

    # Time-scaled 95% confidence bounds (square-root time scaling for drawdown/dispersion)
    scale_t = math.sqrt(min(1.0, frac_yr))
    p05_floor = start_bal * (1.0 - (1.0 - bm["boot_1y_p05_mult"]) * scale_t)
    p50_exp = start_bal * ((bm["boot_1y_p50_mult"]) ** frac_yr)
    max_dd_warn = bm["boot_1y_p95_dd"] * scale_t

    status = "GREEN (NORMAL — INSIDE 95% BACKTEST ENVELOPE)"
    warnings = []
    if bal < p05_floor or max_dd_pct > bm["exp_m1_dd_pct"]:
        status = "RED (OUTSIDE 95% BACKTEST ENVELOPE — INSPECT BROKER/SETTINGS!)"
        warnings.append(f"Live equity (${bal:,.2f}) or DD ({max_dd_pct:.1f}%) breached 95% historical floor (${p05_floor:,.2f} / {bm['exp_m1_dd_pct']:.1f}%).")
    elif max_dd_pct > max_dd_warn:
        status = "YELLOW (ELEVATED DRAWDOWN — WATCH BROKER EXECUTION)"
        warnings.append(f"Realized DD ({max_dd_pct:.1f}%) exceeded time-scaled 95th pct ({max_dd_warn:.1f}%).")

    if bm["exp_comm_per_lot"] > 0 and realized_comm_per_lot > bm["exp_comm_per_lot"] * 1.4:
        warnings.append(f"Commission drag ${realized_comm_per_lot:.2f}/lot is >40% higher than modeled ${bm['exp_comm_per_lot']:.2f}/lot!")
    if bm["exp_comm_per_lot"] == 0 and abs(tot_comm) > 0.01:
        warnings.append(f"Cent/Spread-only profile charged unexpected commission (${abs(tot_comm):.2f})!")

    vault_due = max(0.0, (bal - start_bal) * (vault_skim_pct / 100.0))

    print("=" * 84)
    print(f"LIVE ACCOUNT HEALTH AUDIT — Profile: {bm['name']}")
    print("=" * 84)
    print(f"  Overall Status       : {status}")
    print(f"  Period Analyzed      : {days_elapsed} days ({len(deals)} deals, {tot_vol:.2f} lots)")
    print(f"  Start -> Current Bal : ${start_bal:,.2f} -> ${bal:,.2f} ({ret_pct:+.2f}%)")
    print(f"  Expected Median Path : ${p50_exp:,.2f} | 5th-Pct Floor: ${p05_floor:,.2f}")
    print(f"  Realized Max DD      : -{max_dd_pct:.2f}% (Backtest 10Y MaxDD: -{bm['exp_m1_dd_pct']:.1f}%)")
    print(f"  Win Rate / PF        : {100.0*n_win/len(deals):.1f}% | PF = {pf:.2f}")
    print(f"  Total Comm / Swap    : Comm ${tot_comm:+.2f} (${realized_comm_per_lot:.2f}/lot) | Swap ${tot_swap:+.2f}")
    if slips:
        print(f"  Avg Fill Slippage    : {sum(slips)/len(slips):.4f} price units ({len(slips)} audited fills)")
    print(f"  Quarterly Vault ({vault_skim_pct:.0f}%): Withdraw ${vault_due:,.2f} to Bank at 90-day mark (New HWM: ${bal - vault_due:,.2f})")
    if warnings:
        print("\n  [ALERTS]")
        for w in warnings:
            print(f"   ! {w}")
    print("=" * 84)
    return 0


def main():
    ap = argparse.ArgumentParser(description="Audit live MT5 account history against StopGridHedge / CrisisAlpha backtests.")
    ap.add_argument("--csv", help="Path to MT5 exported deals CSV")
    ap.add_argument("--html", help="Path to MT5 HTML Statement (ReportHistory-*.html)")
    ap.add_argument("--profile", default="6eng_comp1x", choices=list(BENCHMARKS.keys()), help="Backtest benchmark profile")
    ap.add_argument("--start-bal", type=float, default=10000.0, help="Initial starting balance")
    ap.add_argument("--vault-pct", type=float, default=30.0, help="Quarterly profit vault skim %%")
    ap.add_argument("--demo", action="store_true", help="Run built-in synthetic 90-day live audit demo")
    args = ap.parse_args()

    if args.demo:
        deals = make_demo_deals()
    elif args.csv:
        deals = load_deals_csv(args.csv)
    elif args.html:
        deals = load_deals_html(args.html)
    else:
        ap.print_help()
        return 1
    return audit_live(deals, args.profile, args.start_bal, args.vault_pct)


if __name__ == "__main__":
    sys.exit(main())
