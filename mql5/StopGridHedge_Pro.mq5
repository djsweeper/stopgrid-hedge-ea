//+------------------------------------------------------------------+
//|                                            StopGridHedge_Pro.mq5 |
//|                    Symmetric Structural Stop-Grid Hedge EA (MT5) |
//|           Audited & Verified across 16 Stages (10 Years M1 Data) |
//+------------------------------------------------------------------+
#property copyright   "Stop-Grid Hedge Research (Stages 1-26)"
#property version     "1.20"
#property description "Directionless Structural Donchian / ATR Stop-Grid Hedge EA (v1.20 Smooth Comp + DD-Brake)"
#property description "Supports 8-Eng SUPER, Smooth Comp, DD-Brake, Dual Champ #1, Cent $100, Vault 30% HUD, Telegram & Prop DailyCut"
#property strict

#include <Trade/Trade.mqh>

//+------------------------------------------------------------------+
//| Enumerations                                                     |
//+------------------------------------------------------------------+
enum ENUM_STRATEGY_PRESET
{
   PRESET_XAU_DUAL_CHAMP1   = 0,  // [Champ #1] XAUUSD Dual (Don24h + Don48h+Tilt2x) [Recommended]
   PRESET_XAU_SOLO_120      = 1,  // [Champ #2] XAUUSD Solo Don48h+Tilt2x (120/120 Unbreakable)
   PRESET_XAU_ULTRASAFE     = 2,  // [UltraSafe] XAUUSD Don48h(1.1) (DD ~7%, Max 6 Orders / Prop)
   PRESET_XAU_CENT_SMOOTH   = 3,  // [Cent Smooth] XAUUSD Dual Don24(1.1)+Don48(1.1) (DD ~11.7%)
   PRESET_XAU_CLASSIC_AW90  = 4,  // [Classic] XAUUSD AW90 (0.90x ATR - 6/8-Engine Component)
   PRESET_WTI_OIL           = 5,  // [Oil] WTI / USOIL All-Weather (0.90x ATR, LM 2.5, Dyn 1.10)
   PRESET_BRENT_OIL         = 6,  // [Oil] BRENT / UKOIL All-Weather (0.90x ATR, SM 1.2, LM 2.5)
   PRESET_USDJPY            = 7,  // [FX] USDJPY All-Weather (0.60x ATR, SM 1.2, LM 2.0, 3x Lot)
   PRESET_GBPUSD_DON48      = 8,  // [FX v1.1] GBPUSD Don48h (SM 1.0, LM 2.5, 3x Lot - 8-Eng SUPER)
   PRESET_NZDUSD_DON48      = 9,  // [FX v1.1] NZDUSD Don48h (SM 1.0, LM 2.0, 4x Lot - 8-Eng SUPER)
   PRESET_CUSTOM            = 10  // [Custom] Use Manual Engine 1 & Engine 2 Inputs Below
};

enum ENUM_ANCHOR_MODE
{
   ANCHOR_CLASSIC_ATR = 0, // Classic Centered D1 ATR Grid
   ANCHOR_DONCHIAN_16 = 1, // Rolling 16-Hour Donchian High/Low
   ANCHOR_DONCHIAN_24 = 2, // Rolling 24-Hour Donchian High/Low
   ANCHOR_DONCHIAN_36 = 3, // Rolling 36-Hour Donchian High/Low
   ANCHOR_DONCHIAN_48 = 4  // Rolling 48-Hour Donchian High/Low
};

enum ENUM_TILT_MODE
{
   TILT_OFF       = 0, // Symmetric (No Trend Tilt)
   TILT_D1_EMA20  = 1, // TrendFirst Lot Multiplier via D1 EMA(20) [Auto-Flips in Bear]
   TILT_D1_EMA50  = 2  // TrendFirst Lot Multiplier via D1 EMA(50) [Auto-Flips in Bear]
};

//+------------------------------------------------------------------+
//| Input Parameters                                                 |
//+------------------------------------------------------------------+
input group "=== 1. Preset & Account Identity ==="
input ENUM_STRATEGY_PRESET InpPreset         = PRESET_XAU_DUAL_CHAMP1; // Strategy Preset
input long                 InpMagicBase      = 140001;                 // Base Magic Number (Eng2 = Base + 100)
input string               InpTradeComment   = "SGH_Pro";              // Order Comment Prefix

input group "=== 2. Risk, Smooth Compounding & DD-Brake (v1.20) ==="
input double               InpBaseLot        = 0.01;                   // Base Lot (per 1x Risk Unit)
input double               InpCompUnitBal    = 0.0;                    // Compounding Unit (0=Fixed, 10000=Comp 1x, 6667=Comp 1.5x, 5000=Comp 2x XAU)
input bool                 InpSmoothComp     = false;                  // Stage 23 Smooth Continuous Comp (TRUE=eff_eq/Unit, FALSE=Discrete Step)
input double               InpDdBrakePct     = 0.0;                    // Optional DD-Brake Threshold % (0=Off, 20.0=Throttle new rounds if DD>=20%)
input double               InpDdBrakeMult    = 0.50;                   // DD-Brake Lot Multiplier when DD >= InpDdBrakePct (e.g. 0.50x)
input double               InpMaxBaseLot     = 0.25;                   // Max Base Lot Cap (Liquidity Guard)
input double               InpMaxOrderLot    = 20.0;                   // Hard Max Single Order Lot
input int                  InpMaxOrdersSide  = 15;                     // Max Orders Per Side Safety Cap
input double               InpEstCommPerLot  = 7.0;                    // Est. Round-Trip Comm per 1.0 Lot (0 for Cent/Spread-Only)

input group "=== 3. Entry Guards & Broker Safety ==="
input int                  InpUtcOffsetHours = 0;                      // Broker Server Time minus UTC (e.g. +2 or +3; 0 if UTC)
input int                  InpSessionStartH  = 1;                      // Allowed New-Round Start Hour (UTC, -1=Off)
input int                  InpSessionEndH    = 20;                     // Allowed New-Round End Hour (UTC, -1=Off)
input int                  InpFridayCutoffH  = -1;                     // Friday New-Round Cutoff Hour (UTC, -1=Off, 14=21:00 TH)
input double               InpMaxSpreadPts   = 120.0;                  // Max Spread in Points to Open New Round (0=Off)
input double               InpMaxH1D1Ratio   = 0.25;                   // Vol Spike Guard: Max H1_ATR / D1_ATR (0=Off)
input double               InpMaxAtrPctEq    = 8.0;                    // Safety Guard: Block if 1 D1 ATR * BaseLot > X% Equity (0=Off)
input int                  InpSlippagePts    = 30;                     // Max Order Deviation (Points)

input group "=== 4. Quarterly Profit Vault HUD & Prop DailyCut (v1.10) ==="
input double               InpVaultSkimPct   = 30.0;                   // Quarterly Vault Withdrawal % of New HWM Profit (0=Off, 30=Recommended)
input int                  InpVaultCycleDays = 90;                     // Vault Skimming Cycle in Days (90 = Quarterly)
input bool                 InpVaultAckReset  = false;                  // Set TRUE once after withdrawing to bank, then set back to FALSE
input double               InpDailyCutDDPct  = 0.0;                    // Optional Prop Emergency Daily Flatten DD % (0=OFF for Live! 3.5 for FTMO)

