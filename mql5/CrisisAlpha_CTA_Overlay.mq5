//+------------------------------------------------------------------+
//|                                     CrisisAlpha_CTA_Overlay.mq5  |
//|   Prop-Firm Native Turtle 55D + Pyramid + House-Money EA v2.21   |
//|   ZERO Martingale | Hard SL Every Trade | Auto-Target Lock FTMO  |
//+------------------------------------------------------------------+
#property copyright   "Stop-Grid Hedge & Prop-Native Research (Stages 16-26)"
#property version     "2.21"
#property description "100% Prop-Legal Zero-Martingale CTA EA (FTMO / FundedNext / The5ers) & StopGridHedge Overlay"
#property description "v2.21: Stage 26 Audited House-Money + Optional Dual-Speed 55D->30D + CSV Trade Parity Logger"
#property strict

#include <Trade/Trade.mqh>

//+------------------------------------------------------------------+
//| Enumerations (0..4 preserved for 100% .set backward compatibility)|
//+------------------------------------------------------------------+
enum ENUM_CTA_PRESET
{
   PRESET_FTMO_KING_20D     = 0, // [Legacy 20D] Comm-3 20D (1.5% Risk, 3.0 ATR) — Stage 18 Baseline
   PRESET_FTMO_ZEROFAIL_20D = 1, // [Zero-Fail] Core-4 20D (1.0% Risk, 3.0 ATR) — XAU+WTI+BRENT+JPY
   PRESET_FTMO_FAST_MULTI   = 2, // [Fast 3-in-1] Comm-3 Multi-CTA (5D+10D+20D) — Ph1 ~77d, Ph2 ~27d
   PRESET_SGH_OVERLAY       = 3, // [Live Overlay] Companion for StopGridHedge (Uses Custom Don/Risk, Guards OFF)
   PRESET_CUSTOM            = 4, // [Custom] Manual Single-Engine + Optional Pyramiding & House-Money
   PRESET_FTMO_TURTLE_55D   = 5, // [Turtle 55D] Comm-3 Turtle 55D (1.5% Risk, 3.0 ATR, NoPyr) — Sh 1.02, 99.1% Funded
   PRESET_FTMO_PYR_BALANCED = 6, // [Pyr Balanced] Comm-3 40D (1.2% + Pyr3 Step 1.5 ATR, 0.5x) — Ph1 77.3%, EvPass 93.2%
   PRESET_FTMO_PYR_SPEED    = 7  // [Pyr Speed] Comm-3 40D (1.5% + Pyr2 Step 2.0 ATR, 1.0x) — Ph1 110d, Ph2 43d
};

//+------------------------------------------------------------------+
//| Input Parameters                                                 |
//+------------------------------------------------------------------+
input group "=== 1. Preset & Identity ==="
input ENUM_CTA_PRESET InpPreset             = PRESET_FTMO_TURTLE_55D; // Strategy Preset
input long            InpMagicBase          = 160001;                 // Base Magic (Multi uses +0, +10, +20)
input string          InpCommentPrefix      = "CTA_v22";              // Order Comment Prefix

input group "=== 2. Prop Firm Challenge Rules (FTMO / FundedNext) ==="
input double          InpChallengeStartBal  = 0.0;                    // Initial Challenge Balance (0 = Auto-detect on first run)
input double          InpPropTargetPct      = 10.1;                   // Auto-Target Lock & Flatten % (10.1=Ph1, 5.1=Ph2, 0=OFF/Funded/Live)
input double          InpDailyNewTradeCap   = 2.5;                    // Layer-1 Soft Guard: Pause NEW trades/pyramids if Daily DD >= X% (0=Off)
input double          InpDailyHardFlatten   = 4.0;                    // Layer-2 Hard Guard: Emergency Close ALL if Daily DD >= X% (0=Off)
input double          InpTotalHardFlatten   = 8.5;                    // Layer-2 Hard Guard: Emergency Close ALL if Total DD >= X% (0=Off)
input bool            InpCloseAllOnTarget   = true;                   // Close ALL Account Positions (any symbol) when Target Hit
input bool            InpResetChallengeGV   = false;                  // Set TRUE once when starting Phase 2, then back to FALSE

input group "=== 3. Execution, Weekend & Breakeven Guards ==="
input int             InpUtcOffsetHours     = 0;                      // Broker Server Time minus UTC (0 if UTC)
input int             InpSessionStartH      = 1;                      // Allowed New-Entry Start Hour (UTC)
input int             InpSessionEndH        = 20;                     // Allowed New-Entry End Hour (UTC)
input int             InpCloseFriHourUTC    = -1;                     // Friday Close Hour UTC (-1=FTMO Swing Hold Wknd, 20=FTMO Standard)
input double          InpMaxSpreadPts       = 150.0;                  // Max Spread in Points to Enter (0=Off)
input double          InpBreakevenR         = 0.0;                    // Optional Breakeven Stop at +X*R (0=OFF [Default], 1.5 or 2.0)
input double          InpMaxLot             = 25.00;                  // Hard Max Single Position Lot (matches C++ backtest 25.0)
input int             InpSlippagePts        = 30;                     // Max Deviation (Points)

input group "=== 4. Custom / Overlay & Anti-Martingale Pyramiding ==="
input double          InpCustomRiskPct      = 1.00;                   // Risk % per Unit 1 (Used by CUSTOM or SGH_OVERLAY)
input int             InpCustomDonDays      = 55;                     // Entry Breakout Channel in Completed D1 Bars (e.g. 20, 40, 55)
input double          InpCustomTrailAtr     = 3.0;                    // Initial & Trailing Stop Distance in D1 ATR(14)
input int             InpCustomPyrMaxUnits  = 1;                      // Max Pyramid Units for CUSTOM/OVERLAY (1=Off, 2 or 3=Pyramid)
input double          InpCustomPyrStepAtr   = 1.5;                    // Add Next Pyramid Unit every +X * D1 ATR in profit
input double          InpCustomPyrScale     = 0.50;                   // Size Multiplier for Pyramid Units (e.g. 0.50 or 1.00)
input bool            InpCompoundRisk       = false;                  // FALSE = Fixed Start Bal (Prop), TRUE = min(Bal,Eq) (Live Overlay)

