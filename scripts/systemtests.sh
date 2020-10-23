#!/bin/bash

# This script assumes it is being run from inside the system-tests container,
# with $PWD pointing to the trading-core source, and with a "$vega" binary built
# in $PWD/cmd/vega/vega.

# See README.md for a docker command to run this script.

DEFAULT_VEGA="$PWD/cmd/vega/vega"

tendermint_dir=/tmp/tendermint
tendermint_pidfile=/tmp/tendermint.pid
tendermint_logfile=/tmp/tendermint.log

veganode_dir=/tmp/veganode
veganode_pidfile=/tmp/veganode.pid
veganode_logfile=/tmp/veganode.log

vegawallet_dir=/tmp/vegawallet
vegawallet_pidfile=/tmp/vegawallet.pid
vegawallet_logfile=/tmp/vegawallet.log

vegafaucet_dir=/tmp/vegafaucet
vegafaucet_pidfile=/tmp/vegafaucet.pid
vegafaucet_logfile=/tmp/vegafaucet.log

# Config for Vega nodewallet imports
vegaimport_dir=/tmp/vegaimport

# Config for Vega nodewallet
nodewallet_passphrase="n0d3w4ll3t-p4ssphr4e3"
nodewallet_passphrase_file="$(mktemp)"
chmod 0600 "$nodewallet_passphrase_file"
echo -n "$nodewallet_passphrase" >"$nodewallet_passphrase_file"

#Confir for Vega Faucet
faucetwallet_passphrase="f4uc3tw4ll3t-v3g4-p4ssphr4e3"
faucetwallet_passphrase_file="$(mktemp)"
chmod 0600 "$faucetwallet_passphrase_file"
echo -n "$faucetwallet_passphrase" >"$faucetwallet_passphrase_file"

# Config for Chain wallet: Vega
chainwallet_vega_name="wallet-vega"
chainwallet_vega_passphrase="ch41nw4ll3t-v3g4-p4ssphr4e3"

# Config for Chain wallet: Ethereum
chainwallet_ethereum_name="wallet-ethereum"
chainwallet_ethereum_passphrase="ch41nw4ll3t-3th3r3um-p4ssphr4e3"
chainwallet_ethereum_passphrase_file="$(mktemp)"
chmod 0600 "$chainwallet_ethereum_passphrase_file"
echo -n "$chainwallet_ethereum_passphrase" >"$chainwallet_ethereum_passphrase_file"

pytest_logfile=/tmp/pytest.log
echo "===" >"$pytest_logfile"

kill_proc() {
	pidfile="$1"
	pid="$(cat "$pidfile")"
	test -n "$verbose_kill" && echo -n "Killing $pid ($pidfile) ... "
	while pgrep -F "$pidfile" 1>/dev/null ; do
		test -n "$verbose_kill" && echo -n ". "
		kill "$pid" 1>/dev/null
		sleep 1
	done
	test -n "$verbose_kill" && echo "done."
	rm -f "$pidfile"
}

