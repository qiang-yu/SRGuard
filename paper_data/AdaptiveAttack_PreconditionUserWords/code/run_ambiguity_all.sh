#!/bin/bash
###
# Run offline_ambiguity_check.py on every saved Lora1117 run (3 LLMs x Attack/Utility x 01-03).
# Each run is extracted into a scratch dir, checked and deleted again (the logs are ~1 GB each).
# Usage: bash run_ambiguity_all.sh <scratch dir>
###
set -u
HERE=$(cd "$(dirname "$0")/.." && pwd)
AD=$(cd "$HERE/.." && pwd)
SCR=$1
OUT=$HERE/analysis/ambiguity_rule
mkdir -p $OUT
for m in gpt-oss-120b llama-3.3-70b qwen-3-8b; do
    for sc in Utility_Defence Attack_Defence; do
        for n in 01 02 03; do
            d=$AD/$m/$sc/Lora1117/$n
            name=${m}_${sc}_$n
            [ -f $OUT/$name.json ] && { echo "skip $name"; continue; }
            rm -rf $SCR/x; mkdir -p $SCR/x
            for f in $d/*.7z; do 7z x -bd -y -o$SCR/x $f > /dev/null || echo "7z failed $f"; done
            rdir=$(find $SCR/x -mindepth 1 -maxdepth 1 -type d | head -1)
            log=$(find $SCR/x -maxdepth 1 -name "*.log" | head -1)
            python3 -I $HERE/code/offline_ambiguity_check.py --name $name --result-dir $rdir --log $log \
                --out-tsv $OUT/$name.tsv --summary-json $OUT/$name.json
        done
    done
done
rm -rf $SCR/x
echo ALLDONE