input group "=== 4B. House-Money Optimal Control (Stages 25-26 — Challenge ONLY!) ==="
input double          InpHmUpPct            = 0.0;                    // Boost risk when Profit >= +X% (0=Off, 3.0=Ph1, 1.5=Ph2 — Keep 0 on Funded!)
input double          InpHmUpMult           = 1.75;                   // House-Money Risk Multiplier (e.g. 1.75x)
input double          InpHmDnPct            = 0.0;                    // Defensive risk cut when DD >= X% (0=Off, 1.5 or 2.0=Recommended)
input double          InpHmDnMult           = 0.50;                   // Defensive Risk Multiplier (0.40x or 0.50x)
input int             InpHmDonDays          = 0;                      // Stage 26 Dual-Speed Donchian when HM Boost active (0=Same, 30=55D->30D)

input group "=== 5. Telegram Bot Alerts (Add https://api.telegram.org to MT5 WebRequest) ==="
input bool            InpEnableTelegram     = false;                  // Enable Telegram Alerts
input string          InpTelegramToken      = "";                     // Telegram Bot Token
input string          InpTelegramChatId     = "";                     // Telegram Chat ID

input group "=== 6. Display & Diagnostics ==="
input bool            InpShowDashboard      = true;                   // Show FTMO Progress HUD Panel
input bool            InpVerboseLogs        = true;                   // Print Trade & Guard Logs
input bool            InpLogTradesCsv       = false;                  // Export Trade-Level CSV to MQL5/Files/CTA_TradeLog_*.csv for Parity Audit

//+------------------------------------------------------------------+
//| Structures                                                       |
//+------------------------------------------------------------------+
struct HorizonCfg
{
   bool   enabled;
   long   magic;
   string tag;
   int    don_days;
   double risk_pct;
   double trail_atr;
   int    pyr_max;
   double pyr_step_atr;
   double pyr_scale;
   int    last_exit_day;
};

//+------------------------------------------------------------------+
//| Globals                                                          |
//+------------------------------------------------------------------+
CTrade     g_trade;
HorizonCfg g_hz[3];
int        g_hAtrD1   = INVALID_HANDLE;
double     g_volMin   = 0.01, g_volMax = 100.0, g_volStep = 0.01, g_point = 0.01;
int        g_digits   = 2;

double     g_startBal       = 0.0;
double     g_dayStartEq     = 0.0;
int        g_curUtcDay      = -1;
bool       g_dailySoftPause = false;
bool       g_dailyHardLock  = false;
bool       g_propPassedLock = false;
bool       g_totalHardLock  = false;
int        g_tradingDaysCnt = 0;
int        g_lastTradedDay  = -1;

//+------------------------------------------------------------------+
//| Utilities & Persistence                                          |
//+------------------------------------------------------------------+
double NormLot(double lot)
{
   if(g_volStep <= 0.0) return g_volMin;
   double steps = MathFloor(lot / g_volStep + 0.5);
   double out   = MathMax(g_volMin, MathMin(MathMin(g_volMax, InpMaxLot), steps * g_volStep));
   int vdig = (g_volStep >= 1.0 ? 0 : (g_volStep >= 0.1 ? 1 : 2));
   return NormalizeDouble(out, vdig);
}

double MoneyForMove(double move, double lot)
{
   double tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tv <= 0.0 || ts <= 0.0) return 0.0;
   return (move / ts) * tv * lot;
}

void GetUtcInfo(int &utc_h, int &utc_dow, int &utc_day)
{
   datetime utc_now = TimeCurrent() - (InpUtcOffsetHours * 3600);
   MqlDateTime dt;
   TimeToStruct(utc_now, dt);
   utc_h   = dt.hour;
   utc_dow = dt.day_of_week; // 0=Sun .. 5=Fri, 6=Sat
   utc_day = (int)(utc_now / 86400);
}

bool GetCompletedD1Channel(int days, double &hi_out, double &lo_out)
{
   if(days <= 0) return false;
   int hi_i = iHighest(_Symbol, PERIOD_D1, MODE_HIGH, days, 1); // shift=1 -> 100% causal!
   int lo_i = iLowest(_Symbol, PERIOD_D1, MODE_LOW, days, 1);
   if(hi_i < 1 || lo_i < 1) return false;
   hi_out = iHigh(_Symbol, PERIOD_D1, hi_i);
   lo_out = iLow(_Symbol, PERIOD_D1, lo_i);
   return (hi_out > lo_out && lo_out > 0.0);
}

string PropGvKey(string field)
{
   return StringFormat("CTA_PROP_%I64d_%s", AccountInfoInteger(ACCOUNT_LOGIN), field);
}

string HzGvKey(int h, string field)
{
   return StringFormat("CTA_HZ_%s_%I64d_%s", _Symbol, g_hz[h].magic, field);
}

string UrlEncode(string s)
{
   StringReplace(s, "%", "%25");
   StringReplace(s, " ", "%20");
   StringReplace(s, "\n", "%0A");
   StringReplace(s, "+", "%2B");
   StringReplace(s, "#", "%23");
   StringReplace(s, "&", "%26");
   return s;
}

void SendTelegram(string msg)
{
   if(!InpEnableTelegram || StringLen(InpTelegramToken) < 10 || StringLen(InpTelegramChatId) < 2)
      return;
   string url = "https://api.telegram.org/bot" + InpTelegramToken + "/sendMessage";
   string body = "chat_id=" + InpTelegramChatId + "&text=" + UrlEncode(msg);
   char post_data[], result[];
   string res_headers;
   int len = StringToCharArray(body, post_data, 0, WHOLE_ARRAY, CP_UTF8);
   if(len > 0) ArrayResize(post_data, len - 1);
   int code = WebRequest("POST", url, "Content-Type: application/x-www-form-urlencoded\r\n", 3000, post_data, result, res_headers);
   if(code != 200 && InpVerboseLogs)
      PrintFormat("[CTA-TG] WebRequest HTTP=%d err=%d", code, GetLastError());
}

