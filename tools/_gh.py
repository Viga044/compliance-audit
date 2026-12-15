import json
import subprocess
import sys
import os
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                   capture_output=True, text=True)
out = {}
for line in p.stdout.splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        out[k] = v
tok = out["password"]
H = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
     "User-Agent": "compliance-audit-publish"}


def api(method, path, data=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method, headers=H,
                                 data=json.dumps(data).encode() if data is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode() or "{}"
            return r.status, json.loads(body)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


st, r = api("PATCH", "/repos/Viga044/compliance-audit", {"private": False})
print("make public ->", st, r.get("private"), r.get("html_url") if st == 200 else r.get("message"))

st, r = api("GET", "/repos/Viga044/compliance-audit/pages")
print("pages before ->", st, r.get("status", r.get("message", "")))
if st == 404:
    st, r = api("POST", "/repos/Viga044/compliance-audit/pages", {"build_type": "workflow"})
    print("enable pages ->", st, r.get("status", r.get("message", "")))
else:
    st, r = api("POST", "/repos/Viga044/compliance-audit/pages/builds", {})
    print("rebuild pages ->", st, r.get("status", r.get("message", "")))

st, r = api("POST", "/repos/Viga044/compliance-audit/actions/workflows/pages.yml/dispatches",
            {"ref": "main"})
print("dispatch workflow ->", st, r.get("message", "ok"))
