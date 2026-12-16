"""Frozen two-model rule (rule.txt). Also compares the two designs."""
import glob,numpy as np,signals as flag
A={r['exam']:r for r in flag.load(['val_11_20.json']+sorted(glob.glob('oof_*.json')))}
B={r['exam']:r for r in flag.load(sorted(glob.glob('r18_*.json')))}
assert sorted(A)==sorted(B)==list(range(1,61))
X=sorted(A); ea=np.array([A[e]['err'] for e in X]); eb=np.array([B[e]['err'] for e in X]); d=np.abs(ea-eb).max(1); bad=np.abs(ea).max(1)>.05; bb=np.abs(eb).max(1)>.05; f=d>.05
print('badly wrong ConvNeXt',bad.sum(),'ResNet-18',bb.sum(),'both',(bad&bb).sum())
print('warned: caught',f[bad].sum(),'of',bad.sum(),'| others warned',f[~bad].sum(),'of',(~bad).sum(),'| AUROC %.3f'%flag.auc(bad,d))
print('SHIPS' if f[bad].mean()>=2/3 and f[~bad].mean()<=1/3 else 'FAILS')
ga=np.array([A[e]['agree'] for e in X]); gb=np.array([B[e]['agree'] for e in X])
r=np.random.default_rng(17); i=r.integers(0,60,(10000,60)); D=(ga-gb)[i].mean(1)
print('agreement ConvNeXt %.4f ResNet-18 %.4f diff %.4f 95%% %.4f %.4f'%(ga.mean(),gb.mean(),(ga-gb).mean(),*np.percentile(D,[2.5,97.5])),'better',(ga>gb).sum(),'worse',(ga<gb).sum())
print('not warned: mean agreement %.3f (n=%d); warned %.3f (n=%d)'%(ga[~f].mean(),(~f).sum(),ga[f].mean(),f.sum()))
print('missed',[(e,round(ga[j],3),ea[j].round(3).tolist(),eb[j].round(3).tolist()) for j,e in enumerate(X) if bad[j] and not f[j]])
print('false',[(e,round(gb[j],3)) for j,e in enumerate(X) if f[j] and not bad[j]])
