//+------------------------------------------------------------------+
//|                                              MT5_BrokerCheck.mq5 |
//|   1-Click Pre-Flight Broker & Symbol Audit Script (MT5)          |
//|   Verifies FTMO / Exness / IC Markets specs before live launch   |
//+------------------------------------------------------------------+
#property copyright   "Stop-Grid Hedge & CrisisAlpha Research (Stage 26)"
#property version     "1.00"
#property description "1-Click Pre-Flight Audit: Checks Hedging Mode, Contract Size, Tick Value, Spread, Swap, StopsLevel & Lot Math"
#property script_show_inputs
#property strict

input double InpTestPropBal     = 100000.0; // Simulated Prop Balance for CTA Lot Check ($)
input double InpTestCtaRiskPct  = 3.0;      // Max Single-Asset CTA Risk % (e.g. 3.0% for House-Money King XAU)
input double InpTestCtaTrailAtr = 3.0;      // CTA Trail ATR Multiplier (3.0)
input double InpTestSghBaseLot  = 0.01;     // StopGridHedge Base Lot for Safety Check
input bool   InpWriteReportFile = true;     // Save report to MQL5/Files/BrokerAudit_Report.txt

string g_report = "";

void LogLine(string s)
{
   Print(s);
   g_report += s + "\r\n";
}

string FindBrokerSymbol(string &candidates[])
{
   int n = ArraySize(candidates);
   for(int i = 0; i < n; i++)
   {
      if(SymbolSelect(candidates[i], true))
         return candidates[i];
   }
   // Fallback: scan MarketWatch / all symbols containing candidate prefix
   int total = SymbolsTotal(false);
   for(int i = 0; i < n; i++)
   {
      string key = candidates[i];
      for(int j = 0; j < total; j++)
      {
         string sym = SymbolName(j, false);
         if(StringFind(sym, key) == 0)
         {
            if(SymbolSelect(sym, true)) return sym;
         }
      }
   }
   return "";
}

void AuditSymbol(string label, string &candidates[], double sgh_lot_scale, double max_spread_pts_ok)
{
   string sym = FindBrokerSymbol(candidates);
   if(sym == "")
   {
      LogLine(StringFormat("  [MISS] %-8s | Not found on this broker (add manually to MarketWatch)", label));
      return;
   }

   double cs      = SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE);
   double tv      = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
   double ts      = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE);
   double pt      = SymbolInfoDouble(sym, SYMBOL_POINT);
   int    dig     = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   double vmin    = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double vstep   = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
   double vmax    = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
   long   stops   = SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL);
   double swl     = SymbolInfoDouble(sym, SYMBOL_SWAP_LONG);
   double sws     = SymbolInfoDouble(sym, SYMBOL_SWAP_SHORT);
   double bid     = SymbolInfoDouble(sym, SYMBOL_BID);
   double ask     = SymbolInfoDouble(sym, SYMBOL_ASK);
   double sp_pts  = (pt > 0.0) ? ((ask - bid) / pt) : 0.0;

   // Compute causal D1 ATR(14)
   int h_atr = iATR(sym, PERIOD_D1, 14);
   double atr_d1 = 0.0;
   if(h_atr != INVALID_HANDLE)
   {
      double buf[1];
      if(CopyBuffer(h_atr, 0, 1, 1, buf) == 1) atr_d1 = buf[0];
      IndicatorRelease(h_atr);
   }

   double risk_per_lot_cta = (ts > 0.0 && tv > 0.0 && atr_d1 > 0.0) ? ((InpTestCtaTrailAtr * atr_d1 / ts) * tv) : 0.0;
   double cta_lot_3pct     = (risk_per_lot_cta > 0.0) ? ((InpTestPropBal * (InpTestCtaRiskPct / 100.0)) / risk_per_lot_cta) : 0.0;
   double cta_lot_hm175    = cta_lot_3pct * 1.75;

   double eq = MathMax(100.0, AccountInfoDouble(ACCOUNT_EQUITY));
   double sgh_atr_usd = (ts > 0.0 && tv > 0.0 && atr_d1 > 0.0) ? ((atr_d1 / ts) * tv * (InpTestSghBaseLot * sgh_lot_scale)) : 0.0;
   double sgh_atr_pct = (sgh_atr_usd / eq) * 100.0;

   string status = "PASS";
   string notes  = "";
   if(tv <= 0.0 || ts <= 0.0) { status = "FAIL"; notes += "ZeroTickVal "; }
   if(cta_lot_hm175 > vmax && vmax > 0.0) { status = "WARN"; notes += StringFormat("HM_Lot(%.1f)>MaxLot(%.1f) ", cta_lot_hm175, vmax); }
   if(sp_pts > max_spread_pts_ok && max_spread_pts_ok > 0.0) { if(status == "PASS") status = "WARN"; notes += StringFormat("HighSpread(%.0fpts) ", sp_pts); }
   if(stops > 100) { if(status == "PASS") status = "WARN"; notes += StringFormat("WideStopsLvl(%I64d) ", stops); }
   if(notes == "") notes = "OK";

   LogLine(StringFormat(
      "  [%4s] %-8s -> %-12s | CS=%.0f TV=%.4f TS=%.*f | Sp=%.0fpts Stops=%I64d | Vol=[%.2f..%.1f] | SwL=%.2f SwS=%.2f | D1ATR=%.*f | CTA3%%=%.2fl (HM=%.2fl) | SGH_1ATR=%.2f%%Eq | %s",
      status, label, sym, cs, tv, dig, ts, sp_pts, stops, vmin, vmax, swl, sws, dig, atr_d1,
      cta_lot_3pct, cta_lot_hm175, sgh_atr_pct, notes
   ));
}

