#!/bin/bash

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
umask 077
# shellcheck disable=SC1091
source "$SCRIPT_DIR/calendar-helpers.sh"
CREDENTIALS_FILE="$SCRIPT_DIR/.credentials.json"

UPCOMING_WINDOW_SECONDS=$((30 * 60))
ALERT_POPUP_BEFORE_SECONDS=10
NERD_FONT_FREE="󱁕     "
NERD_FONT_MEETING="󰤙  "
NERD_FONT_AUTH="󰒃 cal setup"

# Show setup indicator if not set up yet
if [[ ! -f "$CREDENTIALS_FILE" ]]; then
	echo "$NERD_FONT_AUTH"
	exit 0
fi

# Read credentials
ACCESS_TOKEN=$(jq -r '.access_token' "$CREDENTIALS_FILE")
REFRESH_TOKEN=$(jq -r '.refresh_token' "$CREDENTIALS_FILE")
EXPIRY=$(jq -r '.expiry' "$CREDENTIALS_FILE")
CLIENT_ID=$(jq -r '.client_id' "$CREDENTIALS_FILE")
CLIENT_SECRET=$(jq -r '.client_secret' "$CREDENTIALS_FILE")

# Refresh token if expired
NOW=$(date +%s)
if [[ "$NOW" -ge "$EXPIRY" ]]; then
	if ! TOKEN_RESPONSE=$(
		calendar_post_form \
			"https://oauth2.googleapis.com/token" \
			client_id "$CLIENT_ID" \
			client_secret "$CLIENT_SECRET" \
			refresh_token "$REFRESH_TOKEN" \
			grant_type refresh_token
	); then
		echo "$NERD_FONT_AUTH"
		exit 0
	fi

	NEW_ACCESS_TOKEN=$(echo "$TOKEN_RESPONSE" | jq -r '.access_token // empty')
	EXPIRES_IN=$(echo "$TOKEN_RESPONSE" | jq -r '.expires_in // empty')

	if [[ -z "$NEW_ACCESS_TOKEN" ]]; then
		echo "$NERD_FONT_AUTH"
		exit 0
	fi

	ACCESS_TOKEN="$NEW_ACCESS_TOKEN"
	NEW_EXPIRY=$((NOW + EXPIRES_IN))

	# Update credentials file atomically.
	UPDATED_CREDENTIALS=$(
		jq --arg at "$ACCESS_TOKEN" --argjson exp "$NEW_EXPIRY" \
			'.access_token = $at | .expiry = $exp' "$CREDENTIALS_FILE"
	)
	if ! printf '%s\n' "$UPDATED_CREDENTIALS" |
		calendar_atomic_json_write "$CREDENTIALS_FILE"; then
		echo "$NERD_FONT_AUTH"
		exit 0
	fi
fi

# Google filters by end > timeMin and start < timeMax. Add a second to
# include an event starting exactly 30 minutes from now.
read -r ENCODED_TIME_MIN ENCODED_TIME_MAX < <(
	python3 - "$NOW" "$UPCOMING_WINDOW_SECONDS" <<'PY'
from datetime import datetime, timezone
from urllib.parse import quote
import sys

now, window = map(int, sys.argv[1:])
print(*(quote(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        for t in (now, now + window + 1)))
PY
)

# Calendars to check
CALENDAR_IDS=(
	"ramirez.justin@gmail.com"
	"justin.ramirez@gametime.co"
	"family17937415507260572102@group.calendar.google.com"
)

calendar_list_events() {
	local id encoded_id url response page
	for id in "${CALENDAR_IDS[@]}"; do
		encoded_id=$(jq -rn --arg id "$id" '$id | @uri')
		url="https://www.googleapis.com/calendar/v3/calendars/${encoded_id}/events?timeMin=${ENCODED_TIME_MIN}&timeMax=${ENCODED_TIME_MAX}&singleEvents=true"
		page=""
		while :; do
			response=$(calendar_get_with_bearer "$ACCESS_TOKEN" "$url${page:+&pageToken=$page}") || break
			jq -c '.items[]?' <<<"$response" || break
			page=$(jq -r '.nextPageToken // empty | @uri' <<<"$response")
			[[ -n "$page" ]] || break
		done
	done
}

if ! read -r EVENT_EPOCH EVENT_TIME EVENT < <(
	calendar_list_events | calendar_select_event "$NOW" "$UPCOMING_WINDOW_SECONDS"
); then
	echo "$NERD_FONT_FREE"
	exit 0
fi

EVENT_TITLE=$(echo "$EVENT" | jq -r '.summary // "No title"')

# Calculate minutes until meeting
DIFF=$((EVENT_EPOCH - NOW))
MINUTES=$((DIFF / 60))

# Display popup if meeting is about to start
if [[ "$DIFF" -gt "$ALERT_POPUP_BEFORE_SECONDS" && "$DIFF" -lt $((ALERT_POPUP_BEFORE_SECONDS + 10)) ]]; then
	EVENT_DESCRIPTION=$(echo "$EVENT" | jq -r '.description // "No description"' | head -5)
	EVENT_ATTENDEES=$(echo "$EVENT" | jq -r '.attendees[]?.email // empty' 2>/dev/null | head -10)
	POPUP_TEXT="Meeting: $EVENT_TITLE\nTime: $EVENT_TIME\n\nAttendees:\n$EVENT_ATTENDEES\n\nNotes:\n$EVENT_DESCRIPTION"
	calendar_show_popup "$POPUP_TEXT" &>/dev/null &
fi

# Print status
if (( DIFF > 0 )); then
	printf '%s Next: %s %s (%s min)\n' "$NERD_FONT_MEETING" "$EVENT_TIME" "$EVENT_TITLE" "$MINUTES"
else
	printf '%s Now: %s %s\n' "$NERD_FONT_MEETING" "$EVENT_TIME" "$EVENT_TITLE"
fi