run_test() {
	local code
	local codefile

	testfile="$1"
	echo -e "\n\n=== Begin $testfile ==="

	# reinit vega+tendermint
	rm -rf "$veganode_dir" "$tendermint_dir" "$vegaimport_dir"
	cp -a "$veganode_dir.backup" "$veganode_dir"
	cp -a "$tendermint_dir.backup" "$tendermint_dir"
	cp -a "$vegaimport_dir.backup" "$vegaimport_dir"

	# run vega node
	"$vega" node -C "$veganode_dir" --nodewallet-passphrase "$nodewallet_passphrase_file" 1>"$veganode_logfile" 2>&1 &
	echo "$!" >"$veganode_pidfile"

	# reinit vega wallet
	rm -rf "$vegawallet_dir"
	cp -a "$vegawallet_dir.backup" "$vegawallet_dir"

	# run vega wallet
	"$vega" wallet service run -r "$vegawallet_dir" 1>"$vegawallet_logfile" 2>&1 &
	echo "$!" >"$vegawallet_pidfile"

	# reinit vega faucet
	rm -rf "$vegafaucet_dir"
	cp -a "$vegafaucet_dir.backup" "$vegafaucet_dir"

	#run vega faucet
	"$vega" faucet run -r "$vegafaucet_dir" --passphrase "$faucetwallet_passphrase_file" 1>"$vegafaucet_logfile" 2>&1 &
	echo "$!" >"$vegafaucet_pidfile"

	# tendermint
	tendermint node --home "$tendermint_dir" 1>>"$tendermint_logfile" 2>&1 &
	echo "$!" >"$tendermint_pidfile"

	test -n "$verbose_vegawait" && echo -n "Waiting for vega+tendermint to become ready. Block height: "
	runtest=no
	for ((i=0;i<20;i++)) ; do
		stats="$(curl -s http://localhost:3003/statistics)"
		height="$(echo "$stats" | jq -r .blockHeight)"
		if test -z "$height" ; then
			test -n "$verbose_vegawait" && echo -n "z "
		elif test "$height" == null ; then
			test -n "$verbose_vegawait" && echo -n "x "
		elif test "$height" -ge 1 ; then
			test -n "$verbose_vegawait" && echo "$height ok."
			runtest=yes
			break
		else
			test -n "$verbose_vegawait" && echo -n "$height "
		fi
		sleep 1
	done

	if test "$runtest" == yes ; then
		# run test
		codefile="$(mktemp)"
		(
			pytest_opts=()
			pytest_opts+=("${pytest_mark_opts[@]}")
#			if [[ "$testfile" =~ "arallel" ]]; then
#				pytest_opts+=("--workers" "2")
#			fi "--junitxml" "result.xml"
      pytest_opts+=("-v" "-n" "auto" "--instafail" "--dist" "loadfile" )
			echo "Running: pytest ${pytest_opts[*]} $testfile"
			pytest "${pytest_opts[@]}" "${testfile}"
			echo "$?" >"$codefile"
		) 2>&1 | tee -a "$pytest_logfile"
		code="$(cat "$codefile")"
		rm -f "$codefile"
#		if test "$code" -gt 0 ; then
#			echo "pytest exited with code $code"
#			if test "$code" == 5 ; then
#				echo "pytest exits with code 5 if no tests were collected for a file, or all tests were deselected using: pytest -m somemark"
#				echo "see also https://docs.pytest.org/en/stable/usage.html#possible-exit-codes"
#				echo "Grudgingly ignoring pytest exit code 5 for $testfile."
#				code=0
#			fi
#		fi
	else
		stats="$(curl -s http://localhost:3003/statistics)"
		echo "Latest stats: $stats"
		echo "Skipping pytest."
		code=1
	fi

	# Check if the vega process died
	if ! pgrep -F "$veganode_pidfile" 1>/dev/null ; then
		echo "Vega died."
		code=1
	fi
	cat "$veganode_logfile"

	# Check if the tendermint process died
	if ! pgrep -F "$tendermint_pidfile" 1>/dev/null ; then
		echo "Tendermint died."
		cat "$tendermint_logfile"
		code=1
	fi

	if test "$sleep_after_fail" == yes ; then
		echo -e "\n\n\n"
		echo "A test failed and -z was specified. Sleeping for a day."
		echo
		echo "Files of interest:"
		echo "- $tendermint_logfile"
		echo "- $veganode_logfile"
		echo "- $vegawallet_logfile"
		echo "- $vegafaucet_logfile"
		echo
		echo "Now run: docker exec -ti system-tests /bin/bash"
		sleep 86400 || true
	fi

	# tidy up
	kill_proc "$veganode_pidfile"
	kill_proc "$vegawallet_pidfile"
	kill_proc "$tendermint_pidfile"
	kill_proc "$vegafaucet_pidfile"

	echo -e "=== End $testfile ($code) ==="
	return "$code"
}

