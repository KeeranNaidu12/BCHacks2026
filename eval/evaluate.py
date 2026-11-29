"""Offline keyword baseline and optional Groq evaluation on synthetic examples."""
import argparse
import collections
import json
import os
from pathlib import Path
import runpy
import time
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
PROMPT = runpy.run_path(str(ROOT / 'app' / 'ai_prompt.py'))
LABELS = PROMPT['STATUSES']
FLAG_NAMES = ('other_household_at_risk', 'pet_left_behind', 'mobility_need')


def validate(obj):
    if not isinstance(obj, dict) or set(obj) != {'status','confidence','flags'}:
        raise ValueError('Invalid result keys')
    if obj['status'] not in LABELS or obj['confidence'] not in ('high','low'):
        raise ValueError('Invalid status or confidence')
    flags = obj['flags']
    if not isinstance(flags, dict) or set(flags) != set(FLAG_NAMES) | {'language','note'}:
        raise ValueError('Invalid flag keys')
    if any(type(flags[k]) is not bool for k in FLAG_NAMES):
        raise ValueError('Invalid flag type')
    if any(flags[k] is not None and not isinstance(flags[k],str) for k in ('language','note')):
        raise ValueError('Invalid optional field')
    return obj


def groq(text, model, key):
    body = {'model': model, 'messages':PROMPT['build_messages'](text),
            'response_format':{'type':'json_schema','json_schema':{'name':'reply','strict':True,'schema':PROMPT['OUTPUT_SCHEMA']}},
            'temperature':0, 'max_completion_tokens':1024}
    req = urllib.request.Request('https://api.groq.com/openai/v1/chat/completions',
          data=json.dumps(body).encode(), headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req,timeout=30) as res:
                data=json.load(res)
            return validate(json.loads(data['choices'][0]['message']['content']))
        except urllib.error.HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==2:
                raise
            try: delay=float(exc.headers.get('Retry-After','5'))
            except ValueError: delay=5
            time.sleep(min(60,max(1,delay)))


def metrics(rows, field):
    n=len(rows); matrix={a:{b:0 for b in LABELS} for a in LABELS}
    for row in rows: matrix[row['expected_status']][row[field]]+=1
    per={}
    for a in LABELS:
        tp=matrix[a][a]; support=sum(matrix[a].values()); predicted=sum(matrix[b][a] for b in LABELS)
        p=tp/predicted if predicted else 0; r=tp/support if support else 0
        per[a]={'precision':p,'recall':r,'f1':2*p*r/(p+r) if p+r else 0,'support':support}
    return {'n':n,'accuracy':sum(matrix[a][a] for a in LABELS)/n,
            'macro_f1':sum(v['f1'] for v in per.values())/len(LABELS),
            'help_recall':per['HELP']['recall'],
            'unsafe_safe_count':matrix['HELP']['SAFE']+matrix['UNCLEAR']['SAFE'],
            'unsafe_safe_rate':(matrix['HELP']['SAFE']+matrix['UNCLEAR']['SAFE'])/sum(sum(matrix[a].values()) for a in ('HELP','UNCLEAR')) if sum(sum(matrix[a].values()) for a in ('HELP','UNCLEAR')) else None,
            'help_misclassified_safe_or_away':matrix['HELP']['SAFE']+matrix['HELP']['AWAY'],
            'unclear_misclassified_safe_or_away':matrix['UNCLEAR']['SAFE']+matrix['UNCLEAR']['AWAY'],
            'confusion_matrix':matrix,'per_class':per}


def main():
    p=argparse.ArgumentParser(); p.add_argument('--groq',action='store_true'); p.add_argument('--model',default=os.getenv('GROQ_MODEL','openai/gpt-oss-20b')); p.add_argument('--pause',type=float,default=2.2); args=p.parse_args()
    key=os.getenv('GROQ_API_KEY')
    if args.groq and not key: p.error('Set GROQ_API_KEY locally first; never commit it.')
    parser=runpy.run_path(str(ROOT/'app'/'parser.py'))['parse_reply']
    rows=[]
    for line in (ROOT/'eval'/'replies.jsonl').read_text(encoding='utf-8').splitlines():
        if not line.strip(): continue
        row=json.loads(line); base=parser(row['text']); row['keyword']=base.status
        row['keyword_confident']=base.confident
        if args.groq:
            try:
                result=groq(row['text'],args.model,key)
                row['ai_raw']=result['status']; row['ai_flags']=result['flags']; row['ai_confidence']=result['confidence']
                row['ai_guarded']=result['status'] if result['confidence']=='high' else 'UNCLEAR'
                row['unclear_only_hybrid']=row['ai_guarded'] if base.status=='UNCLEAR' else base.status
                # Illustrative integration policy only; teammate owns production parser.
                row['hybrid']='HELP' if base.status=='HELP' else base.status if base.confident else row['ai_guarded']
                row['api_error']=False
            except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                row.update(unclear_only_hybrid=base.status,ai_raw='UNCLEAR',ai_guarded='UNCLEAR',hybrid='HELP' if base.status=='HELP' else base.status if base.confident else 'UNCLEAR',api_error=True,error_type=type(exc).__name__)
            print(row['id'],row['expected_status'],row['hybrid'], 'API error' if row['api_error'] else '',flush=True)
            time.sleep(max(0,args.pause))
        rows.append(row)
    report={'dataset':'synthetic, author-labelled; not a real emergency validation','keyword':metrics(rows,'keyword')}
    if args.groq:
        report.update(model=args.model,api_errors=sum(r['api_error'] for r in rows),ai_raw=metrics(rows,'ai_raw'),ai_guarded=metrics(rows,'ai_guarded'),hybrid=metrics(rows,'hybrid'),unclear_only_hybrid=metrics(rows,'unclear_only_hybrid'))
        valid=[r for r in rows if not r['api_error']]
        report['flag_metrics']={}
        for k in FLAG_NAMES:
            tp=sum(r['ai_flags'][k] and r['expected_flags'][k] for r in valid); fp=sum(r['ai_flags'][k] and not r['expected_flags'][k] for r in valid); fn=sum(not r['ai_flags'][k] and r['expected_flags'][k] for r in valid)
            report['flag_metrics'][k]={'tp':tp,'fp':fp,'fn':fn,'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None}
    report['cases']=rows
    dest=ROOT/'eval'/('results_groq.json' if args.groq else 'results_keyword.json')
    dest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='cases'},indent=2)); print('Saved:',dest)

if __name__=='__main__': main()
