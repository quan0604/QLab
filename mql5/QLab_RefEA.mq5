//+------------------------------------------------------------------+
//|                                                   QLab_RefEA.mq5 |
//|   Reference EA for V0 Parity Check ONLY (Strategy Tester only)   |
//|   Single fixed config: donchian|none|none|both|M15|1.5|1.5       |
//+------------------------------------------------------------------+
#property copyright "QLab"
#property version   "1.00"
#property strict

#include <Trade/Trade.mqh>

input int    InpBrokerUtcOffsetHours = 0;       // Broker server time minus UTC (hours)
input double InpLots                 = 0.01;    // Fixed lot size (Tester only)
input string InpOutputCsv            = "qlab_ref_ea.csv";
input long   InpMagic                = 202607;

#define DONCHIAN_N   20
#define ATR_N        14
#define SL_MULT      1.5
#define TP_MULT      1.5
#define EXIT_UTC_HR  20
#define MAX_PER_DAY  2

CTrade   g_trade;
datetime g_last_bar_time = 0;
int      g_current_utc_day = -1;
int      g_trades_today = 0;
int      g_file_handle = INVALID_HANDLE;

// Active position tracking for CSV export
ulong    g_pos_ticket = 0;
int      g_pos_dir = 0;
datetime g_pos_entry_utc = 0;
double   g_pos_entry = 0.0;
double   g_pos_sl = 0.0;
double   g_pos_tp = 0.0;

//+------------------------------------------------------------------+
//| Helper: UTC conversion and DST boundaries (UK / US)              |
//+------------------------------------------------------------------+
datetime BrokerToUtc(datetime broker_time)
{
   return broker_time - InpBrokerUtcOffsetHours * 3600;
}

int UtcDayKey(datetime utc_time)
{
   MqlDateTime dt;
   TimeToStruct(utc_time, dt);
   return dt.year * 10000 + dt.mon * 100 + dt.day;
}

int DayOfWeekForDate(int year, int mon, int day)
{
   MqlDateTime dt;
   dt.year = year; dt.mon = mon; dt.day = day;
   dt.hour = 12; dt.min = 0; dt.sec = 0;
   datetime t = StructToTime(dt);
   TimeToStruct(t, dt);
   return dt.day_of_week; // 0 = Sunday
}

int NthSunday(int year, int mon, int n)
{
   int dow1 = DayOfWeekForDate(year, mon, 1);
   int first_sun = 1 + ((7 - dow1) % 7);
   return first_sun + 7 * (n - 1);
}

int LastSunday(int year, int mon)
{
   int days_in_mon = 31;
   if(mon == 4 || mon == 6 || mon == 9 || mon == 11) days_in_mon = 30;
   else if(mon == 2) days_in_mon = ((year % 4 == 0 && year % 100 != 0) || (year % 400 == 0)) ? 29 : 28;
   int dow_last = DayOfWeekForDate(year, mon, days_in_mon);
   return days_in_mon - dow_last;
}

bool IsUkDst(datetime utc_time)
{
   MqlDateTime dt;
   TimeToStruct(utc_time, dt);
   int start_sun = LastSunday(dt.year, 3);
   int end_sun   = LastSunday(dt.year, 10);
   if(dt.mon < 3 || dt.mon > 10) return false;
   if(dt.mon > 3 && dt.mon < 10) return true;
   if(dt.mon == 3) return (dt.day > start_sun) || (dt.day == start_sun && dt.hour >= 1);
   return (dt.day < end_sun) || (dt.day == end_sun && dt.hour < 1);
}

bool IsUsDst(datetime utc_time)
{
   MqlDateTime dt;
   TimeToStruct(utc_time, dt);
   int start_sun = NthSunday(dt.year, 3, 2);
   int end_sun   = NthSunday(dt.year, 11, 1);
   if(dt.mon < 3 || dt.mon > 11) return false;
   if(dt.mon > 3 && dt.mon < 11) return true;
   if(dt.mon == 3) return (dt.day > start_sun) || (dt.day == start_sun && dt.hour >= 7);
   return (dt.day < end_sun) || (dt.day == end_sun && dt.hour < 6);
}

