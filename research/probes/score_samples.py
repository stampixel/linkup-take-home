"""Throwaway: did each search engine return the answer, from what kind of source, how fast?

A task counts as "found" when every regex for it matches somewhere in the top-k results (title + snippet).
Hand-written patterns, so this measures retrieval only, not whether an agent would pick the right value.
Tasks 6 (no reliable truth), 16 (no current holder named) and 29-30 (unanswerable) are excluded.
"""
import json, re, statistics as st
from urllib.parse import urlparse
GOLD = {1:["Amodei","San Francisco"],2:["3 ?(billion|bn|B)|€3B","Series D|2026-09|Sept"],3:["Srinivas","2022"],4:["Aidan Gomez","Toronto"],
5:["500 ?(M|million)","8[5-6]\\d(\\.\\d+)? ?M|862,125"],7:["Pomel","New York"],8:["Paris","[Ss]earch"],9:["3\\.15\\.3"],10:["115\\.8"],
11:["Antonelli"],12:["4(\\.00)?(%| percent)? ?(to|-|–|and) ?4(-1/4|\\.25|¼| 1/4)"],13:["(Fable|Mythos) 5\\.2"],14:["Braze","5\\.6|47\\.50"],
15:["Hoffmeister","Morgan Stanley"],17:["Shengjia Zhao"],18:["Mensch","Polytechnique|Normale|Télécom|Telecom|Saclay"],19:["Lagarde","2019"],
20:["478[.,]8"],21:["46\\.[78]"],22:["1[.,]6\\d"],23:["51\\.4"],24:["0?\\.53|53 cents"],
25:["(15|15,) ?(RUE|rue|Rue) (DES HALLES|des [Hh]alles|des Halles)","952 ?418 ?325"],26:["Maarweg 165"],27:["2002","Vasseur"],28:["132[  .,]?117"]}
OFFICIAL = re.compile(r"(^|\.)(sec\.gov|python\.org|anthropic\.com|claude\.com|europa\.eu|federalreserve\.gov|insee\.fr|gouv\.fr|mistral\.ai|cohere\.com|perplexity\.ai|exa\.ai|datadoghq\.com|linkup\.so|nvidia\.com|formula1\.com|fia\.com|salesforce\.com|braze\.com|shopify\.com|stripe\.com|meta\.com|apple\.com|microsoft\.com|tesla\.com|abc\.xyz|google|coca-colacompany\.com|deepl\.com|dupainetdesidees\.com|annecy\.fr|infogreffe\.fr|huggingface\.co|consilium\.europa\.eu|newyorkfed\.org|stlouisfed\.org)$")
L={r["id"]:r for r in map(json.loads,open("data/samples_linkup.jsonl"))}; E={r["id"]:r for r in map(json.loads,open("data/samples_exa.jsonl"))}
def rows(engine,i):
    if engine=="exa":
        for b in re.split(r"\n---\n(?=\s*Title:)",E[str(i)]["text"]):
            u=re.search(r"URL: (.*)",b); p=re.search(r"Published: (\d{4}.*)",b); yield (u.group(1) if u else ""),bool(p),b
    else:
        for x in L[f"{i}-{engine}"]["response"]["results"]: yield x["url"],bool(x.get("publishedAt")),(x.get("name") or "")+" "+(x.get("content") or "")
for e in("standard","fast","exa"):
    f5=[];f10=[];off=[];dat=[];chars=[];first_off=[]
    for i,g in GOLD.items():
        r=list(rows(e,i)); hit=lambda k:all(any(re.search(p,t) for _,_,t in r[:k]) for p in g)
        (f5.append if hit(5) else lambda x:None)(i); (f10.append if hit(10) else lambda x:None)(i)
        o=[bool(OFFICIAL.search(urlparse(u.strip()).hostname or "")) for u,_,_ in r]; off+=o; first_off.append(any(o[:3])); dat+=[d for _,d,_ in r]; chars.append(sum(len(t) for *_,t in r))
    sec=[(E[str(i)] if e=="exa" else L[f"{i}-{e}"])["seconds"] for i in range(1,31)]
    print(f"{e:<9} found@5 {len(f5)}/26  found@10 {len(f10)}/26  missed@10 {[i for i in GOLD if i not in f10]}  official results {sum(off)/len(off):.0%}  official in top 3 {sum(first_off)}/26  dated {sum(dat)/len(dat):.0%}  median {st.median(sec):.2f}s  max {max(sec):.2f}s  chars {st.median(chars):.0f}")
