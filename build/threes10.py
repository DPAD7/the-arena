"""Ten men a night to make 2+ threes, picked blind, learning every night.

Everything a row holds is from games before that night, plus what is known at
the tip (starters, who is out, home, rest). Runs on a GitHub runner
(.github/workflows/threes10.yml), never in the sweep; it writes nothing.

The logistic version ("lr") was chosen on last season, before this season was
looked at, so "this lr" is the number to report.

    python3 build/threes10.py         last season only (the practice)
    python3 build/threes10.py this    and this season, opening day to Dec 30
"""
import collections
import sys
import time
from datetime import datetime, timedelta

import nba_box
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

NEED=2
day=lambda s:(datetime.strptime(s[:16],'%Y-%m-%dT%H:%M')-timedelta(hours=10)).strftime('%Y-%m-%d')
class P:
    __slots__=('tm','ta','mn','ta20','tm20','mn20','n','h2','sn','last','cm','ca','st','recent','season','team','sd','pr')
    def __init__(s): s.tm=s.ta=s.mn=s.ta20=s.tm20=s.mn20=0.;s.n=s.h2=s.sn=s.cm=s.ca=0;s.last=None;s.st=0.;s.recent=collections.deque(maxlen=10);s.season=0;s.team='';s.sd=0.;s.pr=.4
def build():
    men={};allow={};rows=[]
    for S in range(2020,2028):
        B=nba_box.load(S)
        allow={k:(v[0]*.3+12*.7,v[1]*.3+35*.7) for k,v in allow.items()}
        roster=collections.defaultdict(dict)
        byday=collections.defaultdict(list)
        for g,r in B.items(): byday[day(r[0])].append((g,r))
        for d in sorted(byday):
            dd=datetime.strptime(d,'%Y-%m-%d');todo=[]
            for g,r in byday[d]:
                clubs={'away':r[1],'home':r[2]};pl=[q for q in r[5]+r[6] if len(q)>=15 and q[4]]
                inn={q[0] for q in pl}
                for side,c in clubs.items():
                    opp=clubs['home' if side=='away' else 'away']
                    ot=om=0.
                    for pid,x in roster[c].items():
                        m=men[pid]
                        if pid not in inn and m.team==c and (dd-x).days<=40: ot+=m.ta20;om+=m.mn20
                    al=allow.get(opp,(12.,35.))
                    for q in pl:
                        if q[1]!=side: continue
                        m=men.get(q[0])
                        if m and m.n>=8 and m.ta20>=2.0:
                            pct=(m.cm+36*.36*5)/(m.ca+36*5);rest=min((dd-m.last).days,7)
                            f=[m.ta,m.ta20,m.tm,m.tm20,m.mn,m.mn20,m.ta20/max(m.mn20,8)*36,pct,(m.h2+6*m.pr)/(m.sn+6),float(q[3] or 0),m.st,float(q[3] or 0)-m.st,sum(m.recent)/len(m.recent),al[0],al[1],ot,om,rest,rest==1,side=='home',min(m.sn,40),m.ta20*pct,m.sd]
                            todo.append((S,d,g,q[0],c,opp,f,int(q[8]>=NEED),q[8],q[14],q[4]))
            rows+=todo
            for g,r in byday[d]:
                pl=[q for q in r[5]+r[6] if len(q)>=15 and q[4]];clubs={'away':r[1],'home':r[2]};tot={'away':[0,0],'home':[0,0]}
                for q in pl:
                    pid,side=q[0],q[1];m=men.setdefault(pid,P());tp,ta,mn=q[8],q[14] or 0,q[4]
                    if m.season!=S: m.pr=(m.h2+6*m.pr)/(m.sn+6);m.season=S;m.sn=0;m.h2=0
                    a5=1 if m.n==0 else .25;a20=1 if m.n==0 else max(.07,1/(m.n+1))
                    m.tm+=a5*(tp-m.tm);m.ta+=a5*(ta-m.ta);m.mn+=a5*(mn-m.mn)
                    m.sd+=.1*(abs(ta-m.ta20)-m.sd)
                    m.tm20+=a20*(tp-m.tm20);m.ta20+=a20*(ta-m.ta20);m.mn20+=a20*(mn-m.mn20);m.st+=a5*((q[3] or 0)-m.st)
                    m.n+=1;m.sn+=1;m.h2+=tp>=NEED;m.cm+=tp;m.ca+=ta;m.last=dd;m.recent.append(tp>=NEED);m.team=clubs[side];roster[clubs[side]][pid]=dd
                    tot[side][0]+=tp;tot[side][1]+=ta
                for side,o in(('away','home'),('home','away')):
                    a=allow.get(clubs[side],(12.,35.));allow[clubs[side]]=(a[0]+.08*(tot[o][0]-a[0]),a[1]+.08*(tot[o][1]-a[1]))
    return rows
