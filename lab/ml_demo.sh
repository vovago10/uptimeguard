#!/bin/bash
touch /run/uglab/no-events
echo "$(date +%s) ${1:-40}" > /run/uglab/ramp
for i in $(seq 1 30); do
  curl -s -o /dev/null -X POST -A "python-requests/2.31" -d '{}' http://127.0.0.1:8090/api/upload
done
echo "ramp $(cat /run/uglab/ramp)"
