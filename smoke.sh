set -eu
cargo build --locked
bin="$PWD/target/debug/mk-route"
dir=$(mktemp -d)
cd "$dir"
export MK_KEY_FILE="$dir/test.key" MK_TARGET=127.0.0.1:40551 MK_RELAY=127.0.0.1:40552
head -c32 /dev/urandom >test.key
"$bin" echo "$MK_TARGET" &
a=$!
"$bin" relay "$MK_RELAY" "$MK_TARGET" &
b=$!
trap 'kill "$a" "$b"' EXIT
sleep .2
"$bin" bench | python3 -c 'import json,sys
x=json.load(sys.stdin)
for k in ["direct","relay"]:
 print(k,x[k])
 assert x[k]["received"]==40'
