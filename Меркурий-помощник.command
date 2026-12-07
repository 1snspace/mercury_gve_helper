#!/bin/bash
cd "$(dirname "$0")"
if ! curl -s -o /dev/null http://127.0.0.1:8000/admin; then
  nohup python3 run.py > /tmp/mercury_helper.log 2>&1 &
  for i in {1..30}; do
    sleep 1
    curl -s -o /dev/null http://127.0.0.1:8000/admin && break
  done
fi
open http://127.0.0.1:8000/admin
