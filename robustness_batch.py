"""Launch or collect the pinned pilot without moving the local API key."""
import argparse
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from robustness import (MODEL,CAP,INSTRUCTION,NoRedirect,key_from_local_file,
                        read_jsonl,make_jobs,summarize)
from scoring import extract_answer,is_correct

BASE="https://api.anthropic.com/v1/messages/batches"


def api(url,key,data=None):
    req=Request(url,headers={"x-api-key":key,"anthropic-version":"2023-06-01",
                             "content-type":"application/json"},
                data=json.dumps(data).encode() if data is not None else None)
    with build_opener(NoRedirect).open(req,timeout=90) as f:
        return f.read()


def params(j):
    off=j["effort"]=="off"
    return dict(model=MODEL,max_tokens=CAP,thinking={"type":"disabled" if off else "adaptive"},
        output_config={"effort":"low" if off else "medium"},
        messages=[dict(role="user",content=INSTRUCTION+"\n\n"+j["question"])])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["submit","status","collect"])
    p.add_argument("--manifest",type=Path,default=Path("robustness-manifest.jsonl"))
    p.add_argument("--receipt",type=Path,default=Path("robustness-batch-receipt.json"))
    p.add_argument("--out",type=Path,default=Path("robustness-results.jsonl"))
    p.add_argument("--confirm-new-batch", action="store_true", help="required before any new billable submission")
    a=p.parse_args()
    rows=read_jsonl(a.manifest)
    if len(rows)!=450:
        p.error("Expected 450 pinned prompt rows")
    js=make_jobs(rows)
    b=dict((f"job-{i:04}",j) for i,j in enumerate(js))
    keys={(j["lang"],j["family"],j["variant"]) for j in rows}
    families={j["family"] for j in rows}
    if len(families)!=25 or keys!={(l,f,v) for l in {"eng","yor","amh"} for f in families for v in ("original",0,1,2,3,4)}:
        p.error("Manifest cells do not match the planned design")
    if a.action=="submit":
        if not a.confirm_new_batch:
            p.error("Submission makes billable requests; explicitly confirm a new batch.")
        if a.out.exists() or a.receipt.exists():
            p.error("A receipt or result already exists; choose fresh paths for a new batch.")
    key=key_from_local_file(Path(__file__).resolve().with_name(".env"))
    try:
        if a.action=="submit":
            bound=(len(js)*CAP*.25+.05*sum(len(j["question"].encode("utf-8"))+256 for j in js))/1e6
            if bound>1: p.error("Token-cap estimate exceeds $1 at batch rates")
            import hashlib
            digest=hashlib.sha256(a.manifest.read_bytes()).hexdigest()
            with a.receipt.open("x",encoding="utf-8") as f:
                # Claim the destination first so an uncertain submit cannot be retried accidentally.
                json.dump({"status":"submitting","manifest_sha256":digest},f); f.flush()
                result=json.loads(api(BASE,key,{"requests":[{"custom_id":i,"params":params(j)} for i,j in b.items()]}))
                f.seek(0);json.dump({"id":result["id"],"manifest_sha256":digest},f);f.truncate()
            print("Batch accepted:",result["request_counts"],f"token-cap estimate ${bound:.3f}")
            return
        import hashlib
        stored=json.loads(a.receipt.read_text(encoding="utf-8"))
        if hashlib.sha256(a.manifest.read_bytes()).hexdigest()!=stored.get("manifest_sha256"):
            p.error("Manifest changed since submitting")
        batch=stored.get("id","")
        if not re.fullmatch(r"msgbatch_[A-Za-z0-9_-]+",batch):
            p.error("No confirmed batch identifier; check Claude Console before retrying")
        status=json.loads(api(BASE+"/"+batch,key))
        print(status["processing_status"],status["request_counts"])
        if a.action=="status" or status["processing_status"]!="ended":
            return
        if a.out.exists():
            p.error("Output already exists")
        raw=api(BASE+"/"+batch+"/results",key)
        result=[]
        for line in raw.splitlines():
            r=json.loads(line); j=b[r["custom_id"]]; detail=r["result"]
            if detail["type"]!="succeeded":
                result.append({**j,"http_error":detail["type"]}); continue
            msg=detail["message"]; stop=msg["stop_reason"]
            response="".join(x["text"] for x in msg["content"] if x["type"]=="text")
            pred=None if stop in {"max_tokens","refusal"} else extract_answer(response)
            result.append({**j,"model":msg["model"],"cap":CAP,"stop":stop,"response":response,
                       "correct":int(is_correct(pred,float(j["gold"]))),
                       "input_tokens":msg["usage"]["input_tokens"],"output_tokens":msg["usage"]["output_tokens"]})
        with a.out.open("x",encoding="utf-8") as f:
            for r in result:f.write(json.dumps(r,ensure_ascii=True)+"\n")
        summarize(result,js)
        ok=[r for r in result if "input_tokens" in r]
        print("Estimated batch charge USD:",round(sum(.05*r["input_tokens"]+.25*r["output_tokens"] for r in ok)/1e6,6))
    except HTTPError as e:
        p.error(f"Anthropic returned HTTP {e.code}; check Console, no automatic retry performed")


if __name__=="__main__":
    main()
