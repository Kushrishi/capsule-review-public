#!/usr/bin/env python3
"""Independent standard-library readback of PR72 ranking ensembles and sensitivity."""
from __future__ import annotations

if not __debug__:
    raise RuntimeError("Replay verification requires assertions; disable Python optimization.")

from pathlib import Path
import hashlib, io, json, math, zipfile

EXAMS=(23,25,29,30)
SEEDS=(17,29,43)
ARMS=('classification','local_ranking')

def finite(value, name):
    try:
        valid=type(value) in (int,float) and math.isfinite(value)
    except OverflowError:
        valid=False
    if not valid:
        raise ValueError(f'Expected finite numeric {name}')
    return value

def score_margins(payload, required_indices):
    indices=payload['endpoint_indices']; rows=payload['logits']
    if not isinstance(indices,list) or not isinstance(rows,list) or len(indices)!=len(rows):
        raise ValueError('Logit rows and endpoint indices must have equal lengths')
    if any(type(i) is not int or i<0 for i in indices) or len(set(indices))!=len(indices):
        raise ValueError('Expected unique nonnegative integer endpoint indices')
    if not required_indices.issubset(indices):
        raise ValueError('Score vector is missing required pair endpoints')
    scores={}
    for index,row in zip(indices,rows):
        if not isinstance(row,list) or len(row)!=2:
            raise ValueError('Expected exactly two logits per endpoint')
        first=finite(row[0],'logit'); second=finite(row[1],'logit')
        scores[index]=finite(second-first,'class margin')
    return scores

def read(archive):
    with zipfile.ZipFile(archive) as z:
        pairs=json.loads(z.read('foundation/support-manifest-private.json'))['pairs']
        nested=z.read('frozen-packages/Short_Event_Support_Preoutcome_Evidence_20261109.zip')
    required_indices=set()
    for pair in pairs:
        endpoints=(pair['positive_index'],pair['negative_index'])
        if any(type(i) is not int or i<0 for i in endpoints) or endpoints[0]==endpoints[1]:
            raise ValueError('Expected distinct nonnegative integer pair endpoints')
        required_indices.update(endpoints)
    arr={}
    with zipfile.ZipFile(io.BytesIO(nested)) as nz:
        sealed=json.loads(nz.read('preoutcome-seal.json'))['files']
        verified={'/'.join(Path(x['path']).parts[-3:]):x for x in sealed}
        for e in EXAMS:
            for a in ARMS:
                for seed in SEEDS:
                    path=f'fits/{e}/{a}-seed{seed}-logits.json'
                    raw=nz.read(path)
                    assert hashlib.sha256(raw).hexdigest()==verified[path]['sha256']
                    ob=json.loads(raw)
                    assert (ob['exam'],ob['seed'],ob['arm'])==(e,seed,a)
                    arr[e,a,seed]=score_margins(ob,required_indices)
    return pairs,arr

def compute(archive):
    pairs,logits=read(archive)
    assert len(pairs)==69
    out={}
    for a in ARMS:
        for e in EXAMS:
            chosen=[p for p in pairs if p['exam']==e]
            correct={'raw':0,'vote':0,'raw_single':0,'vote_single':0,'train_norm':0,'train_norm_single':0}
            train=[p for p in pairs if p['exam']!=e]
            rms=[]
            for seed in SEEDS:
                g=logits[e,a,seed]
                vals=[finite(g[p['positive_index']]-g[p['negative_index']],'training pair margin') for p in train]
                squares=[finite(v*v,'squared training margin') for v in vals]
                scale=finite((finite(sum(squares),'training square sum')/len(vals))**.5,'training RMS')
                if scale<=0:
                    raise ValueError('Training RMS must be positive')
                rms.append(scale)
            for p in chosen:
                margins=[finite(logits[e,a,s][p['positive_index']]-logits[e,a,s][p['negative_index']],'held-out pair margin') for s in SEEDS]
                raw=finite(sum(margins),'raw margin sum')>0
                vote=sum(x>0 for x in margins)>=2
                normalized_values=[finite(x/d,'normalized margin') for x,d in zip(margins,rms)]
                normalized=finite(sum(normalized_values),'normalized margin sum')>0
                for k,passed in [('raw',raw),('vote',vote),('train_norm',normalized)]:
                    correct[k]+=passed
                    if p['run_length']==1: correct[k+'_single']+=passed
            out[a,e]=correct
    return out

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('robustness_result',type=Path);p.add_argument('pr73_result',type=Path);a=p.parse_args()
    v=compute(a.archive);new=json.loads(a.robustness_result.read_text());old=json.loads(a.pr73_result.read_text())
    for arm in ARMS:
        for e in EXAMS:
            target=next(r for r in old['rows'] if r['arm']==arm and r['exam']==e)
            for our_key,old_key,new_key in [('raw','mean_margin_correct','raw_mean_margin'),('vote','majority_correct','three_seed_majority')]:
                assert v[arm,e][our_key]==target[old_key]
                assert v[arm,e][our_key]==new['methods'][arm][new_key]['rows'][EXAMS.index(e)]['correct']
                assert v[arm,e][our_key+'_single']==target['singleton_'+old_key]
                assert v[arm,e][our_key+'_single']==new['methods'][arm][new_key]['rows'][EXAMS.index(e)]['singleton_correct']
            assert v[arm,e]['train_norm']==new['methods'][arm]['train_rms_normalized_mean']['rows'][EXAMS.index(e)]['correct']
            assert v[arm,e]['train_norm_single']==new['methods'][arm]['train_rms_normalized_mean']['rows'][EXAMS.index(e)]['singleton_correct']
    print('INDEPENDENT verification PASS: 24 sealed vectors; 16 original ensemble aggregates; 8 train-RMS aggregates; singleton matches')
