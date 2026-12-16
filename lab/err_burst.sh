#!/bin/bash
end=$(( $(date +%s) + ${1:-240} ))
while [ "$(date +%s)" -lt "$end" ]; do
  for i in 1 2 3 4 5 6; do curl -s -o /dev/null -A curl/8.5.0 http://127.0.0.1:8090/error & done
  sleep 1
done
