#!/bin/bash -e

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

test_reports_dir=/tmp/test_reports
# Config for Vega nodewallet imports
vegaimport_dir=/tmp/vegaimport

# Config for Vega nodewallet
nodewallet_passphrase_file="$(mktemp)"
chmod 0600 "$nodewallet_passphrase_file"
echo -n "n0d3w4ll3t-p4ssphr4e3" >"$nodewallet_passphrase_file"

#Confir for Vega Faucet
faucetwallet_passphrase_file="$(mktemp)"
chmod 0600 "$faucetwallet_passphrase_file"
echo -n "f4uc3tw4ll3t-v3g4-p4ssphr4e3" >"$faucetwallet_passphrase_file"

# Config for Chain wallet: Vega
chainwallet_vega_name="wallet-vega"
chainwallet_vega_passphrase_file="$(mktemp)"
chmod 0600 "$chainwallet_vega_passphrase_file"
echo -n "ch41nw4ll3t-v3g4-p4ssphr4e3" >"$chainwallet_vega_passphrase_file"

# Config for Chain wallet: Ethereum
chainwallet_ethereum_name="wallet-ethereum"
chainwallet_ethereum_passphrase_file="$(mktemp)"
chmod 0600 "$chainwallet_ethereum_passphrase_file"
echo -n "ch41nw4ll3t-3th3r3um-p4ssphr4e3" >"$chainwallet_ethereum_passphrase_file"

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
	local code codefile dlv_opts pid testdir vega_opts

	testdir="${1:?}"
	echo -e "\n\n=== Begin $testdir ==="

	# reinit vega+tendermint
	rm -rf "$veganode_dir" "$tendermint_dir" "$vegaimport_dir"
	cp -a "$veganode_dir.backup" "$veganode_dir"
	cp -a "$tendermint_dir.backup" "$tendermint_dir"
	cp -a "$vegaimport_dir.backup" "$vegaimport_dir"

	# run vega node
	vega_opts=(
		node
		--root-path "$veganode_dir"
		--nodewallet-passphrase "$nodewallet_passphrase_file"
	)
	if [[ "$DEBUGVEGA" == yes ]] ; then
		if ! command -v dlv 1>/dev/null ; then
			echo "No dlv"
			exit 1
		fi
		dlv_opts=(
			exec
			"$vega"
			--headless
			--listen=0.0.0.0:2345
			--log
			--api-version=2
			--accept-multiclient
			--continue
		)
		echo "Running vega node with dlv options: ${dlv_opts[*]}"
		dlv "${dlv_opts[@]}" -- "${vega_opts[@]}" 1>"$veganode_logfile" 2>&1 &
		pid="$!"
	else
		"$vega" "${vega_opts[@]}" 1>"$veganode_logfile" 2>&1 &
		pid="$!"
	fi
	echo "$pid" >"$veganode_pidfile"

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
		stats="$(curl -s http://localhost:3003/statistics || true)"
		height="$(echo "$stats" | jq -r .statistics.blockHeight || true)"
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
		rm -rf "$test_reports_dir" && mkdir -p "$test_reports_dir" # dir must exist
		# run test
		codefile="$(mktemp)"
		(
			pytest_opts=()
			pytest_opts+=("${pytest_mark_opts[@]}")
			pytest_opts+=("-v" "-n" "auto" "--instafail" "--dist" "loadfile" "--junitxml" "$test_reports_dir/system-test-results.xml")
			echo "Running: pytest ${pytest_opts[*]} $testdir"
			set +e
			pytest "${pytest_opts[@]}" "${testdir}"
			echo "$?" >"$codefile"
			set -e
		) 2>&1 | tee -a "$pytest_logfile"
		code="$(cat "$codefile")"
		rm -f "$codefile"
	else
		stats="$(curl -s http://localhost:3003/statistics || true)"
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

	if test "$code" -gt 0 -a "$sleep_after_fail" == yes ; then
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

	echo -e "=== End $testdir ($code) ==="
	return "$code"
}

run_tests() {
	local code codefile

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

	mapfile -t dir_arr < <(find /CoreTesting -type d -and -name "$dir_glob")
	if [ "${#dir_arr[@]}" -gt 0 ]; then
		for testdir in "${dir_arr[@]}" ; do
			run_test "$testdir"
		done
	else
		echo "No directories found when searching with glob: $dir_glob"
		return 1
	fi

	code="$(cat "$codefile")"
	rm -f "$codefile"
	echo -e "\n\n=== Test summary ==="
	grep :: "$pytest_logfile"
	return "$code"
}

