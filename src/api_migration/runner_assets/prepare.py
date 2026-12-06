"""Offline wheel-only preparation; no repository build hooks or network fallback."""
import json
import os
import runpy
import sys
sys.path.insert(0, "/harness")
from restrict import restrict
job = json.load(open("/job.json"))
restrict(job["memory_mib"], job["cpu_seconds"])
sys.argv = ["pip", "--isolated", "--disable-pip-version-check", "install", "--no-input",
            "--no-index", "--find-links", "/source/wheelhouse", "--require-hashes",
            "--only-binary", ":all:", "--no-deps", "--no-compile", "--no-cache-dir",
            "--progress-bar", "off", "--target", "/output", "-r", "/source/requirements.lock"]
runpy.run_module("pip", run_name="__main__")
