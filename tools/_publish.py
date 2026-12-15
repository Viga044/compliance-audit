import json
import subprocess
import sys
import urllib.request
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cred():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    out = {}
    for line in p.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k] = v
    return out["username"], out["password"]


user, tok = cred()
print("user", user, "token len", len(tok))
H = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
     "User-Agent": "compliance-audit-publish"}


def api(method, path, data=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 headers=H,
                                 data=json.dumps(data).encode() if data is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


st, me = api("GET", "/user")
if st != 200:
    print("auth fail", st, me); sys.exit(1)
login = me["login"]
print("authenticated as", login, "scopes:", me.get("plan", {}).get("name"))

st, repo = api("GET", f"/repos/{login}/compliance-audit")
if st == 404:
    st, repo = api("POST", "/user/repos", {
        "name": "compliance-audit",
        "description": "AI 陪伴类产品合规达标率实测：50 个样本、32 条检查项、可复核证据、周度增量复查",
        "private": True, "has_issues": True, "has_wiki": False, "auto_init": False,
    })
    print("create repo ->", st, repo.get("html_url") or repo.get("message"))
    if st != 201:
        sys.exit(1)
else:
    print("repo exists", repo.get("html_url"))

url = repo["html_url"] + ".git" if not repo["html_url"].endswith(".git") else repo["html_url"]

def git(*a, **kw):
    r = subprocess.run(["git"] + list(a), cwd=ROOT, capture_output=True, text=True)
    print("git", " ".join(a[:3]), "->", r.returncode, (r.stderr or "").strip()[:400])
    return r

if not os.path.exists(os.path.join(ROOT, ".git")):
    git("init", "-b", "main")
git("config", "user.name", "Viga044")
git("config", "user.email", "Viga044@users.noreply.github.com")
git("add", "-A")
st = git("status", "--porcelain")
r = git("commit", "-m", "baseline: 50 apps compliance audit report, checklist, tools, selfcheck page")
git("remote", "remove", "origin")
git("remote", "add", "origin", url)
# 用 header 方式推送，避免交互
r = subprocess.run(["git", "-c", f"http.extraheader=Authorization: Bearer {tok}", "push", "-u", "origin", "main"],
                   cwd=ROOT, capture_output=True, text=True)
print("push ->", r.returncode, (r.stderr or "").strip()[:500])
