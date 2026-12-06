#!/bin/sh
# This Vercel VM needs an unmasked outer /proc before nested unprivileged bwrap.
# The inner worker still creates its own user/PID/network namespaces and drops caps.
set -eu
if [ "$#" -eq 0 ]; then
    echo 'Usage: sh tools/vercel_private_proc.sh /absolute/path/to/python command...' >&2
    exit 2
fi
if [ "$(id -u)" -eq 0 ]; then
    exec unshare --mount --pid --fork --mount-proc "$@"
fi
exec sudo unshare --mount --pid --fork --mount-proc "$@"
