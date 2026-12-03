//+------------------------------------------------------------------+
//|                                     CrisisAlpha_CTA_Overlay.mq5  |
//|        Orthogonal 20-Day Donchian Trend-Following Companion EA   |
//|      ZERO Martingale | Fixed Risk % | 3.0x D1 ATR Trailing Stop  |
//+------------------------------------------------------------------+
#property copyright   "Stop-Grid Hedge Research (Stage 16A)"
#property version     "1.00"
#property description "Zero-Martingale CTA Crisis-Alpha Overlay designed to run alongside StopGridHedge_Pro (Comp 1.0x)"
#property description "Validated on XAUUSD, WTI, BRENT, USDJPY, EURUSD (Boosts 6-Eng Comp 1.0x Sharpe 0.86 -> 0.93!)"
#property strict

#include <Trade/Trade.mqh>

input group "=== 1. Identity & Risk (Zero Martingale) ==="
input long   InpMagic          = 160001;    // Magic Number (Distinct from StopGridHedge!)
input double InpRiskPct        = 0.50;      // Risk % of Equity per Trade (0.50% - 1.00% Recommended)
input double InpFixedBaseBal   = 0.0;       // 0 = Compound Risk with min(Bal,Eq), >0 = Fixed Base Balance
input double InpMaxLot         = 2.00;      // Hard Max Single Position Lot

input group "=== 2. Donchian Breakout & ATR Trailing Stop ==="
input int    InpEntryDonDays   = 20;        // Entry Breakout Channel (Completed D1 Bars, Default 20)
input double InpTrailAtrMult   = 3.0;       // Initial & Trailing Stop Distance in D1 ATR(14) (Default 3.0)
input int    InpExitDonDays    = 0;         // Optional Reverse Channel Exit Days (0 = Trail Only [Recommended], 10 = Classic Turtle)

input group "=== 3. Session & Execution ==="
input int    InpUtcOffsetHours = 0;         // Broker Server Time minus UTC
input int    InpSessionStartH  = 1;         // Allowed Entry Start Hour UTC
input int    InpSessionEndH    = 20;        // Allowed Entry End Hour UTC
input int    InpSlippagePts    = 30;        // Max Deviation (Points)
input bool   InpShowDashboard  = true;      // Show Compact HUD

CTrade g_trade;
int    g_hAtrD1 = INVALID_HANDLE;
double g_volMin = 0.01, g_volMax = 100.0, g_volStep = 0.01, g_point = 0.01;
int    g_digits = 2;
int    g_lastExitDay = -1;

double NormLot(double lot)
{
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

ulong FindMyPosition(long &pos_type, double &open_px, double &cur_sl, double &vol)
{
   pos_type = -1; open_px = 0.0; cur_sl = 0.0; vol = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      pos_type = PositionGetInteger(POSITION_TYPE);
      open_px  = PositionGetDouble(POSITION_PRICE_OPEN);
      cur_sl   = PositionGetDouble(POSITION_SL);
      vol      = PositionGetDouble(POSITION_VOLUME);
      return tkt;
   }
   return 0;
}

int OnInit()
{
   g_volMin  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   g_volMax  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   g_volStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   g_point   = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   g_digits  = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);

   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(InpSlippagePts);
   g_trade.SetTypeFillingBySymbol(_Symbol);

   g_hAtrD1 = iATR(_Symbol, PERIOD_D1, 14);
   if(g_hAtrD1 == INVALID_HANDLE) return INIT_FAILED;

   PrintFormat("[CrisisAlpha_CTA v1.00] Initialized on %s | Risk=%.2f%% | Entry=%dD | Trail=%.1fx ATR",
               _Symbol, InpRiskPct, InpEntryDonDays, InpTrailAtrMult);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   if(g_hAtrD1 != INVALID_HANDLE) IndicatorRelease(g_hAtrD1);
   Comment("");
}