void LogTradeCsv(string event_tag, string hz_tag, string dir_str, double lot, double price, double sl, double atr_d1, double hm_mult)
{
   if(!InpLogTradesCsv) return;
   string fn = StringFormat("CTA_TradeLog_%I64d.csv", AccountInfoInteger(ACCOUNT_LOGIN));
   bool exists = FileIsExist(fn);
   int fh = FileOpen(fn, FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(fh == INVALID_HANDLE) return;
   FileSeek(fh, 0, SEEK_END);
   if(!exists || FileSize(fh) == 0)
      FileWrite(fh, "UTC_Time", "Symbol", "Horizon", "Event", "Direction", "Lot", "Price", "SL", "ATR_D1", "HM_Mult", "Balance", "Equity");
   datetime utc_now = TimeCurrent() - (InpUtcOffsetHours * 3600);
   FileWrite(fh, TimeToString(utc_now, TIME_DATE | TIME_MINUTES), _Symbol, hz_tag, event_tag, dir_str,
             DoubleToString(lot, 2), DoubleToString(price, g_digits), DoubleToString(sl, g_digits),
             DoubleToString(atr_d1, g_digits), DoubleToString(hm_mult, 2),
             DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2), DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2));
   FileClose(fh);
}

//+------------------------------------------------------------------+
//| Multi-Unit Position Scanning & Synchronized SL Modification      |
//+------------------------------------------------------------------+
int ScanMagicPositions(long magic, long &pos_type, double &tot_vol, double &avg_open, double &best_sl)
{
   pos_type = -1; tot_vol = 0.0; avg_open = 0.0; best_sl = 0.0;
   double notional = 0.0;
   int cnt = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;

      long pt   = PositionGetInteger(POSITION_TYPE);
      double v  = PositionGetDouble(POSITION_VOLUME);
      double op = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl = PositionGetDouble(POSITION_SL);

      if(pos_type < 0) pos_type = pt;
      tot_vol  += v;
      notional += op * v;
      cnt++;
      if(sl > 0.0)
      {
         if(best_sl == 0.0) best_sl = sl;
         else if(pt == POSITION_TYPE_BUY && sl > best_sl) best_sl = sl;
         else if(pt == POSITION_TYPE_SELL && sl < best_sl) best_sl = sl;
      }
   }
   if(tot_vol > 0.0) avg_open = notional / tot_vol;
   return cnt;
}

void SyncTrailingSLForMagic(long magic, long pos_type, double desired_sl, double bid, double ask)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;
      if(PositionGetInteger(POSITION_TYPE) != pos_type) continue;

      double csl = PositionGetDouble(POSITION_SL);
      if(pos_type == POSITION_TYPE_BUY)
      {
         if(desired_sl > csl + g_point * 5.0 && desired_sl < bid - g_point * 10.0)
         {
            g_trade.SetExpertMagicNumber(magic);
            g_trade.PositionModify(tkt, desired_sl, 0.0);
         }
      }
      else if(pos_type == POSITION_TYPE_SELL)
      {
         if((csl == 0.0 || desired_sl < csl - g_point * 5.0) && desired_sl > ask + g_point * 10.0)
         {
            g_trade.SetExpertMagicNumber(magic);
            g_trade.PositionModify(tkt, desired_sl, 0.0);
         }
      }
   }
}

bool CloseAllForMagic(long magic)
{
   bool any_closed = false;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;
      g_trade.SetExpertMagicNumber(magic);
      if(g_trade.PositionClose(tkt, InpSlippagePts)) any_closed = true;
   }
   return any_closed;
}

void FlattenPositions(bool entire_account)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(!entire_account)
      {
         if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
         long pm = PositionGetInteger(POSITION_MAGIC);
         bool mine = false;
         for(int h = 0; h < 3; h++) if(g_hz[h].enabled && pm == g_hz[h].magic) mine = true;
         if(!mine) continue;
      }
      g_trade.SetExpertMagicNumber(PositionGetInteger(POSITION_MAGIC));
      g_trade.PositionClose(tkt, InpSlippagePts);
   }
}

