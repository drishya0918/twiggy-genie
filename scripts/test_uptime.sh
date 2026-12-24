#!/bin/sh
# Run from the repo root. Stub curl so these tests never contact the live app.
set -eu

curl() {
    for url do :; done
    case "$url" in
        https://*/healthz) endpoint=health ;;
        https://*/api/restaurants\?city=Bengaluru\&limit=1) endpoint=catalogue ;;
        https://twiggy-genie-topaz-five.vercel.app) endpoint=web ;;
        *) return 2 ;;
    esac
    [ "$fail" != "$endpoint" ] && [ "$fail" != all ]
}

for fail in none health catalogue web all; do
    status=0
    output=$( . ./scripts/uptime.sh 2>&1 ) || status=$?
    case "$fail" in
        none)
            [ "$status" = 0 ]
            [ "$(printf '%s\n' "$output" | grep -c '^OK:')" = 3 ]
            continue ;;
        health) expected='API health' ;;
        catalogue) expected='Restaurant database read' ;;
        web) expected='Web app' ;;
        all)
            [ "$status" = 1 ]
            [ "$(printf '%s\n' "$output" | grep -c '^DOWN:')" = 3 ]
            continue ;;
    esac
    [ "$status" = 1 ]
    printf '%s\n' "$output" | grep -F "DOWN: $expected" >/dev/null
done