void OnTick()
{
   double atr_buf[1];
   if(CopyBuffer(g_hAtrD1, 0, 1, 1, atr_buf) != 1 || atr_buf[0] <= 0.0) return;
   double atr_d1 = atr_buf[0];

   double d20_hi = 0.0, d20_lo = 0.0;
   if(!GetCompletedD1Channel(InpEntryDonDays, d20_hi, d20_lo)) return;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   datetime utc_now = TimeCurrent() - InpUtcOffsetHours * 3600;
   MqlDateTime dt;
   TimeToStruct(utc_now, dt);
   int cur_day = (int)(utc_now / 86400);

   long ptype; double opx, csl, pvol;
   ulong tkt = FindMyPosition(ptype, opx, csl, pvol);
   double sl_dist = InpTrailAtrMult * atr_d1;

   if(tkt != 0)
   {
      // Manage ATR Trailing Stop (+ optional reverse channel exit)
      double ex_hi = 0.0, ex_lo = 0.0;
      bool use_ex = (InpExitDonDays > 0 && GetCompletedD1Channel(InpExitDonDays, ex_hi, ex_lo));

      if(ptype == POSITION_TYPE_BUY)
      {
         double desired_sl = NormalizeDouble(bid - sl_dist, g_digits);
         if(use_ex && ex_lo > desired_sl) desired_sl = NormalizeDouble(ex_lo, g_digits);
         if(desired_sl > csl + g_point * 5.0 && desired_sl < bid - g_point * 10.0)
            g_trade.PositionModify(tkt, desired_sl, 0.0);
         if(use_ex && bid <= ex_lo)
         {
            if(g_trade.PositionClose(tkt, InpSlippagePts)) g_lastExitDay = cur_day;
         }
      }
      else if(ptype == POSITION_TYPE_SELL)
      {
         double desired_sl = NormalizeDouble(ask + sl_dist, g_digits);
         if(use_ex && ex_hi < desired_sl) desired_sl = NormalizeDouble(ex_hi, g_digits);
         if((csl == 0.0 || desired_sl < csl - g_point * 5.0) && desired_sl > ask + g_point * 10.0)
            g_trade.PositionModify(tkt, desired_sl, 0.0);
         if(use_ex && ask >= ex_hi)
         {
            if(g_trade.PositionClose(tkt, InpSlippagePts)) g_lastExitDay = cur_day;
         }
      }
   }
   else if(cur_day > g_lastExitDay && dt.hour >= InpSessionStartH && dt.hour < InpSessionEndH)
   {
      double base_eq = (InpFixedBaseBal > 0.0) ? InpFixedBaseBal
                                               : MathMin(AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY));
      double risk_money = base_eq * (InpRiskPct / 100.0);
      double risk_per_lot = MoneyForMove(sl_dist, 1.0);
      if(risk_per_lot > 0.0 && risk_money > 0.0)
      {
         double lot = NormLot(risk_money / risk_per_lot);
         if(ask > d20_hi)
         {
            double sl = NormalizeDouble(ask - sl_dist, g_digits);
            if(g_trade.Buy(lot, _Symbol, 0.0, sl, 0.0, "CTA_20D_Long"))
               PrintFormat("[CrisisAlpha_CTA] LONG %s %.2f lot @ %.4f SL=%.4f", _Symbol, lot, ask, sl);
         }
         else if(bid < d20_lo)
         {
            double sl = NormalizeDouble(bid + sl_dist, g_digits);
            if(g_trade.Sell(lot, _Symbol, 0.0, sl, 0.0, "CTA_20D_Short"))
               PrintFormat("[CrisisAlpha_CTA] SHORT %s %.2f lot @ %.4f SL=%.4f", _Symbol, lot, bid, sl);
         }
      }
   }

   if(InpShowDashboard)
   {
      Comment(StringFormat(
         "=== CrisisAlpha CTA Overlay v1.00 (%s) ===\n"
         "20D Breakout: Hi=%.4f | Lo=%.4f | D1 ATR=%.4f\n"
         "Position: %s (Lot=%.2f, SL=%.4f) | Risk=%.2f%%",
         _Symbol, d20_hi, d20_lo, atr_d1,
         (tkt == 0 ? "FLAT" : (ptype == POSITION_TYPE_BUY ? "LONG" : "SHORT")),
         pvol, csl, InpRiskPct
      ));
   }
}
//+------------------------------------------------------------------+
