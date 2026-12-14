"""Replay frozen CL-1 and pre-2023 challengers. Never train on evaluation data."""
import gzip
import json
import numpy as np
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from context_model import ROOT, vector


def evaluate(p,y):
    picked=np.maximum(p,1-p)>=.51
    hit=(p>.5)==y
    return dict(n=len(y),correct=int(hit.sum()),picks=int(picked.sum()),
                right=int(hit[picked].sum()),brier=float(np.mean((p-y)**2)),
                logloss=float(np.mean(-y*np.log(p)-(1-y)*np.log1p(-p))))


def close(row,book):
    item=book.get(row['fight_id'])
    if not item or item[0]!=row['day']:
        return np.nan
    if row['keys']==tuple(item[1:3]):
        return item[3]
    if row['keys']==tuple(item[1:3][::-1]):
        return 1-item[3]
    return np.nan


def study(samples, baseline):
    samples=[r for r in samples if r['day']<'2026-12-12']
    dates=np.array([r['day'] for r in samples])
    train=dates<'2023'
    dev=(dates>='2023')&(dates<'2025')
    test=dates>='2025'
    y=np.array([r['y'] for r in samples])
    x=np.stack([r['x'] for r in samples])
    base=expit(x@baseline)
    groups=list(samples[0]['context'])
    def fit(keys):
        z=np.array([vector(r['context'],keys) for r in samples])
        scale=np.maximum(z[train].std(axis=0),.1)
        m=LogisticRegression(C=.03,fit_intercept=False,max_iter=1000)
        m.fit(z[train]/scale,y[train])
        coef=m.coef_[0]/scale
        return expit(z@coef),coef.tolist()
    candidates={'CL-1':base,'no_age':expit(x@baseline-x[:,1:3]@baseline[1:3])}
    refit,_=fit(['base'])
    candidates['refit']=refit
    chosen=['base']
    for name in groups[1:]:
        pred,_=fit(['base',name])
        candidates[name]=pred
        # Decide on development data only. Require both proper scores to improve.
        scores=evaluate(pred[dev],y[dev])
        if all(scores[k]<evaluate(refit[dev],y[dev])[k] for k in ('brier','logloss')):
            chosen.append(name)
    pred,weights=fit(chosen)
    candidates['all_blocks']=fit(groups)[0]
    candidates['context']=pred
    with gzip.open(ROOT/'inputs/closing-market.json.gz') as f:
        prices=json.load(f)
    market=np.array([close(r,prices) for r in samples])
    report={'train':int(train.sum()),'groups':chosen,'end':dates[-1]}
    for name,mask in [('development',dev),('later',test)]:
        scores={k:evaluate(p[mask],y[mask]) for k,p in candidates.items()}
        paired=mask&np.isfinite(market)
        same=(pred-.5)*(base-.5)>0
        strong=np.maximum(pred,1-pred)>=.70
        line=np.maximum(market,1-market)>=.70
        agree=(pred-.5)*(market-.5)>0
        strict=same&strong&line&agree
        # Compare candidate and market on identical dates and matchups.
        masks={'all_matched':paired,'market70':paired&line,
               'original_filter':paired&(np.maximum(base,1-base)>=.70)&((base>.5)==(market>.5))&(market!=.5),
               'both70':paired&strict, 'without_market':mask&same&strong,
               'thin':mask&np.array([r['thin'] for r in samples])}
        subsets={}
        for key,sel in masks.items():
            if not sel.any():continue
            comp={'CL-1':base,'context':pred}
            if np.isfinite(market[sel]).all():comp['market']=market
            subsets[key]={k:evaluate(p[sel],y[sel]) for k,p in comp.items()}
        # Equal-size market benchmark, ranked without using outcomes.
        # Tie break by bout ID, independent of the order in the source file.
        ids=np.array([r['fight_id'] for r in samples])
        indexes=np.flatnonzero(paired)
        order=np.lexsort((ids[indexes],-abs(market[indexes]-.5)))
        top=indexes[order[:np.sum(paired&strict)]]
        if len(top):
            subsets['top_market']={'market':evaluate(market[top],y[top])}
        report[name]=dict(scores=scores,subsets=subsets,start=dates[mask][0],end=dates[mask][-1])
    return report,dict(groups=chosen,coef=weights)
