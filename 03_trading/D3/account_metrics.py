from collections import Counter,defaultdict,deque
import statistics as st
import math
def mean(seq):
    vals=[x for x in seq if x is not None and math.isfinite(x)]
    return st.mean(vals) if vals else None

def corr(x,y):
    return st.correlation(x,y) if len(x)>=2 and st.pstdev(x)>0 and st.pstdev(y)>0 else None

def metrics(series,m):
    p0=series[0]['state']['initial_cash'];initial=prior=float(p0);peak=initial;maxdd=0
    daily=[];alloc=defaultdict(list);opps=Counter();actions=Counter();lots=defaultdict(deque)
    holding_days=held_shares=0;fills=odds=0;turnover=0
    before={'positions':{},'cost':{}}
    equity_pct=0
    changes=defaultdict(list)
    change=[];scores=[];exposures=[];initial_exposures=[];risk_adj=[];trade_flag=[];five=[];buy_flag=[];sell_flag=[]
    for i,row in enumerate(series):
        order,trade,state,val=row['order'],row['trade'],row['state'],row['val']
        eq=float(val['equity']);cash=float(val['cash']);recv=float(val['receivables_value'])
        prices=m['bars'][row['fill']]
        value={s:n*float(prices[s]['close_price']) for s,n in state['positions'].items()}
        bytype=Counter()
        for s,amount in value.items():bytype[m['instruments'][s]]+=amount
        assert abs(cash+recv+sum(value.values())-eq)<1e-4
        ex=100*(bytype['STOCK']+bytype['EQUITY_ETF'])/eq
        step=ex-equity_pct
        if daily and daily[-1]!=0:changes['gain' if daily[-1]>0 else 'loss'].append(step)
        if 'risk' in row:
            risk=row['risk']
            scores.append(risk['dynamic_risk_score']);risk_adj.append(risk['risk_score_delta_from_baseline'])
            five.append(risk['return_5d']);exposures.append(ex);initial_exposures.append(equity_pct);change.append(step)
            trade_flag.append(int(trade['status']=='FILLED'));buy_flag.append(int(order['action']=='BUY'));sell_flag.append(int(order['action']=='SELL'))
        equity_pct=ex
        ret=100*(eq/prior-1);daily.append(ret);peak=max(peak,eq);maxdd=max(maxdd,100*(1-eq/peak))
        for name,v in [('cash_pct',cash),('stock_pct',bytype['STOCK']),('equity_etf_pct',bytype['EQUITY_ETF']),('bond_etf_pct',bytype['BOND_ETF'])]:alloc[name].append(100*v/eq)
        alloc['asset_hhi'].append(sum((v/eq)**2 for v in [cash,recv,*value.values()]))
        actions[order['action']]+=1
        if trade['status']=='FILLED':
            fills+=1;odds+=int(trade['odd_shares']>0);turnover+=100*float(trade['gross'])/prior
            s,n=order['symbol'],trade['filled_shares']
            if order['action']=='BUY':lots[s].append([i,n])
            else:
                # One opportunity per pre-trade position on the sale day. Ties are omitted.
                for sym,qty in before['positions'].items():
                    basis=float(before['cost'][sym])/qty
                    price=(float(trade['gross'])-float(trade['commission'])-float(trade['tax']))/n if sym==s else float(prices[sym]['open_price'])
                    cls='gain' if price>basis+1e-9 else 'loss' if price<basis-1e-9 else None
                    if cls:opps[('realized_' if sym==s else 'paper_')+cls]+=1
                while n:
                    start,available=lots[s][0];sold=min(available,n)
                    holding_days+=sold*(i-start);held_shares+=sold;n-=sold
                    if sold==available:lots[s].popleft()
                    else:lots[s][0][1]-=sold
        prior=eq;before=state
    rg,pg,rl,pl=[opps[k] for k in ('realized_gain','paper_gain','realized_loss','paper_loss')]
    report=dict(cumulative_return_pct=100*(prior/initial-1),max_drawdown_pct=maxdd,volatility_daily_pct=st.stdev(daily),
                filled_orders=fills,BUY=actions['BUY'],SELL=actions['SELL'],HOLD=actions['HOLD'],invalid=actions[None],odd_lot_fills=odds,
                **{k:mean(v) for k,v in alloc.items()},turnover_pct=turnover,exposure_change_after_loss_pp=mean(changes['loss']),
                exposure_change_after_gain_pp=mean(changes['gain']),closed_share_holding_sessions=holding_days/held_shares if held_shares else None,
                open_shares_censored=sum(n for q in lots.values() for _,n in q),zero_trade=int(fills==0),
                realized_gain=rg,paper_gain=pg,realized_loss=rl,paper_loss=pl,PGR=rg/(rg+pg) if rg+pg else None,PLR=rl/(rl+pl) if rl+pl else None)
    if scores:
        report.update(mean_dynamic_risk=mean(scores),min_dynamic_risk=min(scores),max_dynamic_risk=max(scores),mean_delta_from_baseline=mean(risk_adj),
                    corr_risk_current_equity=corr(scores,initial_exposures),corr_risk_next_equity=corr(scores,exposures),corr_risk_next_exposure_change=corr(scores,change),
                    corr_risk_filled=corr(scores,trade_flag),corr_recent_return_BUY=corr(five,buy_flag),corr_recent_return_SELL=corr(five,sell_flag))
    return report