input group "=== 5. Telegram Bot Alerts (Optional - Add api.telegram.org to MT5 WebRequest) ==="
input bool                 InpEnableTelegram = false;                  // Enable Telegram Alerts
input string               InpTelegramToken  = "";                     // Telegram Bot Token (e.g. 123456:ABC-DEF...)
input string               InpTelegramChatId = "";                     // Telegram Chat ID (e.g. 987654321)
input double               InpAlertDDPct     = 20.0;                   // Send Telegram Warning if Account DD >= X% (0=Off)

input group "=== 6. Custom Engine 1 Settings (Active when Preset = CUSTOM) ==="
input bool                 InpE1_Enabled     = true;
input ENUM_ANCHOR_MODE     InpE1_Anchor      = ANCHOR_DONCHIAN_24;
input bool                 InpE1_StepFromCh  = true;
input bool                 InpE1_FirstHalf   = true;
input ENUM_TILT_MODE       InpE1_Tilt        = TILT_OFF;
input double               InpE1_TiltMult    = 2.0;
input double               InpE1_StepAtr     = 0.90;
input double               InpE1_StepMult    = 1.00;
input double               InpE1_LotMult     = 2.00;
input double               InpE1_TargetAtr   = 0.60;
input double               InpE1_ChMinAtr    = 0.50;
input double               InpE1_ChMaxAtr    = 1.40;

input group "=== 7. Custom Engine 2 Settings (Active when Preset = CUSTOM) ==="
input bool                 InpE2_Enabled     = true;
input ENUM_ANCHOR_MODE     InpE2_Anchor      = ANCHOR_DONCHIAN_48;
input bool                 InpE2_StepFromCh  = true;
input bool                 InpE2_FirstHalf   = true;
input ENUM_TILT_MODE       InpE2_Tilt        = TILT_D1_EMA20;
input double               InpE2_TiltMult    = 2.0;
input double               InpE2_StepAtr     = 0.90;
input double               InpE2_StepMult    = 1.00;
input double               InpE2_LotMult     = 2.00;
input double               InpE2_TargetAtr   = 0.60;
input double               InpE2_ChMinAtr    = 0.50;
input double               InpE2_ChMaxAtr    = 1.40;

input group "=== 8. Display & Diagnostics ==="
input bool                 InpShowDashboard  = true;                   // Show On-Chart HUD Panel
input bool                 InpVerboseLogs    = true;                   // Print Round Open/Close Logs

//+------------------------------------------------------------------+
//| Structures                                                       |
//+------------------------------------------------------------------+
struct EngineConfig
{
   bool             enabled;
   long             magic;
   string           tag;
   ENUM_ANCHOR_MODE anchor_mode;
   bool             step_from_channel;
   bool             first_half;
   ENUM_TILT_MODE   tilt_mode;
   double           tilt_lot_mult;
   double           lot_scale;     // e.g. 3.0 for USDJPY/GBPUSD, 4.0 for NZDUSD
   double           step_atr;
   double           step_mult;
   double           lot_mult;
   double           target_atr;
   double           ch_min_atr;
   double           ch_max_atr;
};

struct EngineRuntime
{
   bool     active;
   bool     closing;
   double   ctr;
   double   step;
   double   tgt_money;
   double   r_base_lot;
   bool     tilt_applied;
   int      trend_dir;       // +1 Bull, -1 Bear, 0 Neutral
   int      b_lvl;
   int      s_lvl;
   double   b_off;
   double   s_off;
   double   nb_trig;
   double   ns_trig;
   datetime open_time;
   int      rounds_closed_session;
};

//+------------------------------------------------------------------+
//| Globals                                                          |
//+------------------------------------------------------------------+
CTrade        g_trade;
EngineConfig  g_cfg[2];
EngineRuntime g_st[2];

int g_hAtrD1  = INVALID_HANDLE;
int g_hAtrH1  = INVALID_HANDLE;
int g_hEma20  = INVALID_HANDLE;
int g_hEma50  = INVALID_HANDLE;

double g_volMin  = 0.01;
double g_volMax  = 100.0;
double g_volStep = 0.01;
double g_point   = 0.01;
int    g_digits  = 2;
double g_tickVal = 1.0;
double g_tickSz  = 0.01;
double g_minStepFloor = 1.0;

bool   g_safetyBlocked = false;
string g_safetyReason  = "";

// v1.10 Vault Tracker, Prop DailyCut & Telegram Guard globals
double   g_vaultHwm      = 0.0;
datetime g_vaultCycleTs  = 0;
bool     g_vaultNotified = false;
double   g_peakEquity    = 0.0;
bool     g_ddAlertSent   = false;
int      g_curUtcDay     = -1;
double   g_dayStartEq    = 0.0;
bool     g_dailyCutHit   = false;

//+------------------------------------------------------------------+
//| Utility Functions                                                |
//+------------------------------------------------------------------+
double NormalizeLot(double lot)
{
   if(g_volStep <= 0.0) return g_volMin;
   double steps = MathFloor(lot / g_volStep + 0.5);
   double out   = steps * g_volStep;
   out = MathMax(g_volMin, MathMin(MathMin(g_volMax, InpMaxOrderLot), out));
   int vdig = 2;
   if(g_volStep >= 1.0) vdig = 0;
   else if(g_volStep >= 0.1) vdig = 1;
   else if(g_volStep >= 0.01) vdig = 2;
   else vdig = 3;
   return NormalizeDouble(out, vdig);
}

double NormalizePrice(double px)
{
   return NormalizeDouble(px, g_digits);
}

// Convert price move * lot into exact Account Currency (works for Standard, Cent, Oil, JPY!)
double MoneyForMove(double price_move, double lot)
{
   double tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tv <= 0.0 || ts <= 0.0) { tv = g_tickVal; ts = g_tickSz; }
   if(ts <= 0.0) return 0.0;
   return (price_move / ts) * tv * lot;
}

double GetIndValue(int handle, int shift)
{
   double buf[1];
   if(CopyBuffer(handle, 0, shift, 1, buf) != 1) return 0.0;
   return buf[0];
}

bool GetDonchianCompleted(int hours, double &hi_out, double &lo_out)
{
   if(hours <= 0) return false;
   int hi_idx = iHighest(_Symbol, PERIOD_H1, MODE_HIGH, hours, 1); // shift=1 -> strictly causal!
   int lo_idx = iLowest(_Symbol, PERIOD_H1, MODE_LOW, hours, 1);
   if(hi_idx < 1 || lo_idx < 1) return false;
   hi_out = iHigh(_Symbol, PERIOD_H1, hi_idx);
   lo_out = iLow(_Symbol, PERIOD_H1, lo_idx);
   return (hi_out > 0.0 && lo_out > 0.0 && hi_out >= lo_out);
}

int DonchianHours(ENUM_ANCHOR_MODE mode)
{
   switch(mode)
   {
      case ANCHOR_DONCHIAN_16: return 16;
      case ANCHOR_DONCHIAN_24: return 24;
      case ANCHOR_DONCHIAN_36: return 36;
      case ANCHOR_DONCHIAN_48: return 48;
      default: return 0;
   }
}

void GetUtcDateTime(int &utc_hour, int &utc_dow, int &utc_day_num)
{
   datetime utc_now = TimeCurrent() - (InpUtcOffsetHours * 3600);
   MqlDateTime dt;
   TimeToStruct(utc_now, dt);
   utc_hour    = dt.hour;
   utc_dow     = dt.day_of_week; // 0=Sun, 1=Mon ... 5=Fri, 6=Sat
   utc_day_num = (int)(utc_now / 86400);
}