init_vegatendermint() {
	rm -rf "$veganode_dir" # no need to re-create the dir
	rm -rf "$vegaimport_dir" && mkdir -p "$vegaimport_dir" && chmod 0700 "$vegaimport_dir"

	test -n "$verbose_vegainit" && echo "Intialising vega"
	"$vega" init -r "$veganode_dir" --nodewallet-passphrase "$nodewallet_passphrase_file"

	test -n "$verbose_vegainit" && echo "Generating chainwallet: Vega"
	"$vega" wallet genkey -r "$veganode_dir" --name="$chainwallet_vega_name" --passphrase="$chainwallet_vega_passphrase_file"
	chainwallet_vega_file="$vegaimport_dir/$chainwallet_vega_name"
	mv "$veganode_dir/wallets/$chainwallet_vega_name" "$chainwallet_vega_file"
	chmod 0600 "$chainwallet_vega_file"

	test -n "$verbose_vegainit" && echo "Importing chainwallet: Vega"
	"$vega" nodewallet import \
		-r "$veganode_dir" \
		-c vega \
		--passphrase "$nodewallet_passphrase_file" \
		--wallet-passphrase "$chainwallet_vega_passphrase_file" \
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
		--passphrase "$nodewallet_passphrase_file" \
		--wallet-passphrase "$chainwallet_ethereum_passphrase_file" \
		--wallet-path "$chainwallet_ethereum_file"
	## WARNING: Do not: rm "$chainwallet_ethereum_file"
	##          The wallet file is not really imported. Its location is recorded.

	# tendermint
	rm -rf "$tendermint_dir" # no need to re-create the dir
	tendermint init --home "$tendermint_dir"

	# Write default vega app_state to tendermint genesis file
	genesis_json="$tendermint_dir/config/genesis.json"
	"$vega" genesis --in-place --tm-root="$tendermint_dir" -r "$veganode_dir" -p="$nodewallet_passphrase_file"
		# --vega-wallet-path="$vegaimport_dir/$chainwallet_vega_name" \
		# --vega-wallet-passphrase="$chainwallet_vega_passphrase_file"


	# Write system-tests-specific custom app_state tendermint genesis file
	vega_genesis_override_json="$(mktemp tmp.XXXXXXXX.json)"
	cat >"$vega_genesis_override_json" <<EOF
{
	"app_state": {
		"assets": {
			"f11862be7fc37c47372439f982a8f09912c4f995434120ff43ff51d9c34ef71a": {
				"min_lp_stake": "1",
				"decimals": 5,
				"name": "VOTE (local)",
				"symbol": "tVOTE",
				"total_supply": "21000000",
				"source": {
					"erc20": {
						"contract_address": "0xBC944ba38753A6fCAdd634Be98379330dbaB3Eb8"
					}
				}
			},
			"VOTE": {
				"name": "VOTE",
				"symbol": "VOTE",
				"total_supply": "1000000",
				"decimals": 5,
				"min_lp_stake": "1",
				"source": {
					"builtin_asset": {
						"max_faucet_amount_mint": "100000"
					}
				}
			}
		},
    "network_parameters": {
      "validators.epoch.length": "1m",
      "governance.proposal.asset.maxClose": "8760h0m0s",
      "governance.proposal.asset.maxEnact": "8760h0m0s",
      "governance.proposal.asset.minClose": "5s",
      "governance.proposal.asset.minEnact": "5s",
      "governance.proposal.asset.minProposerBalance": "1",
      "governance.proposal.asset.minVoterBalance": "1",
      "governance.proposal.asset.requiredMajority": "0.66",
      "governance.proposal.asset.requiredParticipation": "0.00001",
      "governance.proposal.market.maxClose": "8760h0m0s",
      "governance.proposal.market.maxEnact": "8760h0m0s",
      "governance.proposal.market.minClose": "5s",
      "governance.proposal.market.minEnact": "5s",
      "governance.proposal.market.minProposerBalance": "1",
      "governance.proposal.market.minVoterBalance": "1",
      "governance.proposal.market.requiredMajority": "0.66",
      "governance.proposal.market.requiredParticipation": "0.00001",
      "governance.proposal.updateMarket.maxClose": "8760h0m0s",
      "governance.proposal.updateMarket.maxEnact": "8760h0m0s",
      "governance.proposal.updateMarket.minClose": "5s",
      "governance.proposal.updateMarket.minEnact": "5s",
      "governance.proposal.updateMarket.minProposerBalance": "1",
      "governance.proposal.updateMarket.minVoterBalance": "1",
      "governance.proposal.updateMarket.requiredMajority": "0.66",
      "governance.proposal.updateMarket.requiredParticipation": "0.00001",
      "governance.proposal.updateNetParam.maxClose": "8760h0m0s",
      "governance.proposal.updateNetParam.maxEnact": "8760h0m0s",
      "governance.proposal.updateNetParam.minClose": "5s",
      "governance.proposal.updateNetParam.minEnact": "5s",
      "governance.proposal.updateNetParam.minProposerBalance": "1",
      "governance.proposal.updateNetParam.minVoterBalance": "1",
      "governance.proposal.updateNetParam.requiredMajority": "0.66",
      "governance.proposal.updateNetParam.requiredParticipation": "0.00001",
      "market.auction.maximumDuration": "168h0m0s",
      "market.auction.minimumDuration": "1s",
      "market.fee.factors.infrastructureFee": "0.001",
      "market.fee.factors.makerFee": "0.004",
      "market.margin.scalingFactors": "{\"search_level\": 1.1, \"initial_margin\": 1.2, \"collateral_release\": 1.4}",
      "market.liquidity.bondPenaltyParameter": "0.1",
      "market.liquidity.maximumLiquidityFeeFactorLevel": "0.3",
      "market.liquidity.targetstake.triggering.ratio": "0",
      "market.liquidityProvision.shapes.maxSize": "10",
      "market.liquidity.stakeToCcySiskas": "0.2",
      "market.monitor.price.updateFrequency": "4s",
      "market.stake.target.scalingFactor": "5",
      "market.stake.target.timeWindow": "10s",
      "market.value.windowLength": "60s",
      "blockchains.ethereumConfig": "{\"network_id\": \"3\", \"chain_id\": \"3\", \"bridge_address\": \"0x7EC8e6C3b49C201059B1b4437a6Cf30DB6a99F9C\", \"confirmations\": 2}"
    }
  }
}
EOF
	override --file "$genesis_json" --override "$vega_genesis_override_json"
	if test "$(jq -Mr '.app_state.network_parameters."governance.proposal.market.minClose"' "$genesis_json")" '!=' "5s" ; then
		echo "Error: Failed to inject custom app_state."
		exit 1
	fi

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
		sed --in-place -e 's#BlockchainQueueAllowlist = .*$#BlockchainQueueAllowlist = ["'"$pubkey"'"]#' "$veganode_dir/config.toml"
	else
		echo "Unable to add pubkey $pubkey to BlockchainQueueAllowlist in $veganode_dir/config.toml"
		exit 1
	fi

}

