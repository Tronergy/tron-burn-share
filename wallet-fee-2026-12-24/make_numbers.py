#!/usr/bin/env python3
"""state/*.jsonl -> public CSV files and the numbers of the page. Counts only, no sender."""
import json,csv,collections as C,datetime as D,math,statistics as S,pathlib
HERE=pathlib.Path(__file__).resolve().parent; OUT=HERE
F="4129228e5d382b7a2c2a0dbc05e6d6507f4dbb3bbe"; CUT=1798128000000
utc=lambda ms:D.datetime.fromtimestamp(ms/1000,D.timezone.utc)
def count(r):
  c=C.Counter(blocks=1)
  for x in r["rows"]:
    if x[2]==F:
      c["service_payments_trx" if x[0]=="trx" else "service_payments_usdt"]+=1; continue
    if x[0]!="usdt": continue
    c["usdt_transfers"]+=1; full=x[7]>=6_000_000; c["usdt_full_burn"]+=full
    if x[4]==36_000_000 and x[5] in (6_446_000,13_046_000):
      c["group_transfers"]+=1; c["group_full_burn"]+=full; c["group_no_burn"]+=x[7]==0; c["group_burned_trx"]+=x[7]/1e6
  return c
def table(path,groups,first):
  cols=["blocks","usdt_transfers","usdt_full_burn","group_transfers","group_full_burn","group_no_burn","service_payments_usdt","service_payments_trx"]
  with open(path,"w",newline="") as f:
    w=csv.writer(f,lineterminator="\n"); w.writerow([first]+cols)
    for k in sorted(groups): w.writerow([k]+[int(groups[k][c]) for c in cols])
main=[json.loads(l) for l in open(HERE/"state/blocks.jsonl")]
hours=C.defaultdict(C.Counter); per=C.defaultdict(lambda:C.defaultdict(list))
for r in main:
  t=utc(r["time"]); c=count(r); hours[t.strftime("%Y-%m-%dT%H:00:00Z")].update(c); per[t.strftime("%Y-%m-%d")][t.hour].append(c)
table(OUT/"hourly.csv",hours,"hour_utc")
mins=C.defaultdict(C.Counter)
for l in open(HERE/"state/minute.jsonl"):
  r=json.loads(l); mins[utc(r["time"]).strftime("%Y-%m-%dT%H:%M:00Z")].update(count(r))
table(OUT/"minutes.csv",mins,"minute_utc")
def est(day,key):
  tot=var=0
  for h,cs in per[day].items():
    v=[c[key] for c in cs]; tot+=1200*S.mean(v); var+=1200**2*S.variance(v)/len(v)
  return round(tot),round(1.96*math.sqrt(var))
days=[]
for d in sorted(per):
  if len(per[d])<24: continue
  row={"day":d}
  for k in ("group_transfers","group_full_burn","group_no_burn","group_burned_trx","usdt_full_burn"): row[k],row[k+"_margin"]=est(d,k)
  days.append(row)
with open(OUT/"daily.csv","w",newline="") as f:
  w=csv.DictWriter(f,list(days[0]),lineterminator="\n"); w.writeheader(); w.writerows(days)
tot=lambda f:sum((c for h,c in hours.items() if f(h)),C.Counter())
b=tot(lambda h:h<"2026-12-24T15"); a=tot(lambda h:h>="2026-12-24T17"); t=tot(lambda h:h>="2026-12-31")
print("before",dict(b),b["group_full_burn"]/b["group_transfers"]); print("after",dict(a),a["group_full_burn"]/a["group_transfers"],a["group_no_burn"]/a["group_transfers"]); print("today",dict(t)); 
for r in days: print(r)
print(utc(main[0]["time"]),max(utc(r["time"]) for r in main),len(main),sum(1 for _ in open(HERE/"state/minute.jsonl")))