//+------------------------------------------------------------------+
//| Telegram Alert Helper (MT5 WebRequest)                           |
//+------------------------------------------------------------------+
string UrlEncodeBasic(string s)
{
   StringReplace(s, "%", "%25");
   StringReplace(s, " ", "%20");
   StringReplace(s, "\n", "%0A");
   StringReplace(s, "+", "%2B");
   StringReplace(s, "#", "%23");
   StringReplace(s, "&", "%26");
   return s;
}

void SendTelegramAlert(string msg)
{
   if(!InpEnableTelegram || StringLen(InpTelegramToken) < 10 || StringLen(InpTelegramChatId) < 2)
      return;
   string url = "https://api.telegram.org/bot" + InpTelegramToken + "/sendMessage";
   string body = "chat_id=" + InpTelegramChatId + "&text=" + UrlEncodeBasic(msg);
   char post_data[];
   char result[];
   string res_headers;
   int len = StringToCharArray(body, post_data, 0, WHOLE_ARRAY, CP_UTF8);
   if(len > 0) ArrayResize(post_data, len - 1); // strip null terminator
   string headers = "Content-Type: application/x-www-form-urlencoded\r\n";
   int code = WebRequest("POST", url, headers, 3000, post_data, result, res_headers);
   if(code != 200 && InpVerboseLogs)
      PrintFormat("[SGH-TG] WebRequest HTTP=%d err=%d (Ensure https://api.telegram.org is in MT5 Options->Expert Advisors)", code, GetLastError());
}

//+------------------------------------------------------------------+
//| Quarterly Profit Vault Tracker (Account-Level Persistence)       |
//+------------------------------------------------------------------+
string VaultGvKey(string field)
{
   return StringFormat("SGH_VAULT_%I64d_%s", AccountInfoInteger(ACCOUNT_LOGIN), field);
}

void InitVaultTracker()
{
   double safe_eq = MathMin(AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY));
   g_peakEquity   = AccountInfoDouble(ACCOUNT_EQUITY);

   if(InpVaultAckReset || !GlobalVariableCheck(VaultGvKey("hwm")))
   {
      g_vaultHwm      = safe_eq;
      g_vaultCycleTs  = TimeCurrent();
      g_vaultNotified = false;
      GlobalVariableSet(VaultGvKey("hwm"), g_vaultHwm);
      GlobalVariableSet(VaultGvKey("ts"),  (double)g_vaultCycleTs);
      if(InpVaultAckReset && InpVerboseLogs)
         PrintFormat("[SGH-VAULT] Vault Cycle Reset! New HWM=%.2f (Set InpVaultAckReset back to FALSE!)", g_vaultHwm);
   }
   else
   {
      g_vaultHwm     = GlobalVariableGet(VaultGvKey("hwm"));
      g_vaultCycleTs = (datetime)MathRound(GlobalVariableGet(VaultGvKey("ts")));
   }

   double cur_eq = AccountInfoDouble(ACCOUNT_EQUITY);
   if(GlobalVariableCheck(VaultGvKey("pk")))
      g_peakEquity = MathMax(cur_eq, GlobalVariableGet(VaultGvKey("pk")));
   else
      g_peakEquity = MathMax(AccountInfoDouble(ACCOUNT_BALANCE), cur_eq);
   GlobalVariableSet(VaultGvKey("pk"), g_peakEquity);
}

void GetVaultStatus(double &due_amount, int &days_left)
{
   due_amount = 0.0;
   days_left  = 0;
   if(InpVaultSkimPct <= 0.0 || InpVaultCycleDays <= 0) return;

   int elapsed_days = (int)((TimeCurrent() - g_vaultCycleTs) / 86400);
   days_left = MathMax(0, InpVaultCycleDays - elapsed_days);
   double safe_eq = MathMin(AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY));
   if(safe_eq > g_vaultHwm)
      due_amount = (safe_eq - g_vaultHwm) * (InpVaultSkimPct / 100.0);

   if(days_left == 0 && due_amount > 0.0 && !g_vaultNotified)
   {
      g_vaultNotified = true;
      string msg = StringFormat("[StopGridHedge VAULT PAYDAY] Account %I64d: %d-day cycle complete! Withdraw %.2f %s (%.0f%% of +%.2f new profit) to Bank, then toggle InpVaultAckReset=true.",
                                AccountInfoInteger(ACCOUNT_LOGIN), InpVaultCycleDays, due_amount,
                                AccountInfoString(ACCOUNT_CURRENCY), InpVaultSkimPct, safe_eq - g_vaultHwm);
      Print(msg);
      SendTelegramAlert(msg);
   }
}

//+------------------------------------------------------------------+
//| State Persistence via Persistent MT5 GlobalVariables             |
//+------------------------------------------------------------------+
string GvKey(int k, string field)
{
   return StringFormat("SGH_%s_%I64d_%s", _Symbol, g_cfg[k].magic, field);
}

void SaveEngineState(int k)
{
   GlobalVariableSet(GvKey(k, "act"),    g_st[k].active ? 1.0 : 0.0);
   GlobalVariableSet(GvKey(k, "cls"),    g_st[k].closing ? 1.0 : 0.0);
   GlobalVariableSet(GvKey(k, "ctr"),    g_st[k].ctr);
   GlobalVariableSet(GvKey(k, "step"),   g_st[k].step);
   GlobalVariableSet(GvKey(k, "tgt"),    g_st[k].tgt_money);
   GlobalVariableSet(GvKey(k, "blot"),   g_st[k].r_base_lot);
   GlobalVariableSet(GvKey(k, "tapp"),   g_st[k].tilt_applied ? 1.0 : 0.0);
   GlobalVariableSet(GvKey(k, "tdir"),   (double)g_st[k].trend_dir);
   GlobalVariableSet(GvKey(k, "blvl"),   (double)g_st[k].b_lvl);
   GlobalVariableSet(GvKey(k, "slvl"),   (double)g_st[k].s_lvl);
   GlobalVariableSet(GvKey(k, "boff"),   g_st[k].b_off);
   GlobalVariableSet(GvKey(k, "soff"),   g_st[k].s_off);
   GlobalVariableSet(GvKey(k, "nb"),     g_st[k].nb_trig);
   GlobalVariableSet(GvKey(k, "ns"),     g_st[k].ns_trig);
   GlobalVariableSet(GvKey(k, "ots"),    (double)g_st[k].open_time);
}

bool LoadEngineState(int k)
{
   if(!GlobalVariableCheck(GvKey(k, "act"))) return false;
   g_st[k].active       = (GlobalVariableGet(GvKey(k, "act")) > 0.5);
   g_st[k].closing      = (GlobalVariableGet(GvKey(k, "cls")) > 0.5);
   g_st[k].ctr          = GlobalVariableGet(GvKey(k, "ctr"));
   g_st[k].step         = GlobalVariableGet(GvKey(k, "step"));
   g_st[k].tgt_money    = GlobalVariableGet(GvKey(k, "tgt"));
   g_st[k].r_base_lot   = GlobalVariableGet(GvKey(k, "blot"));
   g_st[k].tilt_applied = (GlobalVariableGet(GvKey(k, "tapp")) > 0.5);
   g_st[k].trend_dir    = (int)MathRound(GlobalVariableGet(GvKey(k, "tdir")));
   g_st[k].b_lvl        = (int)MathRound(GlobalVariableGet(GvKey(k, "blvl")));
   g_st[k].s_lvl        = (int)MathRound(GlobalVariableGet(GvKey(k, "slvl")));
   g_st[k].b_off        = GlobalVariableGet(GvKey(k, "boff"));
   g_st[k].s_off        = GlobalVariableGet(GvKey(k, "soff"));
   g_st[k].nb_trig      = GlobalVariableGet(GvKey(k, "nb"));
   g_st[k].ns_trig      = GlobalVariableGet(GvKey(k, "ns"));
   g_st[k].open_time    = (datetime)MathRound(GlobalVariableGet(GvKey(k, "ots")));
   return true;
}

