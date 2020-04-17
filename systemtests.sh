#!/bin/bash

# This script assumes it is being run from inside the system-tests container,
# with $PWD pointing to the trading-core source, and with a "$vega" binary built
# in $PWD/cmd/vega/vega.

# Run command:
#
# docker run --rm -ti -v "$PWD:/src" -w /src --entrypoint systemtests.sh docker.pkg.github.com/vegaprotocol/system-tests/system-tests:latest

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

# Config for Vega nodewallet imports
vegaimport_dir=/tmp/vegaimport

# Config for Vega nodewallet
nodewallet_passphrase="n0d3w4ll3t-p4ssphr4e3"
nodewallet_passphrase_file="$(mktemp)"
chmod 0600 "$nodewallet_passphrase_file"
echo -n "$nodewallet_passphrase" >"$nodewallet_passphrase_file"

# Config for Chain wallet: Vega
chainwallet_vega_name="wallet-vega"
chainwallet_vega_passphrase="ch41nw4ll3t-v3g4-p4ssphr4e3"

# Config for Chain wallet: Ethereum
chainwallet_ethereum_name="wallet-ethereum"
chainwallet_ethereum_passphrase="ch41nw4ll3t-3th3r3um-p4ssphr4e3"
chainwallet_ethereum_passphrase_file="$(mktemp)"
chmod 0600 "$chainwallet_ethereum_passphrase_file"
echo -n "$chainwallet_ethereum_passphrase" >"$chainwallet_ethereum_passphrase_file"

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
	echo "===" >"$veganode_logfile"
	init_veganode
	"$vega" node -C "$veganode_dir" --nodewallet-passphrase "$nodewallet_passphrase_file" 1>>"$veganode_logfile" 2>&1 &
	echo "$!" >"$veganode_pidfile"

	# vega wallet
	rm -rf "$vegawallet_dir" && mkdir -p "$vegawallet_dir" # dir must exist
	"$vega" wallet service init -r "$vegawallet_dir" --genrsakey -f 1>"$vegawallet_logfile" 2>&1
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
	find /grpc /rest -name '*Tests.py' | sort | while read -r filename
	do
		run_test "$filename"
		test "$?" -gt 0 && echo 1 >"$codefile"
	done
	code="$(cat "$codefile")"
	rm -f "$codefile"
	return "$code"
}

init_veganode() {
	rm -rf "$veganode_dir" # no need to re-create the dir
	rm -rf "$vegaimport_dir" && mkdir -p -m 0700 "$vegaimport_dir"

	"$vega" init -r "$veganode_dir" --nodewallet-passphrase "$nodewallet_passphrase_file" 1>>"$veganode_logfile" 2>&1

	# Generate chainwallet: Vega
	"$vega" wallet genkey -r "$veganode_dir" --name="$chainwallet_vega_name" --passphrase="$chainwallet_vega_passphrase" 1>>"$veganode_logfile" 2>&1
	chainwallet_vega_file="$vegaimport_dir/$chainwallet_vega_name"
	mv "$veganode_dir/wallets/$chainwallet_vega_name" "$chainwallet_vega_file"
	chmod 0600 "$chainwallet_vega_file"

	# Import chainwallet: Vega
	"$vega" nodewallet import \
		-r "$veganode_dir" \
		-c vega \
		--passphrase "$nodewallet_passphrase" \
		--wallet-passphrase "$chainwallet_vega_passphrase" \
		--wallet-path "$chainwallet_vega_file" \
		1>>"$veganode_logfile" 2>&1
	## WARNING: Do not: rm "$chainwallet_vega_file"
	##          The wallet file is not really imported. Its location is recorded.

	# Generate chainwallet: Ethereum
	tmpfile="$(geth account new --password "$chainwallet_ethereum_passphrase_file" 2>/dev/null | awk '/Path of the secret key file/ {print $NF}')" 1>>"$veganode_logfile" 2>&1
	chainwallet_ethereum_file="$vegaimport_dir/$chainwallet_ethereum_name"
	mv "$tmpfile" "$chainwallet_ethereum_file"

	# Import chainwallet: Ethereum
	"$vega" nodewallet import \
		-r "$veganode_dir" \
		-c ethereum \
		--passphrase "$nodewallet_passphrase" \
		--wallet-passphrase "$chainwallet_ethereum_passphrase" \
		--wallet-path "$chainwallet_ethereum_file" \
		1>>"$veganode_logfile" 2>&1
	## WARNING: Do not: rm "$chainwallet_ethereum_file"
	##          The wallet file is not really imported. Its location is recorded.
}

# # #

run_tests
exit "$?"