def walk(rows,S,cut):
    X=np.array([r[6] for r in rows],float);y=np.array([r[7] for r in rows]);s=np.array([r[0] for r in rows]);d=np.array([r[1] for r in rows])
    days=sorted(set(d[(s==S)&(d<=cut)]));out=collections.defaultdict(list);hg=None
    for k,n in enumerate(days):
        tr=(s>=2021)&(s<=S)&(d<n);te=(s==S)&(d==n)
        if te.sum()<10: continue
        w=np.where(s[tr]==S,3.,np.where(s[tr]==S-1,1.5,1.))
        sc=StandardScaler().fit(X[tr]);lr=LogisticRegression(C=.3,max_iter=300).fit(sc.transform(X[tr]),y[tr],sample_weight=w)
        if hg is None or k%3==0: hg=HistGradientBoostingClassifier(max_iter=120,learning_rate=.05,max_leaf_nodes=12,min_samples_leaf=200,l2_regularization=5,random_state=1).fit(X[tr],y[tr],sample_weight=w)
        a=lr.predict_proba(sc.transform(X[te]))[:,1];b=hg.predict_proba(X[te])[:,1];R=[rows[i] for i in np.where(te)[0]];G=len({r[2] for r in R})
        for nm,p in(('season rate',X[te][:,8]),('lr',a),('trees',b),('blend',(a+b)/2)):
            o=np.argsort(-p,kind='stable')[:10];out[nm].append((n,G,[(R[i][3],R[i][4],R[i][5],round(float(p[i]),3),R[i][7],R[i][8],R[i][9],R[i][10]) for i in o]))
    return out
def rep(o,t):
    for nm,N in o.items():
        for lab,Z in(('all nights',N),('5+ games',[x for x in N if x[1]>=5])):
            h=[sum(p[4] for p in x[2]) for x in Z];c=collections.Counter(h)
            top=lambda k:(100*np.mean([p[4] for x in Z for p in x[2][:k]]),100*np.mean([all(p[4] for p in x[2][:k]) for x in Z]))
            print(f"{t} {nm:12}{lab:11} nights {len(Z):3} picks {10*len(Z)} hit {100*sum(h)/(10*len(Z)):.1f}% said {100*np.mean([p[3] for x in Z for p in x[2]]):.1f}% | 10/10 {c[10]} 9 {c[9]} 8 {c[8]} worst {min(h)} | top1 {top(1)[0]:.0f}% top2 both {top(2)[1]:.0f}% top3 all {top(3)[1]:.0f}% top5 all {top(5)[1]:.0f}%",flush=True)
if __name__=='__main__':
    t=time.time();rows=build();print('rows',len(rows),round(time.time()-t),flush=True)
    rep(walk(rows,2026,'2025-12-31'),'last');print(round(time.time()-t),'seconds',flush=True)
    if 'this' in sys.argv[1:]:
        b=walk(rows,2027,'2026-12-30');rep(b,'this')
        print('this lr, night by night:',' '.join(f"{n[5:]}:{sum(p[4] for p in x)}" for n,_,x in b['lr']))
        print(round(time.time()-t),'seconds')