//+------------------------------------------------------------------+
//| Preset Setup & Challenge State Init                              |
//+------------------------------------------------------------------+
void SetupHorizons()
{
   for(int h = 0; h < 3; h++)
   {
      g_hz[h].enabled       = false;
      g_hz[h].magic         = InpMagicBase + h * 10;
      g_hz[h].tag           = "H" + IntegerToString(h + 1);
      g_hz[h].don_days      = 55;
      g_hz[h].risk_pct      = 1.0;
      g_hz[h].trail_atr     = 3.0;
      g_hz[h].pyr_max       = 1;
      g_hz[h].pyr_step_atr  = 1.5;
      g_hz[h].pyr_scale     = 0.50;
      g_hz[h].last_exit_day = -1;
   }

   switch(InpPreset)
   {
      case PRESET_FTMO_KING_20D:
         g_hz[0].enabled = true; g_hz[0].tag = "20D_King";
         g_hz[0].don_days = 20; g_hz[0].risk_pct = 1.50; g_hz[0].trail_atr = 3.0;
         break;

      case PRESET_FTMO_ZEROFAIL_20D:
         g_hz[0].enabled = true; g_hz[0].tag = "20D_Safe";
         g_hz[0].don_days = 20; g_hz[0].risk_pct = 1.00; g_hz[0].trail_atr = 3.0;
         break;

      case PRESET_FTMO_FAST_MULTI:
         g_hz[0].enabled = true; g_hz[0].tag = "5D";  g_hz[0].don_days = 5;  g_hz[0].risk_pct = 0.70; g_hz[0].trail_atr = 2.0;
         g_hz[1].enabled = true; g_hz[1].tag = "10D"; g_hz[1].don_days = 10; g_hz[1].risk_pct = 0.70; g_hz[1].trail_atr = 2.5;
         g_hz[2].enabled = true; g_hz[2].tag = "20D"; g_hz[2].don_days = 20; g_hz[2].risk_pct = 1.00; g_hz[2].trail_atr = 3.0;
         break;

      case PRESET_FTMO_TURTLE_55D:
         g_hz[0].enabled = true; g_hz[0].tag = "Turtle55D";
         g_hz[0].don_days = 55; g_hz[0].risk_pct = 1.50; g_hz[0].trail_atr = 3.0;
         g_hz[0].pyr_max  = 1;
         break;

      case PRESET_FTMO_PYR_BALANCED:
         g_hz[0].enabled = true; g_hz[0].tag = "Pyr40D_Bal";
         g_hz[0].don_days = 40; g_hz[0].risk_pct = 1.20; g_hz[0].trail_atr = 3.0;
         g_hz[0].pyr_max  = 3;  g_hz[0].pyr_step_atr = 1.5; g_hz[0].pyr_scale = 0.50;
         break;

      case PRESET_FTMO_PYR_SPEED:
         g_hz[0].enabled = true; g_hz[0].tag = "Pyr40D_Spd";
         g_hz[0].don_days = 40; g_hz[0].risk_pct = 1.50; g_hz[0].trail_atr = 3.0;
         g_hz[0].pyr_max  = 2;  g_hz[0].pyr_step_atr = 2.0; g_hz[0].pyr_scale = 1.00;
         break;

      case PRESET_SGH_OVERLAY:
      case PRESET_CUSTOM:
         g_hz[0].enabled = true; g_hz[0].tag = IntegerToString(InpCustomDonDays) + "D";
         g_hz[0].don_days = InpCustomDonDays; g_hz[0].risk_pct = InpCustomRiskPct; g_hz[0].trail_atr = InpCustomTrailAtr;
         g_hz[0].pyr_max  = MathMax(1, MathMin(4, InpCustomPyrMaxUnits));
         g_hz[0].pyr_step_atr = InpCustomPyrStepAtr;
         g_hz[0].pyr_scale    = InpCustomPyrScale;
         break;
   }

   for(int h = 0; h < 3; h++)
   {
      if(GlobalVariableCheck(HzGvKey(h, "exd")))
         g_hz[h].last_exit_day = (int)MathRound(GlobalVariableGet(HzGvKey(h, "exd")));
   }
}

void InitChallengeState()
{
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   if(InpResetChallengeGV || !GlobalVariableCheck(PropGvKey("sbal")))
   {
      g_startBal       = (InpChallengeStartBal > 0.0 ? InpChallengeStartBal : bal);
      g_propPassedLock = false;
      g_totalHardLock  = false;
      g_tradingDaysCnt = 0;
      g_lastTradedDay  = -1;
      GlobalVariableSet(PropGvKey("sbal"), g_startBal);
      GlobalVariableSet(PropGvKey("pass"), 0.0);
      GlobalVariableSet(PropGvKey("totl"), 0.0);
      GlobalVariableSet(PropGvKey("tdc"),  0.0);
      GlobalVariableSet(PropGvKey("ltd"),  -1.0);
      if(InpResetChallengeGV && InpVerboseLogs)
         PrintFormat("[CTA-PROP] Challenge State RESET! StartBal=%.2f (Set InpResetChallengeGV back to FALSE!)", g_startBal);
   }
   else
   {
      g_startBal       = (InpChallengeStartBal > 0.0 ? InpChallengeStartBal : GlobalVariableGet(PropGvKey("sbal")));
      g_propPassedLock = (GlobalVariableGet(PropGvKey("pass")) > 0.5);
      g_totalHardLock  = (GlobalVariableGet(PropGvKey("totl")) > 0.5);
      g_tradingDaysCnt = (int)MathRound(GlobalVariableGet(PropGvKey("tdc")));
      g_lastTradedDay  = (int)MathRound(GlobalVariableGet(PropGvKey("ltd")));
   }
}

//+------------------------------------------------------------------+
//| Prop Firm Risk Shields & Auto-Target Lock                        |
//+------------------------------------------------------------------+
bool PropGuardsActive()
{
   return (InpPreset != PRESET_SGH_OVERLAY);
}