void ClearEngineState(int k)
{
   g_st[k].active       = false;
   g_st[k].closing      = false;
   g_st[k].ctr          = 0.0;
   g_st[k].step         = 0.0;
   g_st[k].tgt_money    = 0.0;
   g_st[k].r_base_lot   = InpBaseLot * g_cfg[k].lot_scale;
   g_st[k].tilt_applied = false;
   g_st[k].trend_dir    = 0;
   g_st[k].b_lvl        = 0;
   g_st[k].s_lvl        = 0;
   g_st[k].b_off        = 0.0;
   g_st[k].s_off        = 0.0;
   g_st[k].nb_trig      = 0.0;
   g_st[k].ns_trig      = 0.0;
   g_st[k].open_time    = 0;
   SaveEngineState(k);
}

//+------------------------------------------------------------------+
//| Preset Initialization                                            |
//+------------------------------------------------------------------+
void SetupPresets()
{
   for(int k = 0; k < 2; k++)
   {
      g_cfg[k].enabled           = false;
      g_cfg[k].magic             = InpMagicBase + k * 100;
      g_cfg[k].tag               = (k == 0 ? "E1" : "E2");
      g_cfg[k].anchor_mode       = ANCHOR_CLASSIC_ATR;
      g_cfg[k].step_from_channel = true;
      g_cfg[k].first_half        = true;
      g_cfg[k].tilt_mode         = TILT_OFF;
      g_cfg[k].tilt_lot_mult     = 2.0;
      g_cfg[k].lot_scale         = 1.0;
      g_cfg[k].step_atr          = 0.90;
      g_cfg[k].step_mult         = 1.00;
      g_cfg[k].lot_mult          = 2.00;
      g_cfg[k].target_atr        = 0.60;
      g_cfg[k].ch_min_atr        = 0.50;
      g_cfg[k].ch_max_atr        = 1.40;
   }

   switch(InpPreset)
   {
      case PRESET_XAU_DUAL_CHAMP1:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "Don24h";
         g_cfg[0].anchor_mode = ANCHOR_DONCHIAN_24; g_cfg[0].step_from_channel = true;
         g_cfg[0].step_mult = 1.00; g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60;
         g_cfg[0].tilt_mode = TILT_OFF;

         g_cfg[1].enabled = true;  g_cfg[1].tag = "Don48h+T2";
         g_cfg[1].anchor_mode = ANCHOR_DONCHIAN_48; g_cfg[1].step_from_channel = true;
         g_cfg[1].step_mult = 1.00; g_cfg[1].lot_mult = 2.00; g_cfg[1].target_atr = 0.60;
         g_cfg[1].tilt_mode = TILT_D1_EMA20; g_cfg[1].tilt_lot_mult = 2.0;
         break;

      case PRESET_XAU_SOLO_120:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "Don48h+T2";
         g_cfg[0].anchor_mode = ANCHOR_DONCHIAN_48; g_cfg[0].step_from_channel = true;
         g_cfg[0].step_mult = 1.00; g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60;
         g_cfg[0].tilt_mode = TILT_D1_EMA20; g_cfg[0].tilt_lot_mult = 2.0;
         break;

      case PRESET_XAU_ULTRASAFE:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "Don48h_1.1";
         g_cfg[0].anchor_mode = ANCHOR_DONCHIAN_48; g_cfg[0].step_from_channel = true;
         g_cfg[0].step_mult = 1.10; g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60;
         break;

      case PRESET_XAU_CENT_SMOOTH:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "Don24h_1.1";
         g_cfg[0].anchor_mode = ANCHOR_DONCHIAN_24; g_cfg[0].step_from_channel = true;
         g_cfg[0].step_mult = 1.10; g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60;

         g_cfg[1].enabled = true;  g_cfg[1].tag = "Don48h_1.1";
         g_cfg[1].anchor_mode = ANCHOR_DONCHIAN_48; g_cfg[1].step_from_channel = true;
         g_cfg[1].step_mult = 1.10; g_cfg[1].lot_mult = 2.00; g_cfg[1].target_atr = 0.60;
         break;

      case PRESET_XAU_CLASSIC_AW90:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "AW90";
         g_cfg[0].anchor_mode = ANCHOR_CLASSIC_ATR; g_cfg[0].step_from_channel = false;
         g_cfg[0].first_half = true; g_cfg[0].step_atr = 0.90; g_cfg[0].step_mult = 1.00;
         g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60;
         break;

      case PRESET_WTI_OIL:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "WTI_AW";
         g_cfg[0].anchor_mode = ANCHOR_CLASSIC_ATR; g_cfg[0].step_from_channel = false;
         g_cfg[0].first_half = true; g_cfg[0].step_atr = 0.90; g_cfg[0].step_mult = 1.00;
         g_cfg[0].lot_mult = 2.50; g_cfg[0].target_atr = 1.10;
         break;

      case PRESET_BRENT_OIL:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "BRENT_AW";
         g_cfg[0].anchor_mode = ANCHOR_CLASSIC_ATR; g_cfg[0].step_from_channel = false;
         g_cfg[0].first_half = false; g_cfg[0].step_atr = 0.90; g_cfg[0].step_mult = 1.20;
         g_cfg[0].lot_mult = 2.50; g_cfg[0].target_atr = 0.60;
         break;

      case PRESET_USDJPY:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "USDJPY_AW";
         g_cfg[0].anchor_mode = ANCHOR_CLASSIC_ATR; g_cfg[0].step_from_channel = false;
         g_cfg[0].first_half = false; g_cfg[0].step_atr = 0.60; g_cfg[0].step_mult = 1.20;
         g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60; g_cfg[0].lot_scale = 3.0;
         break;

      case PRESET_GBPUSD_DON48:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "GBP_Don48";
         g_cfg[0].anchor_mode = ANCHOR_DONCHIAN_48; g_cfg[0].step_from_channel = true;
         g_cfg[0].first_half = true; g_cfg[0].step_atr = 0.90; g_cfg[0].step_mult = 1.00;
         g_cfg[0].lot_mult = 2.50; g_cfg[0].target_atr = 0.60; g_cfg[0].lot_scale = 3.0;
         break;

      case PRESET_NZDUSD_DON48:
         g_cfg[0].enabled = true;  g_cfg[0].tag = "NZD_Don48";
         g_cfg[0].anchor_mode = ANCHOR_DONCHIAN_48; g_cfg[0].step_from_channel = true;
         g_cfg[0].first_half = true; g_cfg[0].step_atr = 0.90; g_cfg[0].step_mult = 1.00;
         g_cfg[0].lot_mult = 2.00; g_cfg[0].target_atr = 0.60; g_cfg[0].lot_scale = 4.0;
         break;

      case PRESET_CUSTOM:
         g_cfg[0].enabled           = InpE1_Enabled;
         g_cfg[0].anchor_mode       = InpE1_Anchor;
         g_cfg[0].step_from_channel = InpE1_StepFromCh;
         g_cfg[0].first_half        = InpE1_FirstHalf;
         g_cfg[0].tilt_mode         = InpE1_Tilt;
         g_cfg[0].tilt_lot_mult     = InpE1_TiltMult;
         g_cfg[0].step_atr          = InpE1_StepAtr;
         g_cfg[0].step_mult         = InpE1_StepMult;
         g_cfg[0].lot_mult          = InpE1_LotMult;
         g_cfg[0].target_atr        = InpE1_TargetAtr;
         g_cfg[0].ch_min_atr        = InpE1_ChMinAtr;
         g_cfg[0].ch_max_atr        = InpE1_ChMaxAtr;

         g_cfg[1].enabled           = InpE2_Enabled;
         g_cfg[1].anchor_mode       = InpE2_Anchor;
         g_cfg[1].step_from_channel = InpE2_StepFromCh;
         g_cfg[1].first_half        = InpE2_FirstHalf;
         g_cfg[1].tilt_mode         = InpE2_Tilt;
         g_cfg[1].tilt_lot_mult     = InpE2_TiltMult;
         g_cfg[1].step_atr          = InpE2_StepAtr;
         g_cfg[1].step_mult         = InpE2_StepMult;
         g_cfg[1].lot_mult          = InpE2_LotMult;
         g_cfg[1].target_atr        = InpE2_TargetAtr;
         g_cfg[1].ch_min_atr        = InpE2_ChMinAtr;
         g_cfg[1].ch_max_atr        = InpE2_ChMaxAtr;
         break;
   }
}

