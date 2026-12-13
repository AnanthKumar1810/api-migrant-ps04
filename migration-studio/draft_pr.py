"""Preview a verified Studio export. Publishing requires an explicit typed approval."""
import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
import engine


def checked_patch(data):
    r = data["run"]
    if data["integrity_sha256"] != engine.digest(r):
        raise ValueError("Export changed")
    candidate = r["candidate"]
    expected = engine.build_candidate(r["input"], candidate["finding_id"],
        r.get("semantic_mapping") if candidate.get("semantic_mapping") else None)
    if (not r["approved"] or not r["verification"] or r["verification"]["status"] != "passed"
            or not r["verification"].get("executed")
            or r["verification"].get("candidate_hash") != expected["candidate_hash"]
            or r["approval"]["candidate_hash"] != expected["candidate_hash"]
            or candidate["files"] != expected["files"] or candidate["diff"] != expected["diff"]):
        raise ValueError("Requires an approved candidate with matching executed checks")
    return expected["diff"], expected["candidate_hash"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("export", type=Path)
    p.add_argument("checkout", type=Path)
    p.add_argument("repository", help="owner/repo")
    p.add_argument("--base", default="main")
    p.add_argument("--publish", action="store_true")
    a = p.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", a.repository) or not re.fullmatch(r"[A-Za-z0-9][\w.-]*", a.base):
        p.error("Invalid destination or base")
    patch, digest = checked_patch(json.loads(a.export.read_text(encoding="utf8")))
    def git(*args, env=None, data=None):
        return subprocess.run(["git",*args], cwd=a.checkout, env=env, input=data,
                              check=True, capture_output=True, text=True, encoding="utf8").stdout.strip()
    parent = git("rev-parse", "HEAD")
    branch = "migration/"+digest[:12]
    url = "https://github.com/"+a.repository+".git"
    if git("ls-files","--stage") == "" or git("status","--porcelain"):
        p.error("Use a clean checkout")
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder)/"index"))
        git("read-tree",parent,env=env)
        git("apply","--cached","-",env=env,data=patch)
        preview = git("diff","--cached","--no-ext-diff","--no-textconv",parent,env=env)
        if not preview:
            p.error("No changes")
        print(url, a.base, parent, branch, digest, preview, sep="\n")
        if not a.publish:
            print("Preview only. No network calls.")
            return
        confirmation = "PUBLISH "+a.repository+" "+digest[:12]
        if input("Push this branch and open a draft PR? Type "+confirmation+" > ") != confirmation:
            raise SystemExit("Cancelled")
        if git("ls-remote",url,"refs/heads/"+a.base).split()[0] != parent:
            raise ValueError("Base changed. Review a fresh export.")
        tree = git("write-tree",env=env)
        commit = git("commit-tree",tree,"-p",parent,"-m","Apply reviewed API migration")
        git("push",url,commit+":refs/heads/"+branch)
        print("Branch pushed:",branch)
        subprocess.run(["gh","pr","create","--draft","--repo",a.repository,"--head",branch,
                        "--base",a.base,"--title","Review API migration","--body",
                        "Candidate "+digest+" passed declared checks. Inspect the diff and rerun CI."],check=True)


if __name__ == "__main__":
    main()