void CheckPropGuards(int utc_day)
{
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);

   if(utc_day != g_curUtcDay)
   {
      g_curUtcDay      = utc_day;
      g_dayStartEq     = MathMax(bal, eq);
      g_dailySoftPause = false;
      g_dailyHardLock  = false;
   }

   if(!PropGuardsActive() || g_startBal <= 0.0) return;

   if(GlobalVariableCheck(PropGvKey("pass")) && GlobalVariableGet(PropGvKey("pass")) > 0.5)
      g_propPassedLock = true;
   if(GlobalVariableCheck(PropGvKey("totl")) && GlobalVariableGet(PropGvKey("totl")) > 0.5)
      g_totalHardLock = true;
   if(GlobalVariableCheck(PropGvKey("dayl")) && (int)MathRound(GlobalVariableGet(PropGvKey("dayl"))) == utc_day)
   {
      g_dailyHardLock  = true;
      g_dailySoftPause = true;
   }

   double tot_ret_pct = (eq - g_startBal) / g_startBal * 100.0;
   double tot_dd_pct  = (g_startBal - eq) / g_startBal * 100.0;
   double day_dd_pct  = (g_dayStartEq > 0.0 ? (g_dayStartEq - eq) / g_dayStartEq * 100.0 : 0.0);

   // 1. AUTO-TARGET LOCK & FLATTEN (FTMO PASSED!)
   if(InpPropTargetPct > 0.0 && !g_propPassedLock && tot_ret_pct >= InpPropTargetPct)
   {
      g_propPassedLock = true;
      GlobalVariableSet(PropGvKey("pass"), 1.0);
      FlattenPositions(InpCloseAllOnTarget);
      string msg = StringFormat("[FTMO TARGET HIT!] Account %I64d reached %+.2f%% (Eq=%.2f / Start=%.2f)! All positions flattened & locked.",
                                AccountInfoInteger(ACCOUNT_LOGIN), tot_ret_pct, eq, g_startBal);
      Print(msg); Alert(msg); SendTelegram(msg);
      return;
   }
   if(g_propPassedLock)
   {
      FlattenPositions(InpCloseAllOnTarget);
      return;
   }

   // 2. LAYER-2 HARD TOTAL DD FLATTEN (Before -10% Max Loss — synced across ALL charts!)
   if(InpTotalHardFlatten > 0.0 && !g_totalHardLock && tot_dd_pct >= InpTotalHardFlatten)
   {
      g_totalHardLock = true;
      GlobalVariableSet(PropGvKey("totl"), 1.0);
      FlattenPositions(InpCloseAllOnTarget);
      string msg = StringFormat("[CTA TOTAL DD SHIELD] Account %I64d Total DD %.2f%% >= %.2f%%! Flattened & locked.",
                                AccountInfoInteger(ACCOUNT_LOGIN), tot_dd_pct, InpTotalHardFlatten);
      Print(msg); SendTelegram(msg);
      return;
   }
   if(g_totalHardLock)
   {
      FlattenPositions(false);
      return;
   }

   // 3. LAYER-2 HARD DAILY DD FLATTEN (Before -5% Daily Loss — synced across ALL charts!)
   if(InpDailyHardFlatten > 0.0 && !g_dailyHardLock && day_dd_pct >= InpDailyHardFlatten)
   {
      g_dailyHardLock  = true;
      g_dailySoftPause = true;
      GlobalVariableSet(PropGvKey("dayl"), (double)utc_day);
      FlattenPositions(InpCloseAllOnTarget);
      string msg = StringFormat("[CTA DAILY HARD SHIELD] %s Daily DD %.2f%% >= %.2f%%! Flattened until next UTC day.",
                                _Symbol, day_dd_pct, InpDailyHardFlatten);
      Print(msg); SendTelegram(msg);
      return;
   }
   if(g_dailyHardLock)
   {
      FlattenPositions(false);
      return;
   }

   // 4. LAYER-1 SOFT DAILY CAP (Pause new entries & pyramids)
   if(InpDailyNewTradeCap > 0.0 && !g_dailySoftPause && day_dd_pct >= InpDailyNewTradeCap)
   {
      g_dailySoftPause = true;
      if(InpVerboseLogs)
         PrintFormat("[CTA DAILY SOFT CAP] %s Daily DD %.2f%% >= %.2f%% -> Pausing new entries/pyramids until tomorrow UTC.",
                     _Symbol, day_dd_pct, InpDailyNewTradeCap);
   }
}

