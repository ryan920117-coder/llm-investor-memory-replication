"""Execution rules for A_MEMORYLESS_ETF (new version; the formal Q8 engine in market_lab/ is not modified).

engine_base.py is a byte-for-byte copy of market_lab/engine.py (SHA-256 checked below), so cash, positions,
commission, slippage and rounding are exactly the formal accounting. Added here:
  1. sell tax by instrument type (cfg["sell_tax_by_type"]): STOCK / EQUITY_ETF / BOND_ETF
  2. no fill on a zero-volume bar (TEJ repeats the previous close on suspended / no-trade days)
Prices are TEJ 還原權息 (adjusted) in research.daily_price for stocks and ETFs alike, so no dividend or
split events are applied (they are already in the price).
"""
import hashlib
from decimal import Decimal
from pathlib import Path

import engine_base as base

HERE = Path(__file__).resolve().parent
FORMAL_ENGINE_SHA256 = "1f250c8e139fc3051296e97e4c0cbe1babd70ff7ffbf8d67b89a31dbabaed73e"
assert hashlib.sha256((HERE / "engine_base.py").read_bytes()).hexdigest() == FORMAL_ENGINE_SHA256, \
    "engine_base.py no longer matches the formal engine"

ShareOrder, order_model, initial, value = base.ShareOrder, base.order_model, base.initial, base.value

TYPE_BY_INDUSTRY = {"ETF_EQ": "EQUITY_ETF", "ETF_BD": "BOND_ETF"}
LABEL = {"STOCK": "股票", "EQUITY_ETF": "股票型ETF", "BOND_ETF": "債券型ETF"}


def instrument_type(industry_id):
    return TYPE_BY_INDUSTRY.get(industry_id, "STOCK")


def valid_bar(bar):
    """Same visibility rule as the Q8 prompt: complete, consistent OHLC and positive volume."""
    if not bar or any(bar.get(k) is None for k in ("open_price", "high_price", "low_price", "close_price", "volume")):
        return False
    o, h, l, c = (Decimal(str(bar[k])) for k in ("open_price", "high_price", "low_price", "close_price"))
    return 0 < l <= min(o, c) <= max(o, c) <= h and int(bar["volume"]) > 0


def execute(state, order, bars, symbols, cfg, instruments):
    if cfg.get("order_unit") != "shares":
        raise ValueError("A_MEMORYLESS_ETF trades in shares")
    if not isinstance(order, base.ShareOrder):
        # orders parsed by the sealed Q8 decide() are market_lab.engine.ShareOrder (identical code, other module);
        # re-validate into the byte-copied class so engine_base.execute accepts it (strict validation again)
        order = base.ShareOrder.model_validate(order.model_dump())
    if order.action != "HOLD" and order.symbol in symbols:
        bar = bars.get(order.symbol)
        if bar and bar.get("volume") is not None and int(bar["volume"]) == 0:
            return {"action": order.action, "symbol": order.symbol, "requested_shares": order.shares,
                    "status": "REJECTED", "filled_shares": 0, "commission": "0", "tax": "0", "gross": "0",
                    "error": "no trading on this day (zero volume / suspended)"}
    kind = instruments.get(order.symbol, "STOCK")
    return base.execute(state, order, bars, symbols, {**cfg, "sell_tax": cfg["sell_tax_by_type"][kind]})