parse_args() {
	default_dir_glob=CoreTesting
	# set defaults
	dir_glob=""
	pytest_mark_opts=()
	sleep_after_fail=no
	verbose_kill=""
	verbose_vegainit=""
	verbose_vegawait=""
	vega="$DEFAULT_VEGA"

	# List allowed things to be settable as verbose/silent.
	allowed_vars=("kill" "vegainit" "vegawait")
	allowed_vars_regex="^(all$(for v in "${allowed_vars[@]}" ; do echo -n "|$v" ; done))$"

	while getopts 'd:m:s:v:x:zh' flag; do
		case "$flag" in
		d)
			dir_glob="$OPTARG"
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
				exit 1
			fi
			;;
		x)
			vega="$OPTARG"
			;;
		h)
			echo "Command line arguments:"
			echo
			echo "    -d glob           Run pytest in directories that match the glob. Default: /CoreTesting (i.e. run everything)"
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
			exit 0
			;;
		*)
			echo "Invalid option: $flag"
			exit 1
			;;
		esac
	done

	if test -z "$dir_glob" ; then
		dir_glob="$default_dir_glob"
	fi

	if ! test -x "$vega" ; then
		echo "File not found or not executable: $vega"
		exit 1
	fi
}

# # #

parse_args "$@"
run_tests
exit "$?"
