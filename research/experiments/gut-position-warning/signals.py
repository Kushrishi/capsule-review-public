"""Design the warning on out-of-fold predictions for 1-60 only.
Fixed before looking: an examination is BADLY WRONG if either crossing is more than 5% of the
recording from its label (an absent crossing sits at 0 or at the end, so it counts too).
Candidate signals, higher = more doubtful:
  disagree   share of images whose own top place differs from the path
  local      largest such share within 5% of the recording either side of a crossing
  margin     -log-score lost per image of a 5% window when either crossing must move >5% (smaller loss = more doubt)
  entropy    mean entropy of the single-image probabilities
  missing    1 if either crossing is not found
Chosen by AUROC over 1-60; threshold assessed leaving one examination out."""
import csv,glob,json,sys,numpy as np
from pathlib import Path
LABELS=Path('labels'); G={'mouth':0,'esophagus':0,'stomach':0,'small intestine':1,'colon':2}
def best(L,cons=None):
    n=len(L); C=np.vstack([np.zeros(3),np.cumsum(L,0)])
    A=C[:,0]-C[:,1]; B=C[:,1]-C[:,2]; A=A.copy(); B=B.copy(); i=np.arange(n+1)
    if cons:
        k,c,w=cons; bad=np.abs(i-c)<=w; (A if k==0 else B)[bad]=-np.inf
    m=np.maximum.accumulate(A); t=m+B; b=int(np.argmax(t)); a=int(np.argmax(A[:b+1])); return a,b,float(t[b]+C[n,2])
def features(L):
    L=np.maximum(L,np.log(1e-6)); n=len(L); a,b,s=best(L); i=np.arange(n); path=(i>=a).astype(int)+(i>=b)
    w=max(1,int(.05*n)); wrong=L.argmax(1)!=path; loc=[wrong[max(0,c-w):c+w].mean() for c in (a,b)]
    m=[(s-best(L,(k,c,w))[2])/w for k,c in ((0,a),(1,b))]; p=np.exp(L)
    return (a,b),dict(disagree=wrong.mean(),local=max(loc),margin=-min(m),entropy=float(-(p*L).sum(1).mean()),missing=float(a==0 or b==n))
def load(files):
    R=[]
    for f in files:
        for e,v in json.load(open(f)).items():
            if not e.isdigit(): continue
            q=[(int(r['frame']),G.get(r['section'],-1)) for r in csv.DictReader(open(LABELS/f'{e}.csv')) if int(r['frame'])%5==0]; y=np.array([c for _,c in q]); n=len(y)
            z=[j for j,f0 in enumerate(v['frames']) if f0%5==0]; assert [v['frames'][j] for j in z]==[f0 for f0,_ in q],e; L=np.array(v['logp'])[z]
            U=np.zeros((n,3)); U[y>=0,y[y>=0]]=1; la,lb,_=best(U)
            (a,b),x=features(L); i=np.arange(n); R.append(dict(exam=int(e),n=n,err=[(a-la)/n,(b-lb)/n],agree=float(((i>=a).astype(int)+(i>=b)==y)[y>=0].mean()),bad=max(abs(a-la),abs(b-lb))>.05*n,**x))
    return sorted(R,key=lambda r:r['exam'])
def auc(b,s):
    b=np.array(b,bool); s=np.array(s); return float(np.mean([(x>s[~b]).mean()+.5*(x==s[~b]).mean() for x in s[b]])) if b.any() else float('nan')
if __name__=='__main__':
    R=load(sys.argv[1:]); B=[r['bad'] for r in R]; K=('disagree','local','margin','entropy','missing')
    print(len(R),'exams; badly wrong',sum(B),'mean agreement %.3f'%np.mean([r['agree'] for r in R]))
    for k in K: print(k,'AUROC %.3f'%auc(B,[r[k] for r in R]))
    for r in sorted(R,key=lambda r:-r['bad'])[:max(12,sum(B))]: print(r['exam'],r['bad'],'agree %.3f'%r['agree'],'err',np.round(r['err'],3),{k:round(r[k],3) for k in K})
