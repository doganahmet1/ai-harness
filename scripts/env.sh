#!/usr/bin/env bash
# Salt okunur ortam özeti. Hiçbir şeyi değiştirmez.
echo "== sistem";  uname -m; nproc; python3 --version
echo "== bellek";  free -h | head -3
echo "== disk";    df -h "$HOME" | tail -1
echo "== gpu";     nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu --format=csv,noheader 2>/dev/null
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader 2>/dev/null
echo "== model sunucuları"
for url in http://localhost:11434/v1/models http://localhost:8001/v1/models http://localhost:8000/v1/models; do
  out=$(curl -s -m 3 "$url" 2>/dev/null | python3 -c 'import sys,json; print([m["id"] for m in json.load(sys.stdin).get("data",[])])' 2>/dev/null)
  echo "$url -> ${out:-erişilemedi}"
done
echo "== dinlenen portlar"
ss -ltn | awk 'NR>1{print $4}' | sed 's/.*://' | sort -un | tr '\n' ' '; echo
echo "== internet"
curl -s -m 5 -o /dev/null -w "github.com %{http_code}\n" https://github.com
curl -s -m 5 -o /dev/null -w "duckduckgo %{http_code}\n" https://html.duckduckgo.com/html/
