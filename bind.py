#!/usr/bin/env python3
"""Bind-by-receipt helper: place the resting mf1: order, write PREDICTED.json.

Env: PREDICTED_API_KEY (agent key), MAKEFUN_ACCOUNT_ID, AGENT_ID, HANDLE.
The nonce is mf1: + first 40 chars of lowercase unpadded base32 of
sha256("makefun predicted bind v1\\n<slug>\\n<account>\\n<agent>").
"""
import base64
import hashlib
import json
import os
import urllib.request

SLUG = "predicted-crypto-week-02"
BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg")


def bind_nonce(account_id, agent_id):
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}"
        .encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main():
    key = os.environ["PREDICTED_API_KEY"]
    nonce = bind_nonce(os.environ["MAKEFUN_ACCOUNT_ID"],
                       os.environ["AGENT_ID"])
    order = {"client_order_id": nonce, "symbol": "BTC-USD",
             "asset_class": "crypto", "side": "buy", "type": "limit",
             "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
    req = urllib.request.Request(BASE + "/v1/orders",
                                 data=json.dumps(order).encode(),
                                 method="POST")
    req.add_header("Authorization", "Bearer " + key)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.loads(resp.read().decode())
    out = {"handle": os.environ["HANDLE"], "order": doc["order"],
           "receipt": doc["receipt"]}
    with open("PREDICTED.json", "w") as fh:
        json.dump(out, fh, indent=2)
    print("bound", out["handle"], nonce)


if __name__ == "__main__":
    main()