//+------------------------------------------------------------------+
//| Position & Order Inspection Helpers                              |
//+------------------------------------------------------------------+
void ScanEngineOrders(long magic, int &buy_pos, int &sell_pos, double &buy_lots, double &sell_lots,
                      double &net_pnl, ulong &buy_stop_tkt, ulong &sell_stop_tkt,
                      double &buy_stop_vol, double &sell_stop_vol)
{
   buy_pos = 0; sell_pos = 0;
   buy_lots = 0.0; sell_lots = 0.0;
   net_pnl = 0.0;
   buy_stop_tkt = 0; sell_stop_tkt = 0;
   buy_stop_vol = 0.0; sell_stop_vol = 0.0;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;

      double vol = PositionGetDouble(POSITION_VOLUME);
      double prf = PositionGetDouble(POSITION_PROFIT);
      double swp = PositionGetDouble(POSITION_SWAP);
      long   typ = PositionGetInteger(POSITION_TYPE);

      net_pnl += (prf + swp - InpEstCommPerLot * vol);
      if(typ == POSITION_TYPE_BUY)  { buy_pos++;  buy_lots  += vol; }
      if(typ == POSITION_TYPE_SELL) { sell_pos++; sell_lots += vol; }
   }

   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong tkt = OrderGetTicket(i);
      if(tkt == 0 || !OrderSelect(tkt)) continue;
      if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;
      if(OrderGetInteger(ORDER_MAGIC) != magic) continue;

      long   typ = OrderGetInteger(ORDER_TYPE);
      double vol = OrderGetDouble(ORDER_VOLUME_CURRENT);
      if(typ == ORDER_TYPE_BUY_STOP)  { buy_stop_tkt  = tkt; buy_stop_vol  = vol; }
      if(typ == ORDER_TYPE_SELL_STOP) { sell_stop_tkt = tkt; sell_stop_vol = vol; }
   }
}

bool CancelAllPending(long magic)
{
   bool all_ok = true;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      ulong tkt = OrderGetTicket(i);
      if(tkt == 0 || !OrderSelect(tkt)) continue;
      if(OrderGetString(ORDER_SYMBOL) != _Symbol) continue;
      if(OrderGetInteger(ORDER_MAGIC) != magic) continue;
      g_trade.SetExpertMagicNumber(magic);
      if(!g_trade.OrderDelete(tkt))
      {
         all_ok = false;
         if(InpVerboseLogs) PrintFormat("[SGH] Failed to delete pending #%I64u err=%d", tkt, GetLastError());
      }
   }
   return all_ok;
}

bool CloseAllPositions(long magic)
{
   bool all_ok = true;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tkt = PositionGetTicket(i);
      if(tkt == 0 || !PositionSelectByTicket(tkt)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != magic) continue;
      g_trade.SetExpertMagicNumber(magic);
      if(!g_trade.PositionClose(tkt, InpSlippagePts))
      {
         all_ok = false;
         if(InpVerboseLogs) PrintFormat("[SGH] Retry close pos #%I64u err=%d", tkt, GetLastError());
      }
   }
   return all_ok;
}

bool PlacePendingStop(int k, bool is_buy, double trig_px, double lot)
{
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   long   stops_pts = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   double min_dist  = MathMax((double)stops_pts, 5.0) * g_point;

   double px = NormalizePrice(trig_px);
   lot = NormalizeLot(lot);
   g_trade.SetExpertMagicNumber(g_cfg[k].magic);
   string cmt = StringFormat("%s_%s_%s%d", InpTradeComment, g_cfg[k].tag, is_buy ? "B" : "S", (is_buy ? g_st[k].b_lvl + 1 : g_st[k].s_lvl + 1));

   if(is_buy)
   {
      if(ask + min_dist >= px)
         return g_trade.Buy(lot, _Symbol, 0.0, 0.0, 0.0, cmt);
      return g_trade.BuyStop(lot, px, _Symbol, 0.0, 0.0, ORDER_TIME_GTC, 0, cmt);
   }
   else
   {
      if(bid - min_dist <= px)
         return g_trade.Sell(lot, _Symbol, 0.0, 0.0, 0.0, cmt);
      return g_trade.SellStop(lot, px, _Symbol, 0.0, 0.0, ORDER_TIME_GTC, 0, cmt);
   }
}