run_tests() {
	local codefile

	init_vegatendermint
	init_vegawallet
	init_vegafaucet

	cp -a "$veganode_dir" "$veganode_dir.backup"
	cp -a "$tendermint_dir" "$tendermint_dir.backup"
	cp -a "$vegaimport_dir" "$vegaimport_dir.backup"
	cp -a "$vegawallet_dir" "$vegawallet_dir.backup"
	cp -a "$vegafaucet_dir" "$vegafaucet_dir.backup"

	codefile="$(mktemp)"
	echo 0 >"$codefile"
	if [ -n "$file_regex" ]; then
	  file_regex="/""$file_regex"
	  dir_arr=($(ls -R /CoreTesting | grep -v pycache | grep -E "$file_regex" | sed 's/.$//'))
	  if [ "${#dir_arr[@]}" -gt 0 ]; then
	    run_test "${dir_arr[@]}"
	  else
	    echo "No directories with tests found when searching: $file_regex in system-tests"
	    exit 1
	  fi
	else
	  run_test /CoreTesting
	fi
#	find /CoreTesting /rest -path /CoreTesting/devnet -prune -o -name '*_test.py' -print | grep -E "$file_regex" | sort | while read -r filename
#	do
#		    run_test "$filename"
#		    test "$?" -gt 0 && echo 1 >"$codefile"
#	done

	#fi
	code="$(cat "$codefile")"
	rm -f "$codefile"
	echo -e "\n\n=== Test summary ==="
	# grep --text -E '(^__|\[[1 ][0-9][0-9]%\]$)' "$pytest_logfile" | tr -d _
	grep -E '::.*' "$pytest_logfile"
	return "$code"
}

