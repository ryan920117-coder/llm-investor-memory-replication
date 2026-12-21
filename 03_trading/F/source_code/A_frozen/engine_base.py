"""Cash equity accounting. Monetary fields serialize as decimal strings."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

D=Decimal

def validate_quantity(action, symbol, quantity):
    if action=="HOLD":
        if quantity or symbol:
            raise ValueError("HOLD requires zero quantity and empty symbol")
    elif quantity<1 or not symbol:
        raise ValueError("Trade requires a symbol and positive quantity")

class Order(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    action: Literal["BUY","SELL","HOLD"]
    symbol: str=Field(max_length=12)
    lots: int=Field(ge=0)
    reason: str=Field(min_length=1,max_length=300)

    @model_validator(mode="after")
    def check_action(self):
        validate_quantity(self.action,self.symbol,self.lots)
        return self

class ShareOrder(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    action: Literal["BUY","SELL","HOLD"]
    symbol: str=Field(max_length=12)
    shares: int=Field(ge=0)
    reason: str=Field(min_length=1,max_length=300)

    @model_validator(mode="after")
    def check_action(self):
        validate_quantity(self.action,self.symbol,self.shares)
        return self

def order_model(cfg):
    return {"shares":ShareOrder,"lots":Order}[cfg.get("order_unit","lots")]

def initial(cfg):
    return {"cash":str(cfg["initial_cash"]),"positions":{},"receivables":{},"applied_events":[]}

def apply_actions(state,day,events):
    """Apply verified ex-date entitlements before trading; pay on known payment day."""
    cash=D(state["cash"])
    for e in events:
        if e["ex_date"]!=day or e["id"] in state["applied_events"]: continue
        n=state["positions"].get(e["symbol"],0)
        if e["kind"]=="cash":
            if D(e["per_share"])<0 or e["pay_date"]<day:raise ValueError("Invalid dividend")
            if n:state["receivables"][e["id"]]={"amount":str(n*D(e["per_share"])),"due":e["pay_date"]}
        elif e["kind"]=="split":
            ratio=D(e["ratio"])
            if ratio<=0 or n*ratio!=(n*ratio).to_integral_value():raise ValueError("Invalid split or fractional entitlement requires review")
            if n:state["positions"][e["symbol"]]=int(n*ratio)
        else:raise ValueError("Unsupported corporate action")
        state["applied_events"].append(e["id"])
    for event,entry in list(state["receivables"].items()):
        if entry["due"]<=day:
            cash+=D(entry["amount"])
            del state["receivables"][event]
    state["cash"]=str(cash)

def execute(state,order,bars,symbols,cfg):
    unit=cfg.get("order_unit","lots")
    if not isinstance(order,order_model(cfg)):
        raise ValueError("Order quantity unit does not match configuration")
    quantity=getattr(order,unit)
    record={"action":order.action,"symbol":order.symbol,"requested_"+unit:quantity,
            "status":"HOLD","filled_shares":0,"commission":"0","tax":"0","gross":"0"}
    if order.action=="HOLD":return record
    def reject(reason):return {**record,"status":"REJECTED","error":reason}
    if order.symbol not in symbols or quantity>cfg[f"max_{unit}_per_order"]:return reject("symbol or quantity outside limits")
    bar=bars.get(order.symbol,{})
    opening=bar.get("open_price")
    if opening is None or D(opening)<=0:return reject("missing or nonpositive opening price")
    buy=order.action=="BUY"
    price=D(opening)*(1+(1 if buy else -1)*D(cfg["slippage_bps"])/10000)
    shares=quantity if unit=="shares" else cfg["lot_size"]*quantity
    gross=price*shares
    rounded=lambda x:x.quantize(D(cfg["money_quantum"]),rounding=ROUND_HALF_UP)
    fee=max(D(cfg["min_commission"]),rounded(gross*D(cfg["commission_rate"])))
    tax=D(0) if buy else rounded(gross*D(cfg["sell_tax"]))
    cash=D(state["cash"]); held=state["positions"].get(order.symbol,0)
    if buy and gross+fee>cash:return reject("insufficient cash")
    if not buy and shares>held:return reject("insufficient shares")
    balance=cash+(-gross if buy else gross)-fee-tax
    if balance<0:return reject("insufficient cash after costs")
    state["cash"]=str(balance)
    remaining=held+(shares if buy else -shares)
    if remaining:state["positions"][order.symbol]=remaining
    else:state["positions"].pop(order.symbol,None)
    return {**record,"status":"FILLED","price":str(price),"gross":str(gross),
            "commission":str(fee),"tax":str(tax),"filled_shares":shares}

def value(state,bars):
    holdings=D(0)
    for symbol,n in state["positions"].items():
        close=bars.get(symbol,{}).get("close_price")
        if close is None or D(close)<=0:raise ValueError("Missing valid close for "+symbol)
        holdings+=n*D(close)
    receivable=sum((D(r["amount"]) for r in state["receivables"].values()),D(0))
    return {"cash":state["cash"],"holdings_value":str(holdings),"receivables_value":str(receivable),
            "equity":str(D(state["cash"])+holdings+receivable)}
