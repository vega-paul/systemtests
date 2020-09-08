#!/bin/bash

# in Drone? (https://docker-runner.docs.drone.io/configuration/environment/variables/)
if ! test -n "${DRONE:-}" ; then
	echo "This script is designed to be run from Drone."
	exit 1
fi

# Run all system-tests on PRs to master. Run a limited set of tests otherwise.
pytest_mark_opts=()
if test "$DRONE_TARGET_BRANCH" '!=' master ; then
	pytest_mark_opts=("-m" "must_pass_dev")
fi

# Run system-tests, using previously built executable with custom Governance parameters.
codefile="$(mktemp)"
logfile="$(mktemp)"
(
	/usr/local/bin/systemtests.sh \
		"${pytest_mark_opts[@]}" \
		-x "$PWD/cmd/vega/vega-linux-amd64" \
		-v all
	echo "$?" >"$codefile"
) 2>&1 | tee "$logfile"

if test "$(cat "$codefile")" == 0 ; then
	echo "All tests passed."
	exit 0
fi
rm "$codefile"

# system-tests failed

# Notify Slack
msg="system-tests failed for PR#$DRONE_PULL_REQUEST (\`$DRONE_SOURCE_BRANCH\` -> \`$DRONE_TARGET_BRANCH\`)"
datafile="$(mktemp)"
cat >"$datafile" <<EOF
{
	"channel": "#tradingcore-notify",
	"icon_emoji": ":robot:",
	"text": $(python3 -c "import json,sys;print(json.dumps(sys.argv[1]))" "$msg"),
	"username":"nagbot"
}
EOF
curl -s -XPOST -d "$(cat "$datafile")" "$SLACK_HOOK_URL"
rm -f "$datafile"

if test "$DRONE_TARGET_BRANCH" '!=' master ; then
	exit 1
fi

# Make Github PR comment
commentfile="$(mktemp)"
(
	echo "system-tests failed."
	echo
	echo "\`\`\`"
	grep --text -A1000 "=== Test summary ===" "$logfile" || echo "No test summary found"
	echo "\`\`\`"
) >"$commentfile"
rm -f "$logfile"
datafile="$(mktemp)"
cat >"$datafile" <<EOF
{
	"body": $(python3 -c "import json,sys;print(json.dumps(sys.argv[1]))" "$(cat "$commentfile")")
}
EOF
curl -s -XPOST \
	-H "Accept: application/vnd.github.v3+json" \
	-H "Authorization: token $GITHUB_API_TOKEN" \
	-d "$(cat "$datafile")" \
	"https://api.github.com/repos/vegaprotocol/vega/issues/$DRONE_PULL_REQUEST/comments" 1>/dev/null
rm -f "$datafile"

exit 1