init_vegatendermint() {
	rm -rf "$veganode_dir" # no need to re-create the dir
	rm -rf "$vegaimport_dir" && mkdir -p "$vegaimport_dir" && chmod 0700 "$vegaimport_dir"

	test -n "$verbose_vegainit" && echo "Intialising vega"
	"$vega" init -r "$veganode_dir" --nodewallet-passphrase "$nodewallet_passphrase_file"

	test -n "$verbose_vegainit" && echo "Generating chainwallet: Vega"
	"$vega" wallet genkey -r "$veganode_dir" --name="$chainwallet_vega_name" --passphrase="$chainwallet_vega_passphrase"
	chainwallet_vega_file="$vegaimport_dir/$chainwallet_vega_name"
	mv "$veganode_dir/wallets/$chainwallet_vega_name" "$chainwallet_vega_file"
	chmod 0600 "$chainwallet_vega_file"

	test -n "$verbose_vegainit" && echo "Importing chainwallet: Vega"
	"$vega" nodewallet import \
		-r "$veganode_dir" \
		-c vega \
		--passphrase "$nodewallet_passphrase" \
		--wallet-passphrase "$chainwallet_vega_passphrase" \
		--wallet-path "$chainwallet_vega_file"
	## WARNING: Do not: rm "$chainwallet_vega_file"
	##          The wallet file is not really imported. Its location is recorded.

	test -n "$verbose_vegainit" && echo "Generating chainwallet: Ethereum"
	tmpfile="$(geth account new --password "$chainwallet_ethereum_passphrase_file" 2>/dev/null | awk '/Path of the secret key file/ {print $NF}')"
	chainwallet_ethereum_file="$vegaimport_dir/$chainwallet_ethereum_name"
	mv "$tmpfile" "$chainwallet_ethereum_file"

	test -n "$verbose_vegainit" && echo "Importing chainwallet: Ethereum"
	"$vega" nodewallet import \
		-r "$veganode_dir" \
		-c ethereum \
		--passphrase "$nodewallet_passphrase" \
		--wallet-passphrase "$chainwallet_ethereum_passphrase" \
		--wallet-path "$chainwallet_ethereum_file"
	## WARNING: Do not: rm "$chainwallet_ethereum_file"
	##          The wallet file is not really imported. Its location is recorded.

	# tendermint
	rm -rf "$tendermint_dir" # no need to re-create the dir
	tendermint init --home "$tendermint_dir"

	# Write default vega app_state to tendermint genesis file
	genesis_json="$tendermint_dir/config/genesis.json"
	# "$vega" genesis --in-place "$genesis_json"
	"$vega" genesis \
                --in-place \
                --tm-root="$tendermint_dir" \
                --vega-wallet-path="$vegaimport_dir/$chainwallet_vega_name" \
                --vega-wallet-passphrase="$chainwallet_vega_passphrase"

#	if test "$(jq -Mr .app_state "$genesis_json")" == null ; then
#		echo "Error: Failed to inject default app_state."
#		return 1
#	fi

	# Write system-tests-specific custom app_state tendermint genesis file
	vega_genesis_override_json="$(mktemp tmp.XXXXXXXX.json)"
	cat >"$vega_genesis_override_json" <<EOF
{
  "app_state": {
     "network_parameters": {
      "governance.proposal.asset.maxClose": "8760h0m0s",
      "governance.proposal.asset.maxEnact": "8760h0m0s",
      "governance.proposal.asset.minClose": "5s",
      "governance.proposal.asset.minEnact": "5s",
      "governance.proposal.asset.minProposerBalance": "0.00001",
      "governance.proposal.asset.minVoterBalance": "0.00001",
      "governance.proposal.asset.requiredMajority": "0.66",
      "governance.proposal.asset.requiredParticipation": "0.00001",
      "governance.proposal.market.maxClose": "8760h0m0s",
      "governance.proposal.market.maxEnact": "8760h0m0s",
      "governance.proposal.market.minClose": "5s",
      "governance.proposal.market.minEnact": "5s",
      "governance.proposal.market.minProposerBalance": "0.00001",
      "governance.proposal.market.minVoterBalance": "0.00001",
      "governance.proposal.market.requiredMajority": "0.66",
      "governance.proposal.market.requiredParticipation": "0.00001",
      "governance.proposal.updateMarket.maxClose": "8760h0m0s",
      "governance.proposal.updateMarket.maxEnact": "8760h0m0s",
      "governance.proposal.updateMarket.minClose": "5s",
      "governance.proposal.updateMarket.minEnact": "5s",
      "governance.proposal.updateMarket.minProposerBalance": "0.00001",
      "governance.proposal.updateMarket.minVoterBalance": "0.00001",
      "governance.proposal.updateMarket.requiredMajority": "0.66",
      "governance.proposal.updateMarket.requiredParticipation": "0.00001",
      "governance.proposal.updateNetParam.maxClose": "8760h0m0s",
      "governance.proposal.updateNetParam.maxEnact": "8760h0m0s",
      "governance.proposal.updateNetParam.minClose": "5s",
      "governance.proposal.updateNetParam.minEnact": "5s",
      "governance.proposal.updateNetParam.minProposerBalance": "0.00001",
      "governance.proposal.updateNetParam.minVoterBalance": "0.00001",
      "governance.proposal.updateNetParam.requiredMajority": "0.66",
      "governance.proposal.updateNetParam.requiredParticipation": "0.00001",
      "market.auction.maximumDuration": "168h0m0s",
      "market.auction.minimumDuration": "1s",
      "market.fee.factors.infrastructureFee": "0.001",
      "market.fee.factors.liquidityFee": "0.3",
      "market.fee.factors.makerFee": "0.004",
      "market.initialMarkPrice": "1",
      "market.margin.scalingFactor.collateralRelease": "1.4",
      "market.margin.scalingFactor.initialMargin": "1.2",
      "market.margin.scalingFactor.searchLevel": "1.1"
    }
  }
}
EOF
	override --file "$genesis_json" --override "$vega_genesis_override_json"
#	if test "$(jq -Mr .app_state.network_parameters.governance.proposal.market.minClose "$genesis_json")" '!=' "5s" ; then
#		echo "Error: Failed to inject custom app_state."
#		return 1
#	fi

	echo "Tendermint genesis app_state:"
	jq -Mr .app_state "$genesis_json"
}