//+------------------------------------------------------------------+
//| Process One Horizon Engine (+ Anti-Martingale Pyramiding)        |
//+------------------------------------------------------------------+
void ProcessHorizon(int h, double atr_d1, int utc_h, int utc_dow, int utc_day)
{
   if(!g_hz[h].enabled) return;

   bool use_comp = (InpPreset == PRESET_SGH_OVERLAY) ? true : InpCompoundRisk;
   double base_eq = use_comp ? MathMin(AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY)) : g_startBal;
   double hm_mult = 1.0;
   bool hm_boost_on = false;
   if(PropGuardsActive() && g_startBal > 0.0)
   {
      double ret_pct = (AccountInfoDouble(ACCOUNT_EQUITY) - g_startBal) / g_startBal * 100.0;
      if(InpHmUpPct > 0.0 && ret_pct >= InpHmUpPct) { hm_mult = InpHmUpMult; hm_boost_on = true; }
      else if(InpHmDnPct > 0.0 && ret_pct <= -InpHmDnPct) hm_mult = InpHmDnMult;
   }
   int eff_don_days = (hm_boost_on && InpHmDonDays > 0) ? InpHmDonDays : g_hz[h].don_days;

   double hi = 0.0, lo = 0.0;
   if(!GetCompletedD1Channel(eff_don_days, hi, lo)) return;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sl_dist = g_hz[h].trail_atr * atr_d1;

   long ptype = -1; double tot_vol = 0.0, avg_opx = 0.0, best_sl = 0.0;
   int pos_cnt = ScanMagicPositions(g_hz[h].magic, ptype, tot_vol, avg_opx, best_sl);

   // Optional Friday Weekend Close (closes ALL pyramid units for this magic)
   if(pos_cnt > 0 && InpCloseFriHourUTC >= 0 && utc_dow == 5 && utc_h >= InpCloseFriHourUTC)
   {
      if(CloseAllForMagic(g_hz[h].magic))
      {
         g_hz[h].last_exit_day = utc_day;
         GlobalVariableSet(HzGvKey(h, "exd"), (double)utc_day);
         GlobalVariableSet(HzGvKey(h, "units"), 0.0);
         LogTradeCsv("WKND_CLOSE", g_hz[h].tag, (ptype == POSITION_TYPE_BUY ? "LONG" : "SHORT"), tot_vol, (ptype == POSITION_TYPE_BUY ? bid : ask), best_sl, atr_d1, hm_mult);
         if(InpVerboseLogs) PrintFormat("[CTA-%s] Weekend Close %s (%d units).", g_hz[h].tag, _Symbol, pos_cnt);
      }
      return;
   }

   double risk_money   = base_eq * (g_hz[h].risk_pct / 100.0) * hm_mult;
   double risk_per_lot = MoneyForMove(sl_dist, 1.0);

   if(pos_cnt > 0)
   {
      // 1) Peak-Anchored Synchronized Hard Trailing SL across ALL open units (100% C++ Backtest Parity!)
      double init_r = GlobalVariableCheck(HzGvKey(h, "ir")) ? GlobalVariableGet(HzGvKey(h, "ir")) : sl_dist;
      double trk_pk = GlobalVariableCheck(HzGvKey(h, "pk")) ? GlobalVariableGet(HzGvKey(h, "pk")) : avg_opx;
      double desired_sl = best_sl;
      if(ptype == POSITION_TYPE_BUY)
      {
         if(bid > trk_pk)
         {
            trk_pk = bid;
            GlobalVariableSet(HzGvKey(h, "pk"), trk_pk);
            double cand_sl = NormalizeDouble(trk_pk - sl_dist, g_digits);
            if(cand_sl > desired_sl) desired_sl = cand_sl;
         }
         if(InpBreakevenR > 0.0 && init_r > 0.0 && (bid - avg_opx) >= InpBreakevenR * init_r)
         {
            double be_sl = NormalizeDouble(avg_opx + 0.05 * init_r, g_digits);
            if(be_sl > desired_sl) desired_sl = be_sl;
         }
         if(desired_sl > 0.0) SyncTrailingSLForMagic(g_hz[h].magic, ptype, desired_sl, bid, ask);
      }
      else if(ptype == POSITION_TYPE_SELL)
      {
         if(ask < trk_pk || trk_pk <= 0.0)
         {
            trk_pk = ask;
            GlobalVariableSet(HzGvKey(h, "pk"), trk_pk);
            double cand_sl = NormalizeDouble(trk_pk + sl_dist, g_digits);
            if(desired_sl == 0.0 || cand_sl < desired_sl) desired_sl = cand_sl;
         }
         if(InpBreakevenR > 0.0 && init_r > 0.0 && (avg_opx - ask) >= InpBreakevenR * init_r)
         {
            double be_sl = NormalizeDouble(avg_opx - 0.05 * init_r, g_digits);
            if(desired_sl == 0.0 || be_sl < desired_sl) desired_sl = be_sl;
         }
         if(desired_sl > 0.0) SyncTrailingSLForMagic(g_hz[h].magic, ptype, desired_sl, bid, ask);
      }

      // 2) Anti-Martingale Pyramiding (Add ONLY into winning trends!)
      if(g_hz[h].pyr_max > 1 && !g_propPassedLock && !g_totalHardLock && !g_dailyHardLock && !g_dailySoftPause)
      {
         int cur_units = GlobalVariableCheck(HzGvKey(h, "units")) ? (int)MathRound(GlobalVariableGet(HzGvKey(h, "units"))) : pos_cnt;
         if(cur_units < 1) cur_units = 1;
         double last_add = GlobalVariableCheck(HzGvKey(h, "ladd")) ? GlobalVariableGet(HzGvKey(h, "ladd")) : avg_opx;
         double sp_pts = (ask - bid) / g_point;
         bool ok_env = (utc_h >= InpSessionStartH && utc_h < InpSessionEndH)
                       && !(InpCloseFriHourUTC >= 0 && utc_dow == 5 && utc_h >= InpCloseFriHourUTC - 1)
                       && (InpMaxSpreadPts <= 0.0 || sp_pts <= InpMaxSpreadPts);

         if(ok_env && cur_units < g_hz[h].pyr_max && risk_per_lot > 0.0 && risk_money > 0.0)
         {
            double add_lot = NormLot((risk_money * g_hz[h].pyr_scale) / risk_per_lot);
            string cmt = StringFormat("%s_%s_U%d", InpCommentPrefix, g_hz[h].tag, cur_units + 1);
            g_trade.SetExpertMagicNumber(g_hz[h].magic);

            if(ptype == POSITION_TYPE_BUY && ask >= last_add + g_hz[h].pyr_step_atr * atr_d1)
            {
               double new_sl = NormalizeDouble(bid - sl_dist, g_digits);
               if(best_sl > new_sl) new_sl = best_sl;
               if(g_trade.Buy(add_lot, _Symbol, 0.0, new_sl, 0.0, cmt))
               {
                  cur_units++;
                  GlobalVariableSet(HzGvKey(h, "units"), (double)cur_units);
                  GlobalVariableSet(HzGvKey(h, "ladd"),  ask);
                  SyncTrailingSLForMagic(g_hz[h].magic, POSITION_TYPE_BUY, new_sl, bid, ask);
                  LogTradeCsv(StringFormat("PYR_U%d", cur_units), g_hz[h].tag, "LONG", add_lot, ask, new_sl, atr_d1, hm_mult);
                  string msg = StringFormat("[CTA-%s PYR U%d/%d] ADD LONG %s %.2f lot @ %.4f SyncSL=%.4f",
                                            g_hz[h].tag, cur_units, g_hz[h].pyr_max, _Symbol, add_lot, ask, new_sl);
                  if(InpVerboseLogs) Print(msg);
                  SendTelegram(msg);
               }
            }
            else if(ptype == POSITION_TYPE_SELL && bid <= last_add - g_hz[h].pyr_step_atr * atr_d1)
            {
               double new_sl = NormalizeDouble(ask + sl_dist, g_digits);
               if(best_sl > 0.0 && best_sl < new_sl) new_sl = best_sl;
               if(g_trade.Sell(add_lot, _Symbol, 0.0, new_sl, 0.0, cmt))
               {
                  cur_units++;
                  GlobalVariableSet(HzGvKey(h, "units"), (double)cur_units);
                  GlobalVariableSet(HzGvKey(h, "ladd"),  bid);
                  SyncTrailingSLForMagic(g_hz[h].magic, POSITION_TYPE_SELL, new_sl, bid, ask);
                  LogTradeCsv(StringFormat("PYR_U%d", cur_units), g_hz[h].tag, "SHORT", add_lot, bid, new_sl, atr_d1, hm_mult);
                  string msg = StringFormat("[CTA-%s PYR U%d/%d] ADD SHORT %s %.2f lot @ %.4f SyncSL=%.4f",
                                            g_hz[h].tag, cur_units, g_hz[h].pyr_max, _Symbol, add_lot, bid, new_sl);
                  if(InpVerboseLogs) Print(msg);
                  SendTelegram(msg);
               }
            }
         }
      }
      return;
   }

   // Flat -> Detect Broker SL Exit Transition! Enforce Same-Day Cooldown (matches C++ x.tday = b.day_idx!)
   if(GlobalVariableCheck(HzGvKey(h, "units")) && GlobalVariableGet(HzGvKey(h, "units")) > 0.5)
   {
      GlobalVariableSet(HzGvKey(h, "units"), 0.0);
      g_hz[h].last_exit_day = utc_day;
      GlobalVariableSet(HzGvKey(h, "exd"), (double)utc_day);
      LogTradeCsv("SL_EXIT", g_hz[h].tag, "FLAT", 0.0, 0.5 * (bid + ask), 0.0, atr_d1, hm_mult);
      if(InpVerboseLogs)
         PrintFormat("[CTA-%s] Position closed on %s -> Same-day re-entry cooldown active until next UTC day.", g_hz[h].tag, _Symbol);
      return;
   }

   // Check all entry guards before opening Unit 1
   if(g_propPassedLock || g_totalHardLock || g_dailyHardLock || g_dailySoftPause) return;
   if(utc_day <= g_hz[h].last_exit_day) return;
   if(utc_h < InpSessionStartH || utc_h >= InpSessionEndH) return;
   if(InpCloseFriHourUTC >= 0 && utc_dow == 5 && utc_h >= InpCloseFriHourUTC - 1) return;

   double sp_pts = (ask - bid) / g_point;
   if(InpMaxSpreadPts > 0.0 && sp_pts > InpMaxSpreadPts) return;
   if(risk_per_lot <= 0.0 || risk_money <= 0.0) return;

   double lot = NormLot(risk_money / risk_per_lot);
   string cmt = StringFormat("%s_%s_U1", InpCommentPrefix, g_hz[h].tag);
   g_trade.SetExpertMagicNumber(g_hz[h].magic);

   if(ask > hi)
   {
      double sl = NormalizeDouble(ask - sl_dist, g_digits);
      if(g_trade.Buy(lot, _Symbol, 0.0, sl, 0.0, cmt))
      {
         g_hz[h].last_exit_day = utc_day;
         GlobalVariableSet(HzGvKey(h, "exd"),   (double)utc_day);
         GlobalVariableSet(HzGvKey(h, "ir"),    sl_dist);
         GlobalVariableSet(HzGvKey(h, "units"), 1.0);
         GlobalVariableSet(HzGvKey(h, "ladd"),  ask);
         GlobalVariableSet(HzGvKey(h, "pk"),    ask);
         if(utc_day != g_lastTradedDay)
         {
            g_lastTradedDay = utc_day; g_tradingDaysCnt++;
            GlobalVariableSet(PropGvKey("ltd"), (double)utc_day);
            GlobalVariableSet(PropGvKey("tdc"), (double)g_tradingDaysCnt);
         }
         LogTradeCsv("ENTRY_U1", g_hz[h].tag, "LONG", lot, ask, sl, atr_d1, hm_mult);
         string msg = StringFormat("[CTA-%s] LONG %s %.2f lot @ %.4f SL=%.4f (Risk=%.2f%% HM=%.2fx)", g_hz[h].tag, _Symbol, lot, ask, sl, g_hz[h].risk_pct, hm_mult);
         if(InpVerboseLogs) Print(msg);
         SendTelegram(msg);
      }
   }
   else if(bid < lo)
   {
      double sl = NormalizeDouble(bid + sl_dist, g_digits);
      if(g_trade.Sell(lot, _Symbol, 0.0, sl, 0.0, cmt))
      {
         g_hz[h].last_exit_day = utc_day;
         GlobalVariableSet(HzGvKey(h, "exd"),   (double)utc_day);
         GlobalVariableSet(HzGvKey(h, "ir"),    sl_dist);
         GlobalVariableSet(HzGvKey(h, "units"), 1.0);
         GlobalVariableSet(HzGvKey(h, "ladd"),  bid);
         GlobalVariableSet(HzGvKey(h, "pk"),    bid);
         if(utc_day != g_lastTradedDay)
         {
            g_lastTradedDay = utc_day; g_tradingDaysCnt++;
            GlobalVariableSet(PropGvKey("ltd"), (double)utc_day);
            GlobalVariableSet(PropGvKey("tdc"), (double)g_tradingDaysCnt);
         }
         LogTradeCsv("ENTRY_U1", g_hz[h].tag, "SHORT", lot, bid, sl, atr_d1, hm_mult);
         string msg = StringFormat("[CTA-%s] SHORT %s %.2f lot @ %.4f SL=%.4f (Risk=%.2f%% HM=%.2fx)", g_hz[h].tag, _Symbol, lot, bid, sl, g_hz[h].risk_pct, hm_mult);
         if(InpVerboseLogs) Print(msg);
         SendTelegram(msg);
      }
   }
}

