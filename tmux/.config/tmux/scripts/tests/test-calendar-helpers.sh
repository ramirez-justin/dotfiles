#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck disable=SC1091
source "$SCRIPT_DIR/calendar-helpers.sh"

TEST_DIR=$(mktemp -d)
trap 'rm -rf "$TEST_DIR"' EXIT
export TMPDIR="$TEST_DIR"
export TMUX_CAPTURE="$TEST_DIR/tmux-args"
export TMUX_CONTENT_CAPTURE="$TEST_DIR/tmux-content"
export CURL_CAPTURE="$TEST_DIR/curl-args"
export CURL_STDIN_CAPTURE="$TEST_DIR/curl-stdin"
mkdir -p "$TEST_DIR/bin"

cat >"$TEST_DIR/bin/less" <<'STUB'
#!/bin/bash
[[ "$1" == "--" ]]
cat "$2" >/dev/null
STUB
chmod +x "$TEST_DIR/bin/less"

cat >"$TEST_DIR/bin/tmux" <<'STUB'
#!/bin/bash
printf '%s\n' "$@" >"$TMUX_CAPTURE"
popup_environment=""
popup_command=""
while (($#)); do
    case "$1" in
        -e)
            shift
            popup_environment=$1
            ;;
        -E)
            shift
            popup_command=$1
            ;;
    esac
    shift
done
export "$popup_environment"
cat "$CALENDAR_POPUP_FILE" >"$TMUX_CONTENT_CAPTURE"
bash -c "$popup_command"
STUB
chmod +x "$TEST_DIR/bin/tmux"

cat >"$TEST_DIR/bin/curl" <<'STUB'
#!/bin/bash
printf '%s\n' "$@" >"$CURL_CAPTURE"
cat >"$CURL_STDIN_CAPTURE"
case "${!#}" in
    *gmail.com*pageToken=*) printf '%s\n' "$PERSONAL_PAGE_2" ;;
    *gmail.com*) printf '%s\n' "$PERSONAL_EVENTS" ;;
    *gametime.co*) printf '%s\n' "$WORK_EVENTS" ;;
    *) printf '%s\n' '{}' ;;
esac
STUB
chmod +x "$TEST_DIR/bin/curl"
PATH="$TEST_DIR/bin:$PATH"

assert_not_in_file() {
    local needle=$1
    local file=$2
    if grep -F "$needle" "$file"; then
        echo "unexpected sensitive value in $file" >&2
        exit 1
    fi
}

marker="$TEST_DIR/injected"
payload="quote ' ; touch $marker ; \$(touch $marker) ; \`touch $marker\`
second line"
calendar_show_popup "$payload"

[[ ! -e "$marker" ]]
if grep -F "$payload" "$TMUX_CAPTURE"; then
    echo "popup payload leaked into tmux arguments" >&2
    exit 1
fi
popup_setting=$(grep '^CALENDAR_POPUP_FILE=' "$TMUX_CAPTURE")
popup_file=${popup_setting#CALENDAR_POPUP_FILE=}
[[ ! -e "$popup_file" ]]
[[ "$(cat "$TMUX_CONTENT_CAPTURE")" == "$payload" ]]

credentials="$TEST_DIR/credentials.json"
printf '%s\n' '{"valid":true}' >"$credentials"
chmod 600 "$credentials"
if printf '%s\n' 'not-json' | calendar_atomic_json_write "$credentials"; then
    echo "invalid JSON unexpectedly succeeded" >&2
    exit 1
fi
[[ "$(cat "$credentials")" == '{"valid":true}' ]]

printf '%s\n' '{"token":"safe"}' |
    calendar_atomic_json_write "$credentials"
[[ "$(stat -f %Lp "$credentials")" == "600" ]]
jq -e '.token == "safe"' "$credentials" >/dev/null

authorization_code="code-sensitive"
client_secret="client-sensitive"
calendar_post_form \
    "https://oauth2.example/token" \
    code "$authorization_code" \
    client_secret "$client_secret" >/dev/null
assert_not_in_file "$authorization_code" "$CURL_CAPTURE"
assert_not_in_file "$client_secret" "$CURL_CAPTURE"
grep -F 'code=code-sensitive' "$CURL_STDIN_CAPTURE" >/dev/null
grep -F 'client_secret=client-sensitive' "$CURL_STDIN_CAPTURE" >/dev/null

access_token="bearer-sensitive"
calendar_get_with_bearer \
    "$access_token" "https://calendar.example/events" >/dev/null
assert_not_in_file "$access_token" "$CURL_CAPTURE"
grep -F "Authorization: Bearer $access_token" \
    "$CURL_STDIN_CAPTURE" >/dev/null

# Run the status script with a fixed local time and no live credentials or API.
cp "$SCRIPT_DIR/cal.sh" "$SCRIPT_DIR/calendar-helpers.sh" "$TEST_DIR/"
printf '%s\n' '{"access_token":"test","expiry":2000000000}' >"$TEST_DIR/.credentials.json"
cat >"$TEST_DIR/bin/date" <<'STUB'
#!/bin/bash
if [[ "$*" == '+%s' ]]; then
    printf '%s\n' '1773186000' # 2026-03-10 23:40:00 UTC
else
    # Pin the clock for the pre-fix script as well.
    /bin/date -j -f '%Y-%m-%d %H:%M:%S' '2026-03-10 23:40:00' '+%Y-%m-%dT%H:%M:%SZ'
fi
STUB
chmod +x "$TEST_DIR/bin/date"
export TZ=UTC PERSONAL_EVENTS WORK_EVENTS PERSONAL_PAGE_2
PERSONAL_PAGE_2='{}'

assert_status() {
    local expected=$1
    local status
    status=$(bash "$TEST_DIR/cal.sh")
    if [[ "$status" != *"$expected" ]]; then
        printf 'Expected status ending in <%s>, got <%s>\n' "$expected" "$status" >&2
        exit 1
    fi
}

PERSONAL_EVENTS='{"items":[
    {"summary":"Ongoing","start":{"dateTime":"2026-03-10T22:00:00Z"},"end":{"dateTime":"2026-03-11T00:00:00Z"}},
    {"summary":"Personal","start":{"dateTime":"2026-03-10T19:50:00-04:00"}}
]}'
WORK_EVENTS='{"items":[{"summary":"Standup","start":{"dateTime":"2026-03-10T23:45:00Z"}}]}'
assert_status 'Next: 23:45 Standup (5 min)'

WORK_EVENTS='{}'
assert_status 'Next: 23:50 Personal (10 min)'

PERSONAL_EVENTS='{"items":[{"summary":"Ongoing","start":{"dateTime":"2026-03-10T22:00:00Z"},"end":{"dateTime":"2026-03-11T00:00:00Z"}}]}'
assert_status 'Now: 22:00 Ongoing'

PERSONAL_EVENTS='{"nextPageToken":"more+events","items":[{"start":{"date":"2026-03-10"}}]}'
PERSONAL_PAGE_2='{"items":[{"summary":"Midnight sync","start":{"dateTime":"2026-03-11T00:10:00Z"}}]}'
assert_status 'Next: 00:10 Midnight sync (30 min)'
grep -F 'timeMax=2026-03-11T00%3A10%3A01Z' "$CURL_CAPTURE" >/dev/null

PERSONAL_PAGE_2='{"items":[{"summary":"Too late","start":{"dateTime":"2026-03-11T00:10:01Z"}}]}'
assert_status '󱁕     '