void OnStart()
{
   g_report = "";
   LogLine("========================================================================================================");
   LogLine("  MT5 PRE-FLIGHT BROKER AUDIT REPORT (StopGridHedge_Pro v1.20 & CrisisAlpha_CTA_Overlay v2.21)");
   LogLine("========================================================================================================");

   string server   = AccountInfoString(ACCOUNT_SERVER);
   string company  = AccountInfoString(ACCOUNT_COMPANY);
   string curr     = AccountInfoString(ACCOUNT_CURRENCY);
   long   login    = AccountInfoInteger(ACCOUNT_LOGIN);
   long   lev      = AccountInfoInteger(ACCOUNT_LEVERAGE);
   long   mmode    = AccountInfoInteger(ACCOUNT_MARGIN_MODE);
   bool   trade_ok = (bool)AccountInfoInteger(ACCOUNT_TRADE_ALLOWED);
   bool   ea_ok    = (bool)AccountInfoInteger(ACCOUNT_TRADE_EXPERT);
   double bal      = AccountInfoDouble(ACCOUNT_BALANCE);
   double eq       = AccountInfoDouble(ACCOUNT_EQUITY);

   string mode_str = (mmode == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING) ? "HEDGING (OK for Both EAs)" :
                     ((mmode == ACCOUNT_MARGIN_MODE_RETAIL_NETTING) ? "NETTING (OK for CTA ONLY! BLOCK StopGridHedge!)" : "EXCHANGE");

   LogLine(StringFormat("Broker   : %s | Server: %s | Login: %I64d", company, server, login));
   LogLine(StringFormat("Account  : Currency=%s | Balance=%.2f | Equity=%.2f | Leverage=1:%I64d", curr, bal, eq, lev));
   LogLine(StringFormat("Mode     : %s", mode_str));
   LogLine(StringFormat("Switches : TradeAllowed=%s | ExpertAllowed=%s | ServerTime=%s | GMT=%s | Offset=%+d hrs",
                        trade_ok ? "YES" : "NO", ea_ok ? "YES" : "NO",
                        TimeToString(TimeCurrent(), TIME_DATE | TIME_MINUTES),
                        TimeToString(TimeGMT(), TIME_DATE | TIME_MINUTES),
                        (int)MathRound((double)(TimeCurrent() - TimeGMT()) / 3600.0)));

   if(mmode != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
      LogLine("  [CRITICAL WARN] Account is NOT Hedging mode! Do NOT run StopGridHedge_Pro on this account (CrisisAlpha CTA is OK).");
   if(lev < 30)
      LogLine(StringFormat("  [WARN] Low Leverage 1:%I64d — FTMO Swing uses 1:30 (OK for CTA), StopGridHedge needs >= 1:100!", lev));

   LogLine("--------------------------------------------------------------------------------------------------------");
   LogLine("SYMBOL AUDIT (Comparing Live Broker Specs against Stage 1-26 Audited Assumptions):");
   LogLine("--------------------------------------------------------------------------------------------------------");

   string c_xau[]   = {"XAUUSD", "XAUUSDm", "XAUUSDc", "XAUUSD.a", "GOLD", "XAUUSD.cash"};
   string c_wti[]   = {"USOIL", "USOIL.cash", "XTIUSD", "WTI", "WTIUSD", "LIGHTCMDUSD", "USOILm", "USOILc", "CL-OIL"};
   string c_brent[] = {"UKOIL", "UKOIL.cash", "XBRUSD", "BRENT", "BRENTUSD", "BRENTCMDUSD", "UKOILm", "UKOILc"};
   string c_jpy[]   = {"USDJPY", "USDJPYm", "USDJPYc", "USDJPY.a"};
   string c_gbp[]   = {"GBPUSD", "GBPUSDm", "GBPUSDc", "GBPUSD.a"};
   string c_nzd[]   = {"NZDUSD", "NZDUSDm", "NZDUSDc", "NZDUSD.a"};
   string c_eur[]   = {"EURUSD", "EURUSDm", "EURUSDc", "EURUSD.a"};

   AuditSymbol("XAUUSD", c_xau,   1.0, 120.0);
   AuditSymbol("WTI",    c_wti,   1.0, 100.0);
   AuditSymbol("BRENT",  c_brent, 1.0, 100.0);
   AuditSymbol("USDJPY", c_jpy,   3.0,  50.0);
   AuditSymbol("GBPUSD", c_gbp,   3.0,  50.0);
   AuditSymbol("NZDUSD", c_nzd,   4.0,  50.0);
   AuditSymbol("EURUSD", c_eur,   1.0,  40.0);

   LogLine("========================================================================================================");
   LogLine("CHECKLIST BEFORE PRESSING ALGO TRADING:");
   LogLine("  1) Set InpUtcOffsetHours = ServerTime - GMT shown above on EVERY EA chart.");
   LogLine("  2) Verify WTI & BRENT Contract Size (standard = 1000 barrels/lot; some brokers use 100 — EA auto-scales via TICK_VALUE!).");
   LogLine("  3) Add https://api.telegram.org to Tools -> Options -> Expert Advisors -> Allow WebRequest if using Telegram.");
   LogLine("  4) NEVER mix StopGridHedge Compounding & CrisisAlpha CTA on the same account — use separate sub-accounts!");
   LogLine("========================================================================================================");

   if(InpWriteReportFile)
   {
      int fh = FileOpen("BrokerAudit_Report.txt", FILE_WRITE | FILE_TXT | FILE_ANSI);
      if(fh != INVALID_HANDLE)
      {
         FileWriteString(fh, g_report);
         FileClose(fh);
         Print("[MT5_BrokerCheck] Saved full audit report to MQL5/Files/BrokerAudit_Report.txt");
      }
   }
   Alert(StringFormat("MT5 Broker Audit Complete (%s | Lev 1:%I64d | Offset %+dh) — See Experts tab & MQL5/Files/BrokerAudit_Report.txt",
                      server, lev, (int)MathRound((double)(TimeCurrent() - TimeGMT()) / 3600.0)));
}
//+------------------------------------------------------------------+
