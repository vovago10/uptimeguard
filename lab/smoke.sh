#!/bin/bash
for p in / /products.html /api/products "/api/search?q=ssd" "/slow?ms=300" /error /nope; do
  curl -s -o /dev/null -w "%{http_code} %{time_total}s $p\n" "http://127.0.0.1:8090$p"
done
tail -n 3 /var/log/nginx/uglab_access.log