// Session "both" = [08:00 Europe/London, 13:00 America/New_York)
bool InSessionBoth(datetime utc_time)
{
   MqlDateTime dt;
   TimeToStruct(utc_time, dt);
   int utc_min = dt.hour * 60 + dt.min;

   int lon_offset = IsUkDst(utc_time) ? 1 : 0;
   int ny_offset  = IsUsDst(utc_time) ? -4 : -5;

   int lon_min = utc_min + lon_offset * 60;
   int ny_min  = utc_min + ny_offset * 60;

   return (lon_min >= 8 * 60) && (ny_min < 13 * 60);
}

//+------------------------------------------------------------------+
//| Wilder ATR(14) on closed M15 bars (index 0 = shift 1)            |
//+------------------------------------------------------------------+
double CalcWilderAtr14(int warmup_bars = 200)
{
   MqlRates rates[];
   ArraySetAsSeries(rates, false);
   int copied = CopyRates(_Symbol, PERIOD_M15, 1, warmup_bars, rates);
   if(copied < ATR_N) return 0.0;

   double tr_sum = rates[0].high - rates[0].low;
   for(int i = 1; i < ATR_N; i++)
   {
      double hl = rates[i].high - rates[i].low;
      double hc = MathAbs(rates[i].high - rates[i - 1].close);
      double lc = MathAbs(rates[i].low - rates[i - 1].close);
      tr_sum += MathMax(hl, MathMax(hc, lc));
   }
   double atr = tr_sum / ATR_N;

   for(int i = ATR_N; i < copied; i++)
   {
      double hl = rates[i].high - rates[i].low;
      double hc = MathAbs(rates[i].high - rates[i - 1].close);
      double lc = MathAbs(rates[i].low - rates[i - 1].close);
      double tr = MathMax(hl, MathMax(hc, lc));
      atr = (atr * (ATR_N - 1) + tr) / ATR_N;
   }
   return atr;
}

//+------------------------------------------------------------------+
//| CSV logging                                                      |
//+------------------------------------------------------------------+
string FormatUtc(datetime utc_time)
{
   return TimeToString(utc_time, TIME_DATE | TIME_SECONDS);
}

void FlushClosedPositionIfNeeded()
{
   if(g_pos_ticket == 0) return;
   if(PositionSelectByTicket(g_pos_ticket)) return;

   double exit_price = 0.0;
   datetime exit_utc = BrokerToUtc(TimeCurrent());

   if(HistorySelectByPosition(g_pos_ticket))
   {
      int deals = HistoryDealsTotal();
      for(int i = deals - 1; i >= 0; i--)
      {
         ulong deal_ticket = HistoryDealGetTicket(i);
         if(deal_ticket == 0) continue;
         long entry_type = HistoryDealGetInteger(deal_ticket, DEAL_ENTRY);
         if(entry_type == DEAL_ENTRY_OUT || entry_type == DEAL_ENTRY_INOUT)
         {
            exit_price = HistoryDealGetDouble(deal_ticket, DEAL_PRICE);
            exit_utc   = BrokerToUtc((datetime)HistoryDealGetInteger(deal_ticket, DEAL_TIME));
            break;
         }
      }
   }

   if(g_file_handle != INVALID_HANDLE)
   {
      string dir_str = (g_pos_dir > 0) ? "1" : "-1";
      FileWrite(
         g_file_handle,
         FormatUtc(g_pos_entry_utc),
         dir_str,
         DoubleToString(g_pos_entry, _Digits),
         DoubleToString(g_pos_sl, _Digits),
         DoubleToString(g_pos_tp, _Digits),
         FormatUtc(exit_utc),
         DoubleToString(exit_price, _Digits)
      );
      FileFlush(g_file_handle);
   }

   g_pos_ticket = 0;
   g_pos_dir = 0;
}