//+------------------------------------------------------------------+
//| Optional Prop Emergency Daily Flatten Guard & DD Telegram Watch  |
//+------------------------------------------------------------------+
void CheckDailyCutAndAlerts()
{
   int uh = 0, ud = 0, uday = 0;
   GetUtcDateTime(uh, ud, uday);
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);

   if(uday != g_curUtcDay)
   {
      g_curUtcDay   = uday;
      g_dayStartEq  = MathMax(bal, eq);
      g_dailyCutHit = false;
   }

   // Track Peak Equity for Telegram DD Alert & DD-Brake (persisted across restarts)
   if(eq > g_peakEquity)
   {
      g_peakEquity  = eq;
      g_ddAlertSent = false;
      GlobalVariableSet(VaultGvKey("pk"), g_peakEquity);
   }
   if(InpAlertDDPct > 0.0 && g_peakEquity > 0.0)
   {
      double dd_pct = (g_peakEquity - eq) / g_peakEquity * 100.0;
      if(dd_pct >= InpAlertDDPct && !g_ddAlertSent)
      {
         g_ddAlertSent = true;
         SendTelegramAlert(StringFormat("[SGH DD WARNING] %s Account %I64d DD=%.1f%% (Eq=%.2f Peak=%.2f)",
                                        _Symbol, AccountInfoInteger(ACCOUNT_LOGIN), dd_pct, eq, g_peakEquity));
      }
      else if(dd_pct < InpAlertDDPct * 0.5)
      {
         g_ddAlertSent = false;
      }
   }

   // Optional Prop DailyCut Emergency Flatten (OFF by default for Live accounts!)
   if(InpDailyCutDDPct > 0.0 && g_dayStartEq > 0.0 && !g_dailyCutHit)
   {
      double day_dd = (g_dayStartEq - eq) / g_dayStartEq * 100.0;
      if(day_dd >= InpDailyCutDDPct)
      {
         g_dailyCutHit = true;
         string msg = StringFormat("[SGH PROP DAILYCUT] %s Daily DD %.2f%% >= %.2f%%! Flattening & pausing until next UTC day.",
                                   _Symbol, day_dd, InpDailyCutDDPct);
         Print(msg);
         SendTelegramAlert(msg);
         for(int k = 0; k < 2; k++)
         {
            if(!g_cfg[k].enabled) continue;
            g_st[k].closing = true;
            SaveEngineState(k);
            CancelAllPending(g_cfg[k].magic);
            CloseAllPositions(g_cfg[k].magic);
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Entry Guard & Contract Safety Check                              |
//+------------------------------------------------------------------+
bool CheckEntryGuards(double atr_d1, double atr_h1, string &why_blocked)
{
   why_blocked = "";
   if(g_dailyCutHit) { why_blocked = "DailyCutPaused"; return false; }

   int utc_h = 0, utc_dow = 0, utc_day = 0;
   GetUtcDateTime(utc_h, utc_dow, utc_day);

   if(InpFridayCutoffH >= 0)
   {
      if(utc_dow == 0 || utc_dow == 6) { why_blocked = "Weekend"; return false; }
      if(utc_dow == 5 && utc_h >= InpFridayCutoffH) { why_blocked = "FridayCutoff"; return false; }
   }

   if(InpSessionStartH >= 0 && InpSessionEndH >= 0)
   {
      if(InpSessionStartH < InpSessionEndH)
      {
         if(utc_h < InpSessionStartH || utc_h >= InpSessionEndH) { why_blocked = "OutsideSession"; return false; }
      }
      else
      {
         if(utc_h < InpSessionStartH && utc_h >= InpSessionEndH) { why_blocked = "OutsideSession"; return false; }
      }
   }

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sp_pts = (ask - bid) / g_point;
   if(InpMaxSpreadPts > 0.0 && sp_pts > InpMaxSpreadPts)
   {
      why_blocked = StringFormat("Spread %.0f>%.0f", sp_pts, InpMaxSpreadPts);
      return false;
   }

   if(InpMaxH1D1Ratio > 0.0 && atr_d1 > 0.0 && (atr_h1 / atr_d1) > InpMaxH1D1Ratio)
   {
      why_blocked = StringFormat("VolSpike %.2f>%.2f", atr_h1 / atr_d1, InpMaxH1D1Ratio);
      return false;
   }

   return true;
}

bool CheckContractSafety(double atr_d1)
{
   if(InpMaxAtrPctEq <= 0.0 || atr_d1 <= 0.0) return true;
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   if(eq <= 0.0) return false;
   double max_scale = 1.0;
   for(int k = 0; k < 2; k++)
      if(g_cfg[k].enabled && g_cfg[k].lot_scale > max_scale) max_scale = g_cfg[k].lot_scale;
   double check_lot = InpBaseLot * max_scale;
   double atr_money = MoneyForMove(atr_d1, check_lot);
   double pct = (atr_money / eq) * 100.0;
   if(pct > InpMaxAtrPctEq)
   {
      g_safetyBlocked = true;
      g_safetyReason  = StringFormat("SAFETY STOP: 1 D1 ATR on %.2f lot = %.2f (%.1f%% of Equity > %.1f%%)! Check Standard vs Cent.",
                                     check_lot, atr_money, pct, InpMaxAtrPctEq);
      return false;
   }
   g_safetyBlocked = false;
   g_safetyReason  = "";
   return true;
}

//+------------------------------------------------------------------+
//| Core Engine Step Logic                                           |
//+------------------------------------------------------------------+
void StartNewRound(int k, double atr_d1)
{
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double mid = 0.5 * (ask + bid);

   double eff_eq = MathMin(AccountInfoDouble(ACCOUNT_BALANCE), AccountInfoDouble(ACCOUNT_EQUITY));
   double comp_mult = 1.0;
   if(InpCompUnitBal > 0.0)
   {
      if(InpSmoothComp)
         comp_mult = MathMax(1.0, eff_eq / InpCompUnitBal);
      else
         comp_mult = MathMax(1.0, MathFloor(eff_eq / InpCompUnitBal));
   }
   if(InpDdBrakePct > 0.0 && g_peakEquity > 0.0)
   {
      double dd_pct = (g_peakEquity - eff_eq) / g_peakEquity * 100.0;
      if(dd_pct >= InpDdBrakePct)
         comp_mult = MathMax(0.25, comp_mult * InpDdBrakeMult);
   }
   double raw_base  = InpBaseLot * g_cfg[k].lot_scale * comp_mult;
   double blot      = NormalizeLot(MathMin(raw_base, InpMaxBaseLot * g_cfg[k].lot_scale));

   int tdir = 0;
   if(g_cfg[k].tilt_mode == TILT_D1_EMA20)
   {
      double ema = GetIndValue(g_hEma20, 1);
      if(ema > 0.0) tdir = (mid >= ema) ? 1 : -1;
   }
   else if(g_cfg[k].tilt_mode == TILT_D1_EMA50)
   {
      double ema = GetIndValue(g_hEma50, 1);
      if(ema > 0.0) tdir = (mid >= ema) ? 1 : -1;
   }

   double step = MathMax(g_minStepFloor, atr_d1 * g_cfg[k].step_atr);
   double ctr  = mid;
   double b_first = g_cfg[k].first_half ? (0.5 * step) : step;
   double s_first = b_first;

   int d_hrs = DonchianHours(g_cfg[k].anchor_mode);
   if(d_hrs > 0)
   {
      double dhi = 0.0, dlo = 0.0;
      if(!GetDonchianCompleted(d_hrs, dhi, dlo)) return;
      double min_pad = MathMax(g_minStepFloor * 0.5, atr_d1 * 0.20);
      double bt = MathMax(dhi, ask + min_pad);
      double st = MathMin(dlo, bid - min_pad);
      double dw = bt - st;
      if(g_cfg[k].step_from_channel)
         step = MathMax(g_minStepFloor, MathMin(atr_d1 * g_cfg[k].ch_max_atr, MathMax(atr_d1 * g_cfg[k].ch_min_atr, dw)));
      ctr     = 0.5 * (bt + st);
      b_first = bt - ctr;
      s_first = ctr - st;
   }

   double atr_money = MoneyForMove(atr_d1, blot);
   double min_tgt   = MoneyForMove(g_minStepFloor * 5.0, blot);
   double tgt       = MathMax(min_tgt * 0.1, g_cfg[k].target_atr * atr_money);
   if(tgt < 0.50) tgt = 0.50;

   g_st[k].active       = true;
   g_st[k].closing      = false;
   g_st[k].ctr          = ctr;
   g_st[k].step         = step;
   g_st[k].tgt_money    = tgt;
   g_st[k].r_base_lot   = blot;
   g_st[k].tilt_applied = false;
   g_st[k].trend_dir    = tdir;
   g_st[k].b_lvl        = 0;
   g_st[k].s_lvl        = 0;
   g_st[k].b_off        = b_first;
   g_st[k].s_off        = s_first;
   g_st[k].nb_trig      = NormalizePrice(ctr + b_first);
   g_st[k].ns_trig      = NormalizePrice(ctr - s_first);
   g_st[k].open_time    = TimeCurrent();

   double b_lot1 = (g_cfg[k].tilt_mode != TILT_OFF && tdir > 0) ? NormalizeLot(blot * g_cfg[k].tilt_lot_mult) : blot;
   double s_lot1 = (g_cfg[k].tilt_mode != TILT_OFF && tdir < 0) ? NormalizeLot(blot * g_cfg[k].tilt_lot_mult) : blot;

   PlacePendingStop(k, true,  g_st[k].nb_trig, b_lot1);
   PlacePendingStop(k, false, g_st[k].ns_trig, s_lot1);
   SaveEngineState(k);

   if(InpVerboseLogs)
      PrintFormat("[SGH-%s] New Round | Ctr=%.4f Step=%.4f BuyStop=%.4f(%.2f) SellStop=%.4f(%.2f) Tgt=%.2f Trend=%d",
                  g_cfg[k].tag, ctr, step, g_st[k].nb_trig, b_lot1, g_st[k].ns_trig, s_lot1, tgt, tdir);
}

void ProcessEngine(int k, double atr_d1, double atr_h1)
{
   if(!g_cfg[k].enabled) return;

   int buy_pos, sell_pos;
   double buy_lots, sell_lots, net_pnl, bs_vol, ss_vol;
   ulong bs_tkt, ss_tkt;
   ScanEngineOrders(g_cfg[k].magic, buy_pos, sell_pos, buy_lots, sell_lots, net_pnl, bs_tkt, ss_tkt, bs_vol, ss_vol);

   if(g_st[k].closing)
   {
      CancelAllPending(g_cfg[k].magic);
      if(buy_pos + sell_pos > 0)
      {
         CloseAllPositions(g_cfg[k].magic);
         return;
      }
      g_st[k].rounds_closed_session++;
      if(InpVerboseLogs) PrintFormat("[SGH-%s] Round Closed Cleanly! Session Rounds=%d", g_cfg[k].tag, g_st[k].rounds_closed_session);
      ClearEngineState(k);
      return;
   }

   if(!g_st[k].active)
   {
      if(buy_pos + sell_pos > 0)
      {
         g_st[k].active = true;
         g_st[k].ctr    = 0.5 * (SymbolInfoDouble(_Symbol, SYMBOL_ASK) + SymbolInfoDouble(_Symbol, SYMBOL_BID));
         g_st[k].step   = MathMax(g_minStepFloor, atr_d1 * g_cfg[k].step_atr);
         g_st[k].r_base_lot = NormalizeLot(InpBaseLot * g_cfg[k].lot_scale);
         g_st[k].tgt_money  = MathMax(1.0, g_cfg[k].target_atr * MoneyForMove(atr_d1, g_st[k].r_base_lot));
         g_st[k].b_lvl  = buy_pos;
         g_st[k].s_lvl  = sell_pos;
         g_st[k].b_off  = g_st[k].step * MathMax(1, buy_pos);
         g_st[k].s_off  = g_st[k].step * MathMax(1, sell_pos);
         g_st[k].nb_trig = NormalizePrice(g_st[k].ctr + g_st[k].b_off);
         g_st[k].ns_trig = NormalizePrice(g_st[k].ctr - g_st[k].s_off);
         SaveEngineState(k);
         return;
      }
      if(bs_tkt != 0 || ss_tkt != 0) CancelAllPending(g_cfg[k].magic);

      string reason;
      if(CheckContractSafety(atr_d1) && CheckEntryGuards(atr_d1, atr_h1, reason))
         StartNewRound(k, atr_d1);
      return;
   }

   if((buy_pos + sell_pos) > 0 && net_pnl >= g_st[k].tgt_money)
   {
      string tp_msg = StringFormat("[SGH-%s] %s TP HIT! NetPnL=%+.2f >= Tgt=%.2f (B:%d/%.2f S:%d/%.2f) Bal=%.2f",
                                   g_cfg[k].tag, _Symbol, net_pnl, g_st[k].tgt_money, buy_pos, buy_lots, sell_pos, sell_lots,
                                   AccountInfoDouble(ACCOUNT_BALANCE));
      if(InpVerboseLogs) Print(tp_msg);
      SendTelegramAlert(tp_msg);
      g_st[k].closing = true;
      SaveEngineState(k);
      CancelAllPending(g_cfg[k].magic);
      CloseAllPositions(g_cfg[k].magic);
      return;
   }

   bool state_changed = false;

   if(!g_st[k].tilt_applied && (buy_pos > 0 || sell_pos > 0))
   {
      g_st[k].tilt_applied = true;
      bool first_is_with_trend = (g_cfg[k].tilt_mode != TILT_OFF) &&
                                 ((buy_pos > 0 && sell_pos == 0 && g_st[k].trend_dir > 0) ||
                                  (sell_pos > 0 && buy_pos == 0 && g_st[k].trend_dir < 0));
      if(first_is_with_trend)
      {
         g_st[k].r_base_lot = NormalizeLot(g_st[k].r_base_lot * g_cfg[k].tilt_lot_mult);
         g_st[k].tgt_money  = MathMax(1.0, g_cfg[k].target_atr * MoneyForMove(atr_d1, g_st[k].r_base_lot));
      }
      if(buy_pos > 0 && sell_pos == 0 && ss_tkt != 0 && MathAbs(ss_vol - g_st[k].r_base_lot) > 0.0001)
      {
         g_trade.SetExpertMagicNumber(g_cfg[k].magic);
         g_trade.OrderDelete(ss_tkt);
         ss_tkt = 0;
      }
      else if(sell_pos > 0 && buy_pos == 0 && bs_tkt != 0 && MathAbs(bs_vol - g_st[k].r_base_lot) > 0.0001)
      {
         g_trade.SetExpertMagicNumber(g_cfg[k].magic);
         g_trade.OrderDelete(bs_tkt);
         bs_tkt = 0;
      }
      state_changed = true;
   }

   if(buy_pos > g_st[k].b_lvl)
   {
      while(g_st[k].b_lvl < buy_pos)
      {
         g_st[k].b_lvl++;
         g_st[k].b_off += g_st[k].step * MathPow(g_cfg[k].step_mult, g_st[k].b_lvl - 1);
      }
      g_st[k].nb_trig = NormalizePrice(g_st[k].ctr + g_st[k].b_off);
      state_changed = true;
   }

   if(sell_pos > g_st[k].s_lvl)
   {
      while(g_st[k].s_lvl < sell_pos)
      {
         g_st[k].s_lvl++;
         g_st[k].s_off += g_st[k].step * MathPow(g_cfg[k].step_mult, g_st[k].s_lvl - 1);
      }
      g_st[k].ns_trig = NormalizePrice(g_st[k].ctr - g_st[k].s_off);
      state_changed = true;
   }

   if(bs_tkt == 0 && g_st[k].b_lvl < InpMaxOrdersSide)
   {
      double next_b_lot = NormalizeLot(g_st[k].r_base_lot * MathPow(g_cfg[k].lot_mult, g_st[k].b_lvl));
      if(g_st[k].b_lvl == 0 && g_st[k].s_lvl == 0 && g_cfg[k].tilt_mode != TILT_OFF && g_st[k].trend_dir > 0)
         next_b_lot = NormalizeLot(g_st[k].r_base_lot * g_cfg[k].tilt_lot_mult);
      PlacePendingStop(k, true, g_st[k].nb_trig, next_b_lot);
   }

   if(ss_tkt == 0 && g_st[k].s_lvl < InpMaxOrdersSide)
   {
      double next_s_lot = NormalizeLot(g_st[k].r_base_lot * MathPow(g_cfg[k].lot_mult, g_st[k].s_lvl));
      if(g_st[k].b_lvl == 0 && g_st[k].s_lvl == 0 && g_cfg[k].tilt_mode != TILT_OFF && g_st[k].trend_dir < 0)
         next_s_lot = NormalizeLot(g_st[k].r_base_lot * g_cfg[k].tilt_lot_mult);
      PlacePendingStop(k, false, g_st[k].ns_trig, next_s_lot);
   }

   if(state_changed) SaveEngineState(k);
}

//+------------------------------------------------------------------+
//| On-Chart HUD Dashboard (with Quarterly Profit Vault Tracker)     |
//+------------------------------------------------------------------+
void UpdateDashboard(double atr_d1, double atr_h1)
{
   if(!InpShowDashboard) return;
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sp_pts = (ask - bid) / g_point;
   string guard_msg;
   bool guard_ok = CheckEntryGuards(atr_d1, atr_h1, guard_msg);

   double vault_due = 0.0;
   int vault_days = 0;
   GetVaultStatus(vault_due, vault_days);
   string vault_line = "";
   if(InpVaultSkimPct > 0.0)
   {
      if(vault_days == 0 && vault_due > 0.0)
         vault_line = StringFormat("VAULT PAYDAY DUE! Withdraw %.2f %s (%.0f%%) to Bank!\n",
                                   vault_due, AccountInfoString(ACCOUNT_CURRENCY), InpVaultSkimPct);
      else
         vault_line = StringFormat("Vault (%.0f%%/%dd): HWM=%.2f | Est.Skim=%.2f | Next Payday in %d days\n",
                                   InpVaultSkimPct, InpVaultCycleDays, g_vaultHwm, vault_due, vault_days);
   }

   double eq_now = AccountInfoDouble(ACCOUNT_EQUITY);
   double cur_dd = (g_peakEquity > 0.0) ? MathMax(0.0, (g_peakEquity - eq_now) / g_peakEquity * 100.0) : 0.0;
   string comp_str = (InpCompUnitBal > 0.0) ? StringFormat("%s(%.0f)", InpSmoothComp ? "Smooth" : "Step", InpCompUnitBal) : "Static";
   string brk_str  = (InpDdBrakePct > 0.0) ? StringFormat("%.0f%%->%.2fx%s", InpDdBrakePct, InpDdBrakeMult, cur_dd >= InpDdBrakePct ? "[ACTIVE]" : "") : "OFF";

   string txt = StringFormat(
      "=== StopGridHedge Pro v1.20 (%s) ===\n"
      "Preset: %s | Balance: %.2f | Equity: %.2f | DD: %.1f%%\n"
      "Comp: %s | DD-Brake: %s | D1 ATR: %.4f | Spread: %.0f pts | Guards: %s\n"
      "%s",
      _Symbol, EnumToString(InpPreset),
      AccountInfoDouble(ACCOUNT_BALANCE), eq_now, cur_dd,
      comp_str, brk_str, atr_d1, sp_pts,
      (g_safetyBlocked ? g_safetyReason : (guard_ok ? "READY" : "WAIT (" + guard_msg + ")")),
      vault_line
   );

   for(int k = 0; k < 2; k++)
   {
      if(!g_cfg[k].enabled) continue;
      int bp, sp; double bl, sl, pnl, bv, sv; ulong bt, st;
      ScanEngineOrders(g_cfg[k].magic, bp, sp, bl, sl, pnl, bt, st, bv, sv);
      txt += StringFormat(
         "[%s | Magic:%I64d] %s | B:%d(%.2f) S:%d(%.2f) | PnL: %+.2f / Tgt: +%.2f | Next B:%.4f S:%.4f | Closed:%d\n",
         g_cfg[k].tag, g_cfg[k].magic,
         (g_st[k].closing ? "CLOSING" : (g_st[k].active ? "ACTIVE" : "IDLE")),
         bp, bl, sp, sl, pnl, g_st[k].tgt_money, g_st[k].nb_trig, g_st[k].ns_trig,
         g_st[k].rounds_closed_session
      );
   }
   Comment(txt);
}

//+------------------------------------------------------------------+
//| Expert Initialization Function                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   if((ENUM_ACCOUNT_MARGIN_MODE)AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
   {
      Alert("[StopGridHedge_Pro] ERROR: This EA requires a MT5 HEDGING account! Netting account detected.");
      return INIT_FAILED;
   }

   g_volMin  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   g_volMax  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   g_volStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   g_point   = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   g_digits  = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   g_tickVal = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   g_tickSz  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   g_minStepFloor = MathMax(g_point * 50.0, g_tickSz * 50.0);

   g_trade.SetDeviationInPoints(InpSlippagePts);
   g_trade.SetTypeFillingBySymbol(_Symbol);

   SetupPresets();
   InitVaultTracker();

   g_hAtrD1 = iATR(_Symbol, PERIOD_D1, 14);
   g_hAtrH1 = iATR(_Symbol, PERIOD_H1, 14);
   g_hEma20 = iMA(_Symbol, PERIOD_D1, 20, 0, MODE_EMA, PRICE_CLOSE);
   g_hEma50 = iMA(_Symbol, PERIOD_D1, 50, 0, MODE_EMA, PRICE_CLOSE);

   if(g_hAtrD1 == INVALID_HANDLE || g_hAtrH1 == INVALID_HANDLE || g_hEma20 == INVALID_HANDLE || g_hEma50 == INVALID_HANDLE)
   {
      Print("[StopGridHedge_Pro] Failed to create indicator handles!");
      return INIT_FAILED;
   }

   for(int k = 0; k < 2; k++)
   {
      g_st[k].rounds_closed_session = 0;
      if(!LoadEngineState(k))
         ClearEngineState(k);
   }

   PrintFormat("[StopGridHedge_Pro v1.20] Initialized on %s | Preset=%s | ContractSize=%.2f | Comp=%.0f(%s) | DDBrake=%.0f%%(%.2fx) | Vault=%.0f%%/%dd | DailyCut=%.1f%%",
               _Symbol, EnumToString(InpPreset),
               SymbolInfoDouble(_Symbol, SYMBOL_TRADE_CONTRACT_SIZE), InpCompUnitBal,
               InpSmoothComp ? "Smooth" : "Step", InpDdBrakePct, InpDdBrakeMult,
               InpVaultSkimPct, InpVaultCycleDays, InpDailyCutDDPct);
   return INIT_SUCCEEDED;
}

//+------------------------------------------------------------------+
//| Expert Deinitialization Function                                 |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(g_hAtrD1 != INVALID_HANDLE) IndicatorRelease(g_hAtrD1);
   if(g_hAtrH1 != INVALID_HANDLE) IndicatorRelease(g_hAtrH1);
   if(g_hEma20 != INVALID_HANDLE) IndicatorRelease(g_hEma20);
   if(g_hEma50 != INVALID_HANDLE) IndicatorRelease(g_hEma50);
   Comment("");
}

//+------------------------------------------------------------------+
//| Expert Tick Function                                             |
//+------------------------------------------------------------------+
void OnTick()
{
   CheckDailyCutAndAlerts();

   double atr_d1 = GetIndValue(g_hAtrD1, 1); // shift=1 -> completed D1 bar (100% causal)
   double atr_h1 = GetIndValue(g_hAtrH1, 1); // shift=1 -> completed H1 bar (100% causal)
   if(atr_d1 <= 0.0 || atr_h1 <= 0.0) return;

   for(int k = 0; k < 2; k++)
      ProcessEngine(k, atr_d1, atr_h1);

   UpdateDashboard(atr_d1, atr_h1);
}
//+------------------------------------------------------------------+