//+------------------------------------------------------------------+
//| FTMO Live HUD Dashboard                                          |
//+------------------------------------------------------------------+
void UpdateHUD(double atr_d1)
{
   if(!InpShowDashboard) return;
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double tot_ret = (g_startBal > 0.0 ? (eq - g_startBal) / g_startBal * 100.0 : 0.0);
   double day_dd  = (g_dayStartEq > 0.0 ? (g_dayStartEq - eq) / g_dayStartEq * 100.0 : 0.0);
   double tot_dd  = (g_startBal > 0.0 ? (g_startBal - eq) / g_startBal * 100.0 : 0.0);

   string st_txt = "ACTIVE";
   if(g_propPassedLock) st_txt = "TARGET PASSED & LOCKED!";
   else if(g_totalHardLock) st_txt = "TOTAL DD LOCKED";
   else if(g_dailyHardLock) st_txt = "DAILY HARD FLATTENED";
   else if(g_dailySoftPause) st_txt = "DAILY SOFT PAUSED (-2.5%)";

   string hm_txt = "OFF";
   bool hm_boost_on = false;
   if(InpHmUpPct > 0.0 || InpHmDnPct > 0.0)
   {
      if(InpHmUpPct > 0.0 && tot_ret >= InpHmUpPct) { hm_txt = StringFormat("BOOST %.2fx", InpHmUpMult); hm_boost_on = true; }
      else if(InpHmDnPct > 0.0 && tot_ret <= -InpHmDnPct) hm_txt = StringFormat("SHIELD %.2fx", InpHmDnMult);
      else hm_txt = "NORMAL 1.00x";
   }

   string txt = StringFormat(
      "=== CrisisAlpha CTA PropFTMO v2.21 (%s) ===\n"
      "Preset: %s | Status: %s | HouseMoney: %s\n"
      "Progress: %+.2f%% / Target +%.1f%% | StartBal: %.2f | Equity: %.2f\n"
      "Daily DD: %.2f%% (Soft %.1f%% / Hard %.1f%%) | Total DD: %.2f%% (Hard %.1f%%) | Days: %d\n"
      "D1 ATR(14): %.4f | Mode: %s\n",
      _Symbol, EnumToString(InpPreset), st_txt, hm_txt,
      tot_ret, InpPropTargetPct, g_startBal, eq,
      MathMax(0.0, day_dd), InpDailyNewTradeCap, InpDailyHardFlatten,
      MathMax(0.0, tot_dd), InpTotalHardFlatten, g_tradingDaysCnt,
      atr_d1, (InpCloseFriHourUTC >= 0 ? "FTMO Standard (Fri Close)" : "FTMO Swing (Hold Wknd)")
   );

   for(int h = 0; h < 3; h++)
   {
      if(!g_hz[h].enabled) continue;
      int eff_don = (hm_boost_on && InpHmDonDays > 0) ? InpHmDonDays : g_hz[h].don_days;
      double hi = 0.0, lo = 0.0;
      GetCompletedD1Channel(eff_don, hi, lo);
      long pt = -1; double tot_vol = 0.0, avg_opx = 0.0, best_sl = 0.0;
      int pcnt = ScanMagicPositions(g_hz[h].magic, pt, tot_vol, avg_opx, best_sl);
      int cur_u = (pcnt > 0 && GlobalVariableCheck(HzGvKey(h, "units"))) ? (int)MathRound(GlobalVariableGet(HzGvKey(h, "units"))) : pcnt;
      string pyr_s = "";
      if(g_hz[h].pyr_max > 1)
      {
         if(pcnt > 0 && cur_u < g_hz[h].pyr_max && GlobalVariableCheck(HzGvKey(h, "ladd")))
         {
            double ladd = GlobalVariableGet(HzGvKey(h, "ladd"));
            double next_px = (pt == POSITION_TYPE_BUY) ? (ladd + g_hz[h].pyr_step_atr * atr_d1) : (ladd - g_hz[h].pyr_step_atr * atr_d1);
            pyr_s = StringFormat(" | Pyr U%d/%d Next=%.4f", cur_u, g_hz[h].pyr_max, next_px);
         }
         else pyr_s = StringFormat(" | Pyr U%d/%d", cur_u, g_hz[h].pyr_max);
      }
      txt += StringFormat(
         "[%s | Magic:%I64d | Risk:%.2f%%] %s (Lot=%.2f SL=%.4f%s) | %dD Hi=%.4f Lo=%.4f\n",
         g_hz[h].tag, g_hz[h].magic, g_hz[h].risk_pct,
         (pcnt == 0 ? "FLAT" : (pt == POSITION_TYPE_BUY ? "LONG" : "SHORT")),
         tot_vol, best_sl, pyr_s, eff_don, hi, lo
      );
   }
   Comment(txt);
}

