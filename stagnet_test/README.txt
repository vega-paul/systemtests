How to run these tests!


First time setup: (i.e: Brand new wallets, brand new env, no tokens staked anywhere)
====================================================================================

Pre-reqs:
Test Ropsten Ethereum account with > 30000 vega.
Update stagnet_setup_and_test.py with your ethereum address and private key.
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

# Get access to the validator wallet recovery phrases, and from a new terminal:
cd /workspace/stagnet_workdir
echo "<n01_recovery_phrase>" > n01_recovery.txt
echo "<n02_recovery_phrase>" > n02_recovery.txt
echo "<n03_recovery_phrase>" > n03_recovery.txt
echo "<n04_recovery_phrase>" > n04_recovery.txt
./vegawallet --home vegawallet_home import --recovery-phrase-file n01_recovery.txt -w n01
./vegawallet --home vegawallet_home import --recovery-phrase-file n02_recovery.txt -w n02
./vegawallet --home vegawallet_home import --recovery-phrase-file n03_recovery.txt -w n03
./vegawallet --home vegawallet_home import --recovery-phrase-file n04_recovery.txt -w n04

# If you have access to the previous 1 transfer and 100 delegator wallets, you can optionally:
echo "<transfer_wallet_recovery_phrase>" > transfer_wallet.txt
./vegawallet --home vegawallet_home import --recovery-phrase-file transfer_wallet.txt -w stagnet_transfer_wallet
# Write a script to import all 100 vega trader/delegator wallets.

# Then, as appropriate, uncomment/comment functions in stagnet_setup_and_test.py to ensure each of the following has
been achieved:
- Create 100 new trader wallets
- Approve & stake to traders
- Approve & stake to validators
- Delegate trader funds to delegators
- Self-delegate for validators.

# Finally, as necessary/desired:
- Manually approve and deposit 10000 vega to "reward_transfer_wallet"
- Use function to cancel unwanted transfers (in there are any).
- Uncomment/run function to set up recurring transfer to Ropsten Vega Reward Pool.
- Run function to assert that rewards were paid out for the previous epoch - (Wll need to wait for end of current epoch
for new transfers to take effect).