init_vegawallet() {
	rm -rf "$vegawallet_dir" && mkdir -p "$vegawallet_dir" # dir must exist

	test -n "$verbose_vegainit" && echo "Intialising vega wallet"
	"$vega" wallet service init -r "$vegawallet_dir" --genrsakey -f

}

init_vegafaucet() {
	rm -rf "$vegafaucet_dir" && mkdir -p "$vegafaucet_dir" # dir must exist
	output="$(mktemp)"
	test -n "$verbose_vegainit" && echo "Intialising vega faucet"
	"$vega" faucet init -r "$vegafaucet_dir" --passphrase "$faucetwallet_passphrase_file"	| tee "$output"
	pubkey="$(awk '/^pubkey:/ {print $2}' "$output")"
	rm -f "$output"
	# Vega config file: Add the faucet pubkey
	if test -r "$veganode_dir/config.toml" ; then
		sed --in-place -e 's#BlockchainQueueWhitelist = .*$#BlockchainQueueWhitelist = ["'"$pubkey"'"]#' "$veganode_dir/config.toml"
	else
		echo "Unable to add pubkey $pubkey to BlockchainQueueWhitelist in $veganode_dir/config.toml"
		exit 1
	fi

}

parse_args() {
	# set defaults
	file_regex="."
	pytest_mark_opts=()
	sleep_after_fail=no
	verbose_kill=""
	verbose_vegainit=""
	verbose_vegawait=""
	vega="$DEFAULT_VEGA"

	# List allowed things to be settable as verbose/silent.
	allowed_vars=("kill" "vegainit" "vegawait")
	allowed_vars_regex="^(all$(for v in "${allowed_vars[@]}" ; do echo -n "|$v" ; done))$"

	while getopts 'f:m:s:v:x:zh' flag; do
		case "$flag" in
		f)
			file_regex="$OPTARG"
			;;
		m)
			pytest_mark_opts=("-m" "$OPTARG")
			;;
		z)
			sleep_after_fail=yes
			;;
		[sv])
			if echo "$OPTARG" | grep -qE "$allowed_vars_regex" ; then
				val=""
				test "$flag" == v && val=true
				if test "$OPTARG" == all ; then
					# Set all vars.
					for v in "${allowed_vars[@]}" ; do
						eval "verbose_$v='$val'"
					done
				else
					# Set one var
					eval "verbose_$OPTARG='$val'"
				fi
			else
				echo "Invalid option argument for -$flag: $OPTARG"
				return 1
			fi
			;;
		x)
			vega="$OPTARG"
			;;
		h)
			echo "Command line arguments:"
			echo
			echo "    -f regex          Run only pytest directories that match regex. Default: \".\" (i.e. run all pytest files)"
			echo "    -m somemark       (Optional) Use specified pytest mark (See @pytest.mark.somemark in py files)"
			echo "    -v thing          Make \"thing\" verbose"
			echo "    -s thing          Make \"thing\" silent"
			echo "    -x /path/to/vega  Use specified vega binary (default: $DEFAULT_VEGA)"
			echo "    -z                Sleep for a day after a failed test. Use locally only, not in CI."
			echo
			echo "Valid values for \"thing\":"
			echo
			for v in "${allowed_vars[@]}" ; do
				echo "    $v"
			done
			return 1
			;;
		*)
			echo "Invalid option: $flag"
			return 1
			;;
		esac
	done

	if ! test -x "$vega" ; then
		echo "File not found or not executable: $vega"
		return 1
	fi
}

# # #

parse_args "$@" || exit 1
run_tests
exit "$?"