//+------------------------------------------------------------------+
//| Expert initialization                                            |
//+------------------------------------------------------------------+
int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER))
   {
      Print("QLab_RefEA is strictly for Strategy Tester V0 parity check only.");
      return INIT_FAILED;
   }

   g_trade.SetExpertMagicNumber(InpMagic);
   g_file_handle = FileOpen(InpOutputCsv, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(g_file_handle == INVALID_HANDLE)
   {
      Print("Failed to open output CSV: ", InpOutputCsv);
      return INIT_FAILED;
   }
   FileWrite(g_file_handle, "entry_time_utc", "direction", "entry", "sl", "tp", "exit_time_utc", "exit");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   FlushClosedPositionIfNeeded();
   if(g_file_handle != INVALID_HANDLE)
   {
      FileClose(g_file_handle);
      g_file_handle = INVALID_HANDLE;
   }
}

void OnTick()
{
   FlushClosedPositionIfNeeded();

   datetime now_utc = BrokerToUtc(TimeCurrent());
   MqlDateTime dt_utc;
   TimeToStruct(now_utc, dt_utc);

   int day_key = UtcDayKey(now_utc);
   if(day_key != g_current_utc_day)
   {
      g_current_utc_day = day_key;
      g_trades_today = 0;
   }

   // Force close at 20:00 UTC
   if(g_pos_ticket != 0 && dt_utc.hour >= EXIT_UTC_HR)
   {
      if(PositionSelectByTicket(g_pos_ticket))
         g_trade.PositionClose(g_pos_ticket);
      FlushClosedPositionIfNeeded();
      return;
   }

   // Evaluate signals once per new M15 bar
   datetime bar_time = iTime(_Symbol, PERIOD_M15, 0);
   if(bar_time == 0 || bar_time == g_last_bar_time) return;
   g_last_bar_time = bar_time;

   if(g_pos_ticket != 0) return;
   if(g_trades_today >= MAX_PER_DAY) return;
   if(dt_utc.hour >= EXIT_UTC_HR) return;

   datetime entry_utc = BrokerToUtc(bar_time);
   if(!InSessionBoth(entry_utc)) return;

   // Donchian(20) on closed bar shift=1 vs previous 20 bars shift=2..21
   double prev_close = iClose(_Symbol, PERIOD_M15, 1);
   double max_hi = -1e18;
   double min_lo =  1e18;
   for(int s = 2; s <= DONCHIAN_N + 1; s++)
   {
      double h = iHigh(_Symbol, PERIOD_M15, s);
      double l = iLow(_Symbol, PERIOD_M15, s);
      if(h > max_hi) max_hi = h;
      if(l < min_lo) min_lo = l;
   }

   int dir = 0;
   if(prev_close > max_hi) dir = 1;
   else if(prev_close < min_lo) dir = -1;
   if(dir == 0) return;

   double atr14 = CalcWilderAtr14(200);
   if(atr14 <= 0.0) return;

   double sl_dist = SL_MULT * atr14;
   double tp_dist = TP_MULT * sl_dist;

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   bool ok = false;
   double entry_price = 0.0, sl = 0.0, tp = 0.0;
   if(dir > 0)
   {
      entry_price = ask;
      sl = NormalizeDouble(entry_price - sl_dist, _Digits);
      tp = NormalizeDouble(entry_price + tp_dist, _Digits);
      ok = g_trade.Buy(InpLots, _Symbol, entry_price, sl, tp, "QLab_RefEA");
   }
   else
   {
      entry_price = bid;
      sl = NormalizeDouble(entry_price + sl_dist, _Digits);
      tp = NormalizeDouble(entry_price - tp_dist, _Digits);
      ok = g_trade.Sell(InpLots, _Symbol, entry_price, sl, tp, "QLab_RefEA");
   }

   if(ok)
   {
      ulong deal = g_trade.ResultDeal();
      ulong pos_id = HistoryDealSelect(deal) ? (ulong)HistoryDealGetInteger(deal, DEAL_POSITION_ID) : g_trade.ResultOrder();
      g_pos_ticket    = pos_id;
      g_pos_dir       = dir;
      g_pos_entry_utc = entry_utc;
      g_pos_entry     = g_trade.ResultPrice() > 0.0 ? g_trade.ResultPrice() : entry_price;
      g_pos_sl        = sl;
      g_pos_tp        = tp;
      g_trades_today++;
   }
}
//+------------------------------------------------------------------+
