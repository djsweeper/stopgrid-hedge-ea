import ctypes
import os
import numpy as np

LIB_PATH = "/home/antigravity/xauusd_grid_martingale/libgrid_engine.so"
BIN_PATH = "/home/antigravity/xauusd_grid_martingale/data/xauusd_m1_prepped.bin"
META_PATH = "/home/antigravity/xauusd_grid_martingale/data/xauusd_m1_meta.npz"


class GridConfig(ctypes.Structure):
    _fields_ = [
        ("start_idx", ctypes.c_int32),
        ("end_idx", ctypes.c_int32),
        ("dir_mode", ctypes.c_int32),
        ("step_mode", ctypes.c_int32),
        ("sl_mode", ctypes.c_int32),
        ("max_levels", ctypes.c_int32),
        ("cooldown_bars", ctypes.c_int32),
        ("tp_mode", ctypes.c_int32),
        ("dynamic_lot", ctypes.c_int32),
        ("_pad", ctypes.c_int32),
        ("initial_balance", ctypes.c_double),
        ("base_lot", ctypes.c_double),
        ("step_val", ctypes.c_double),
        ("step_mult", ctypes.c_double),
        ("lot_mult", ctypes.c_double),
        ("tp_ratio", ctypes.c_double),
        ("sl_pct", ctypes.c_double),
        ("leverage", ctypes.c_double),
        ("stopout_level", ctypes.c_double),
        ("comm_per_lot", ctypes.c_double),
        ("swap_long_annual", ctypes.c_double),
        ("swap_short_annual", ctypes.c_double),
    ]


class GridResult(ctypes.Structure):
    _fields_ = [
        ("blown", ctypes.c_int32),
        ("blown_bar", ctypes.c_int32),
        ("blown_ts", ctypes.c_int64),
        ("final_balance", ctypes.c_double),
        ("final_equity", ctypes.c_double),
        ("total_return_pct", ctypes.c_double),
        ("cagr_pct", ctypes.c_double),
        ("max_dd_pct", ctypes.c_double),
        ("max_dd_usd", ctypes.c_double),
        ("calmar", ctypes.c_double),
        ("ret_to_dd", ctypes.c_double),
        ("daily_sharpe", ctypes.c_double),
        ("daily_sortino", ctypes.c_double),
        ("total_comm", ctypes.c_double),
        ("total_swap", ctypes.c_double),
        ("gross_trading_pnl", ctypes.c_double),
        ("total_baskets_closed", ctypes.c_int32),
        ("total_trades", ctypes.c_int32),
        ("sl_triggers", ctypes.c_int32),
        ("max_level_buy", ctypes.c_int32),
        ("max_level_sell", ctypes.c_int32),
        ("max_open_lots", ctypes.c_double),
        ("max_stuck_days", ctypes.c_double),
        ("min_margin_level_pct", ctypes.c_double),
    ]


class GridEngine:
    def __init__(self, lib_path=LIB_PATH, bin_path=BIN_PATH, meta_path=META_PATH):
        self.lib = ctypes.CDLL(lib_path)
        self.lib.load_data.argtypes = [ctypes.c_char_p]
        self.lib.load_data.restype = ctypes.c_int

        self.lib.run_batch.argtypes = [
            ctypes.POINTER(GridConfig),
            ctypes.POINTER(GridResult),
            ctypes.c_int32,
        ]
        self.lib.run_batch.restype = None

        self.lib.run_single_detailed.argtypes = [
            ctypes.POINTER(GridConfig),
            ctypes.POINTER(GridResult),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_int32),
        ]
        self.lib.run_single_detailed.restype = None

        rc = self.lib.load_data(bin_path.encode("utf-8"))
        if rc != 0:
            raise RuntimeError(f"load_data failed with code {rc}")

        meta = np.load(meta_path)
        self.n_bars = int(meta["n_bars"])
        self.n_days = int(meta["n_days"])
        self.oos_start_idx = int(meta["oos_start_idx"])
        self.unique_day_sec = meta["unique_day_sec"]

    def make_config(
        self,
        start_idx=0,
        end_idx=None,
        dir_mode=0,
        step_mode=2,
        sl_mode=0,
        max_levels=0,
        cooldown_bars=1440,
        tp_mode=0,
        dynamic_lot=0,
        initial_balance=10000.0,
        base_lot=0.01,
        step_val=1.0,
        step_mult=1.0,
        lot_mult=1.3,
        tp_ratio=1.0,
        sl_pct=0.0,
        leverage=500.0,
        stopout_level=0.50,
        comm_per_lot=7.0,
        swap_long_annual=0.045,
        swap_short_annual=0.005,
    ):
        if end_idx is None:
            end_idx = self.n_bars
        return GridConfig(
            start_idx=start_idx,
            end_idx=end_idx,
            dir_mode=dir_mode,
            step_mode=step_mode,
            sl_mode=sl_mode,
            max_levels=max_levels,
            cooldown_bars=cooldown_bars,
            tp_mode=tp_mode,
            dynamic_lot=dynamic_lot,
            _pad=0,
            initial_balance=initial_balance,
            base_lot=base_lot,
            step_val=step_val,
            step_mult=step_mult,
            lot_mult=lot_mult,
            tp_ratio=tp_ratio,
            sl_pct=sl_pct,
            leverage=leverage,
            stopout_level=stopout_level,
            comm_per_lot=comm_per_lot,
            swap_long_annual=swap_long_annual,
            swap_short_annual=swap_short_annual,
        )

    def run_batch(self, configs):
        n = len(configs)
        arr_cfg = (GridConfig * n)(*configs)
        arr_res = (GridResult * n)()
        self.lib.run_batch(arr_cfg, arr_res, n)
        return [self._res_to_dict(arr_res[i]) for i in range(n)]

    def run_detailed(self, cfg):
        res = GridResult()
        daily_eq = np.zeros(self.n_days + 5, dtype=np.float64)
        daily_bal = np.zeros(self.n_days + 5, dtype=np.float64)
        out_n = ctypes.c_int32(0)
        self.lib.run_single_detailed(
            ctypes.byref(cfg),
            ctypes.byref(res),
            daily_eq.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            daily_bal.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            ctypes.byref(out_n),
        )
        nd = int(out_n.value)
        return self._res_to_dict(res), daily_eq[:nd].copy(), daily_bal[:nd].copy()

    @staticmethod
    def _res_to_dict(r):
        return {
            "blown": int(r.blown),
            "blown_bar": int(r.blown_bar),
            "blown_ts": int(r.blown_ts),
            "final_balance": float(r.final_balance),
            "final_equity": float(r.final_equity),
            "total_return_pct": float(r.total_return_pct),
            "cagr_pct": float(r.cagr_pct),
            "max_dd_pct": float(r.max_dd_pct),
            "max_dd_usd": float(r.max_dd_usd),
            "calmar": float(r.calmar),
            "ret_to_dd": float(r.ret_to_dd),
            "daily_sharpe": float(r.daily_sharpe),
            "daily_sortino": float(r.daily_sortino),
            "total_comm": float(r.total_comm),
            "total_swap": float(r.total_swap),
            "gross_trading_pnl": float(r.gross_trading_pnl),
            "total_baskets_closed": int(r.total_baskets_closed),
            "total_trades": int(r.total_trades),
            "sl_triggers": int(r.sl_triggers),
            "max_level_buy": int(r.max_level_buy),
            "max_level_sell": int(r.max_level_sell),
            "max_open_lots": float(r.max_open_lots),
            "max_stuck_days": float(r.max_stuck_days),
            "min_margin_level_pct": float(r.min_margin_level_pct),
        }
