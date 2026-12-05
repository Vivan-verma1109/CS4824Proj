"""Summarize the paired MGSM-Pro robustness check from saved responses."""
import argparse
import json
import os
from pathlib import Path
import random
import statistics
from urllib.request import HTTPRedirectHandler
from scoring import extract_answer, is_correct

MODEL = "claude-haiku-5-5"
CAP = 4096
INSTRUCTION = ("Solve the following math problem. "
               "Finish with a final line in exactly this form: Answer: <number>")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def make_jobs(rows):
    jobs = []
    for row in rows:
        for effort in ("off", "medium"):
            jobs.append({**row, "effort": effort})
    random.Random(4824).shuffle(jobs)
    return jobs


def key_from_local_file(path):
    # Project convention: one literal assignment in the user's ignored .env.
    current=os.getenv("ANTHROPIC_API_KEY")
    if current:
        return current
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and name.strip()=="ANTHROPIC_API_KEY":
            value=value.strip()
            if value.startswith(("'",'"')) and value[-1:]==value[0]:
                value=value[1:-1]
            else:
                value=value.split(" #",1)[0].strip()
            if value.startswith("sk-ant-") and not any(c.isspace() for c in value):
                return value
    raise ValueError("ANTHROPIC_API_KEY was not found in the local .env")


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def identity(row):
    return row["lang"], row["family"], row["variant"], row["effort"]


def usage(rows):
    inp=sum(r["input_tokens"] for r in rows if "input_tokens" in r)
    out=sum(r["output_tokens"] for r in rows if "output_tokens" in r)
    return {"input_tokens":inp,"output_tokens":out,"estimated_usd_at_standard_rate":round((.10*inp+.50*out)/1e6,5)}


def summarize(result,jobs):
    if len(result)!=len(jobs) or set(map(identity,result))!=set(map(identity,jobs)) or any("http_error" in r for r in result):
        raise ValueError("Run is incomplete; do not report accuracy from it")
    by={identity(r):r for r in result}
    langs=sorted({j["lang"] for j in jobs})
    families=sorted({j["family"] for j in jobs})
    variants=sorted({j["variant"] for j in jobs if j["variant"]!="original"})
    if len(variants)!=5:
        raise ValueError("Need exactly five variants")
    print(usage(result))
    rng=random.Random(4824)
    def pct_ci(xs):
        ordered=sorted(100*statistics.mean(rng.choices(xs,k=len(xs))) for _ in range(10000))
        return tuple(round(ordered[k],2) for k in [249,9749])
    family_effect={}
    for l in langs:
        def y(f,v,e): return by[l,f,v,e]["correct"]
        def delta(f,v): return y(f,v,"medium")-y(f,v,"off")
        og=[delta(f,"original") for f in families]
        vg=[statistics.mean(delta(f,v) for v in variants) for f in families]
        effect=[b-a for a,b in zip(og,vg)]
        family_effect[l]=effect
        for group,vs in (("original",["original"]),("variants",variants)):
            for effort in ("off","medium"):
                items=[by[l,f,v,effort] for f in families for v in vs]
                print(l,group,effort,sum(r["correct"] for r in items),len(items),
                      "cap_stops",sum(r["stop"]=="max_tokens" for r in items))
        print(l,"variant_minus_original_gain_pp",round(100*statistics.mean(effect),2),pct_ci(effect))
    if "eng" in family_effect:
        for l,effect in family_effect.items():
            if l=="eng": continue
            gap=[b-a for a,b in zip(family_effect["eng"],effect)]
            print(l,"differential_vs_English_pp",round(100*statistics.mean(gap),2),pct_ci(gap))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["summarize"])
    p.add_argument("manifest",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    try:
        jobs=make_jobs(read_jsonl(args.manifest))
        summarize(read_jsonl(args.out),jobs)
    except (ValueError,OSError) as e:
        p.error(str(e))
