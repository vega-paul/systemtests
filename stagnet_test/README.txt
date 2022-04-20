How to run these tests!


First time setup: (i.e: Brand new wallets, brand new env, no tokens staked anywhere)
====================================================================================

Pre-reqs:
Test Ropsten Ethereum account with > 30000 vega.
Update stagnet_setup_and_test.py with your ethereum address.
Write private key to eth_pr_key.txt.
Update addresses.json, if needed.
Update wallet-config.toml if needed.
Delete wallet_ids.json if creating new wallets.

cd /workspace/vegawallet
go build -o vegawallet .
cd /workspace
mkdir stagnet_workdir
cp vegawallet/vegawallet stagnet_workdir
cd stagnet_workdir
mkdir vegawallet_home
cp vegawallet stagnet_workdir
cp ../system_tests/stagnet_test/wallet-config.toml stagnet_workdir
vegawallet init --no-version-check --output json --home vegawallet_home
./vegawallet network import --no-version-check --output json --home vegawallet_home --from-file wallet-config.toml
./vegawallet service run --automatic-consent --network stagnet --home vegawallet_home --output json
echo "<n01_recovery_phrase>" > n01_recovery.txt
echo "<n02_recovery_phrase>" > n02_recovery.txt
echo "<n03_recovery_phrase>" > n03_recovery.txt
echo "<n04_recovery_phrase>" > n04_recovery.txt

# Go to main function in stagnet_setup_and_test.py, probably uncomment and work through one function at a time to:
- Approve & stake to traders
- Approve & stake to validators
- Delegate trader funds to delegators
- Self-delegate for validators.

Finally:
- Approve and deposit 10000 vega to "reward_transfer_wallet" (if needed), and run function to set up recurring
transfer to Ropsten Vega Reward Pool.
- Run function to assert that rewards are paid out every 5 minutes.