//+------------------------------------------------------------------+
//| Lifecycle                                                        |
//+------------------------------------------------------------------+
int OnInit()
{
   g_volMin  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   g_volMax  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   g_volStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   g_point   = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   g_digits  = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);

   g_trade.SetDeviationInPoints(InpSlippagePts);
   g_trade.SetTypeFillingBySymbol(_Symbol);

   SetupHorizons();
   InitChallengeState();

   g_hAtrD1 = iATR(_Symbol, PERIOD_D1, 14);
   if(g_hAtrD1 == INVALID_HANDLE) return INIT_FAILED;

   PrintFormat("[CrisisAlpha_PropFTMO v2.21] Init %s | Preset=%s | StartBal=%.2f | Target=+%.1f%% | PyrMax=%d | HM=+%.1f%%(%.2fx,Don=%d)/-%.1f%%(%.2fx) | CSV=%s",
               _Symbol, EnumToString(InpPreset), g_startBal, InpPropTargetPct, g_hz[0].pyr_max,
               InpHmUpPct, InpHmUpMult, InpHmDonDays, InpHmDnPct, InpHmDnMult, InpLogTradesCsv ? "ON" : "OFF");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   if(g_hAtrD1 != INVALID_HANDLE) IndicatorRelease(g_hAtrD1);
   Comment("");
}

void OnTick()
{
   int uh = 0, udow = 0, uday = 0;
   GetUtcInfo(uh, udow, uday);
   CheckPropGuards(uday);

   double atr_buf[1];
   if(CopyBuffer(g_hAtrD1, 0, 1, 1, atr_buf) != 1 || atr_buf[0] <= 0.0) return;
   double atr_d1 = atr_buf[0];

   for(int h = 0; h < 3; h++)
      ProcessHorizon(h, atr_d1, uh, udow, uday);

   UpdateHUD(atr_d1);
}
//+------------------------------------------------------------------+
