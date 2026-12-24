#!/bin/sh
# Run by hand with sh scripts/uptime.sh. Only the catalogue probe needs Postgres.
set -u

api=https://twiggy-api.xw4ssb6jt2abw.ap-south-1.cs.amazonlightsail.com

probe() {
    if curl -fsSL --output /dev/null --connect-timeout 4 --max-time 8 \
        --retry 2 --retry-delay 1 --retry-all-errors "$2"; then
        printf 'OK: %s\n' "$1"
    else
        printf 'DOWN: %s (%s)\n' "$1" "$2" >&2
        return 1
    fi
}

# Run in parallel so even three timeouts per endpoint take about 26 seconds.
probe 'API health' "$api/healthz" &
health=$!
probe 'Restaurant database read' "$api/api/restaurants?city=Bengaluru&limit=1" &
catalogue=$!
probe 'Web app' 'https://twiggy-genie-topaz-five.vercel.app' &
web=$!

result=0
for pid in "$health" "$catalogue" "$web"; do
    wait "$pid" || result=1
done
exit "$result"
