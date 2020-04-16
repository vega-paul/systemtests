#!/bin/bash

# This script assumes it is being run from inside the system-tests container,
# with $PWD pointing to the trading-core source, and with a vega binary built
# in $PWD/cmd/vega/vega.

# Run command:
#
# docker run --rm -ti \
#     -v "$PWD:/src" -w /src --entrypoint systemtests.sh \
#     docker.pkg.github.com/vegaprotocol/system-tests/system-tests:latest

vega="$PWD/cmd/vega/vega"
if ! test -x "$vega" ; then
	echo "Cannot find $vega"
	exit 1
fi

tendermint_dir=/tmp/tendermint
tendermint_pidfile=/tmp/tendermint.pid
tendermint_logfile=/tmp/tendermint.log

veganode_dir=/tmp/veganode
veganode_pidfile=/tmp/veganode.pid
veganode_logfile=/tmp/veganode.log

vegawallet_dir=/tmp/vegawallet
vegawallet_pidfile=/tmp/vegawallet.pid
vegawallet_logfile=/tmp/vegawallet.log

kill_proc() {
	pidfile="$1"
	pid="$(cat "$pidfile")"
	# echo -n "Killing $pid ..."
	while pgrep -F "$pidfile" 1>/dev/null ; do
		# echo -n " X"
		kill "$pid"
		sleep 1
	done
	# echo " done."
	rm -f "$pidfile"
}

run_test() {
	local code
	testfile="$1"
	echo "=== $testfile ==="

	# vega node
	rm -rf "$veganode_dir" # no need to re-create the dir
	"$vega" init -r "$veganode_dir" 1>"$veganode_logfile" 2>&1
	"$vega" node -C "$veganode_dir" 1>>"$veganode_logfile" 2>&1 &
	echo "$!" >"$veganode_pidfile"

	# vega wallet
	rm -rf "$vegawallet_dir" && mkdir -p "$vegawallet_dir" # dir must exist
	"$vega" wallet service init --genrsakey -f -r "$vegawallet_dir" 1>"$vegawallet_logfile" 2>&1
	"$vega" wallet service run -r "$vegawallet_dir" 1>>"$vegawallet_logfile" 2>&1 &
	echo "$!" >"$vegawallet_pidfile"

	# tendermint
	rm -rf "$tendermint_dir" # no need to re-create the dir
	tendermint init --home "$tendermint_dir" 1>"$tendermint_logfile" 2>&1
	tendermint node --home "$tendermint_dir" 1>>"$tendermint_logfile" 2>&1 &
	echo "$!" >"$tendermint_pidfile"

	# tests
	PYTHONPATH=/grpc/generated pytest "$testfile"
	code="$?"
	if test "$code" -gt 0 ; then
		echo "pytest exited with code $code"
	fi

	# Check if the vega process died
	if ! pgrep -F "$veganode_pidfile" 1>/dev/null ; then
		cat "$veganode_logfile"
		code=1
	fi

	# tidy up
	kill_proc "$veganode_pidfile"
	kill_proc "$vegawallet_pidfile"
	kill_proc "$tendermint_pidfile"

	return "$code"
}

run_tests() {
	codefile="$(mktemp)"
	echo 0 >"$codefile"
	find /grpc/ -name '*Tests.py' | sort | while read -r filename
	do
		run_test "$filename"
		test "$?" -gt 0 && echo 1 >"$codefile"
	done
	code="$(cat "$codefile")"
	rm -f "$codefile"
	return "$code"
}

# # #

run_tests
exit "$?"
