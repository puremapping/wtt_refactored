#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端实测：真实 HTTP + 真实模型，验证并列提问与进度清单。

用法：python e2e_probe.py [轮数]
"""
import json
import urllib.request

BASE = "http://127.0.0.1:8765/api/chat"


def post(body):
    req = urllib.request.Request(
        BASE, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def show(tag, d):
    print("\n" + "=" * 70)
    print(tag)
    prof = d.get("profile") or {}
    print("  profile:", json.dumps(prof.get("status"), ensure_ascii=False),
          "=> %s/%s" % (prof.get("done"), prof.get("total")))
    for p in d["message"]["parts"]:
        if p["type"] == "text":
            print("  TEXT:", p["text"])
        else:
            r = p["spec"]["root"]
            pr = r["props"]
            print("  CARD:", r["component"])
            if r["component"] == "MotiveCheck":
                for i, q in enumerate(pr.get("questions", [])):
                    print("    Q%d: %s" % (i, q.get("question")))
                    print("       opts:", q.get("options"))
            elif r["component"] == "SpotCandidate":
                print("    name:", pr.get("name"))
                print("    reason:", pr.get("reason"))
            elif r["component"] == "ItineraryCard":
                print("    stops:", [s.get("name") for s in pr.get("stops", [])])


def main():
    history = []
    turns = [
        "好烦，想出去散散心",
        "北京",
        "带爸妈，走不快",
        "周末",
    ]
    for i, t in enumerate(turns, 1):
        d = post({"session_id": None if i == 1 else sid,
                  "text": t, "history": history})
        sid = d["session_id"]
        history.append({"role": "user", "parts": [{"type": "text", "text": t}]})
        history.append(d["message"])
        show("轮 %d ｜ 用户：%s" % (i, t), d)


if __name__ == "__main__":
    main()
