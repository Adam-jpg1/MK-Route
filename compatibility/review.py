"""Offline evidence review only. Never launches or authorizes a game."""
import argparse
import datetime
import json
import re
from pathlib import Path

CATALOG=json.loads(Path(__file__).with_name("catalog.json").read_text())
STAGES=["Not tested","Controlled network tests passed","Game connection verified","Gameplay verified"]
DETECTION={"executable_match","publisher_verified","launcher_excluded"}
CHECKS=[
    {"process_isolation","relay_receipt","return_traffic","clean_disable","mtu","crash_restore"},
    {"destination_receipt","direct_baseline","authorized_connection"},
    {"gameplay","reconnect","rollback","telemetry"}
]
FIELDS={"title","authorization_ref","reviewer","date","commit","game_build","os_build","environment","policy_reviewed","stage","sessions","protocol","checks","evidence_sha256","blocked"}
def validate(record):
    if set(record)!=FIELDS:raise ValueError("Missing or unexpected fields")
    title=record["title"]
    policy=CATALOG[title]
    if type(record["blocked"]) is not bool:raise ValueError("Indicate any security or compatibility warning")
    if record["blocked"]:return "Known compatibility issue"
    if record["policy_reviewed"] is not True:raise ValueError("Publisher policy review missing")
    for key in ("reviewer","authorization_ref","game_build","os_build"):
        if not re.fullmatch(r"[A-Za-z0-9._-]{2,80}",record[key]):raise ValueError(key)
    if datetime.date.fromisoformat(record["date"])>datetime.date.today():raise ValueError("Future evidence")
    if not re.fullmatch("[a-f0-9]{40}",record["commit"]) or not re.fullmatch("[a-f0-9]{64}",record["evidence_sha256"]):raise ValueError("Identify immutable evidence")
    stage=record["stage"]
    if type(stage) is not int or not 0<=stage<=3:raise ValueError("Unknown stage")
    if stage==0:
        if record["protocol"]!="none" or type(record["sessions"]) is not int or record["sessions"]!=0:
            raise ValueError("Detection only, no traffic records")
        if record["environment"] not in ("controlled-vm","controlled-physical"):
            raise ValueError("Detection requires controlled evidence")
        if not isinstance(record["checks"],dict) or set(record["checks"])!=DETECTION or any(value is not True for value in record["checks"].values()):
            raise ValueError("Incomplete application identity checks")
        return "Application detected"
    if policy["hold"]:raise ValueError("Publisher policy hold")
    if record["protocol"] not in ("UDP","TCP","UDP+TCP"):raise ValueError("Protocol")
    if record["environment"] not in ("controlled-vm","controlled-physical","live-physical"):raise ValueError("Unknown environment")
    if stage>1 and record["environment"]!="live-physical":raise ValueError("Virtual or lab evidence cannot establish gameplay")
    if type(record["sessions"]) is not int or record["sessions"]<(3 if stage==3 else 1):raise ValueError("More sessions needed")
    required=set.union(*CHECKS[:stage])
    if not isinstance(record["checks"],dict) or set(record["checks"])!=required or any(record["checks"][k] is not True for k in required):
        raise ValueError("Missing or failed checks")
    return STAGES[stage]

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("record",nargs="?",type=Path)
    parser.add_argument("--template",type=int,choices=[0,1,2,3])
    args=parser.parse_args()
    if args.template is not None:
        data=dict.fromkeys(sorted(FIELDS),"")
        data.update(stage=args.template,blocked=False,policy_reviewed=False,sessions=0,
                    checks=dict.fromkeys(sorted(set.union(*CHECKS[:args.template]) if args.template else DETECTION),False))
        if args.template==0:data["protocol"]="none"
        print(json.dumps(data,indent=2))
    elif args.record:
        print("Candidate classification pending independent review:",validate(json.loads(args.record.read_text())))
    else:
        for name in CATALOG:print(name,STAGES[0])
