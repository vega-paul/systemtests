How to run these tests!


First time setup: (i.e: Brand new wallets, brand new env, no tokens staked anywhere)
====================================================================================

Pre-reqs:

1. Test Ropsten Ethereum account with > 30000 vega.
2. Update stagnet_setup_and_test.py with your ethereum address
    eth_account = "XXXXXXXXXXXXXXXXXXXXXXX"
3. Write ethereum private key to the eth_pr_key.txt file
4. Update addresses.json, if needed.
5. Update wallet-config.toml if needed.
6. Delete wallet_ids.json if creating new wallets.

Prepare work directory
----------------------

cd /workspace/vegawallet
go build -o vegawallet .
cd /workspace
mkdir stagnet_workdir
cp vegawallet/vegawallet stagnet_workdir
cd stagnet_workdir
mkdir vegawallet_home
cp ../system_tests/stagnet_test/wallet-config.toml stagnet_workdir

Initialize and start the wallet service
---------------------------------------

vegawallet init --no-version-check --output json --home vegawallet_home
./vegawallet network import --no-version-check --output json --home vegawallet_home --from-file wallet-config.toml
./vegawallet service run --automatic-consent --network stagnet --home vegawallet_home --output json

Get access to the validator wallet recovery phrases, and from a new terminal
----------------------------------------------------------------------------

# Write the wallet password to the `wallet-pass.txt` file
echo -n 'f4uc3tw4ll3t-v3g4-p4ssphr4e3' > wallet-pass.txt

cd /workspace/stagnet_workdir
echo -n "xxxxxx" > n01_recovery.txt
echo -n "xxxxxx" > n02_recovery.txt
echo -n "xxxxxx" > n03_recovery.txt
echo -n "xxxxxx" > n04_recovery.txt
...

./vegawallet --passphrase-file ./wallet-pass.txt --home vegawallet_home import --recovery-phrase-file n01_recovery.txt -w n01
./vegawallet --passphrase-file ./wallet-pass.txt --home vegawallet_home import --recovery-phrase-file n02_recovery.txt -w n02
./vegawallet --passphrase-file ./wallet-pass.txt --home vegawallet_home import --recovery-phrase-file n03_recovery.txt -w n03
./vegawallet --passphrase-file ./wallet-pass.txt --home vegawallet_home import --recovery-phrase-file n04_recovery.txt -w n04
...

IMPORTANT NOTE:
  - Recovery phrases MUST match to the public keys in the `validator_wallets` variable from the stagnet_setup_and_test.py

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



Testnet values
==============

Files
-----

Files are in the stagnet_test/testnet directory

stagnet_setup_and_test.py
-------------------------

validator_wallets = { 
    "n01": "0931a8fd8cc935458f470e435a05414387cea6f329d648be894fcd44bd517a2b",
    "n02": "be030bfeb6eb117b1786c5775fe6cf756088b9d4a79c356418688c75e7f60d47",
    "n03": "f45085a3bbce4e8197910448a0f22e7d5e79f8234336053bc11b177b0d70e785",
    "n04": "6abc23391a9f888ab240415bf63d6844b03fc360be822f4a1d2cd832d87b2917",
    "n05": "ccc3b8362c25b09d20df8ea407b0a476d6b24a0e72bc063d0033c8841652ddd4",
}

settings.BASE_URL = {
    "data_grpc_node": "n06.testnet.vega.xyz:3007",
    "data_gql_node": "http://n06.testnet.vega.xyz/datanode/gql/playground",
    # "data_rest_url": f"http://{ENV}:{PORT_BASE + 100 + VALIDATORS * 10 + 9}",
    "core_grpc_node": "n06.testnet.vega.xyz:3002",
    "core_rest_url": "n06.testnet.vega.xyz/core/rest/",
    # "core_gql_node": f"http://{ENV}:{PORT_BASE + 4}/query",
    # "tendermint_node": f"http://{ENV}:{PORT_BASE + 1}",
    "walletserver": "http://localhost:9103",
    # "faucetserver": f"http://{ENV}:{PORT_BASE + 790}",
    "ganache_url": "https://ropsten.infura.io/v3/63f0f9cb9e6d4c67aeb84d3a2134e719",
    # "smart_contracts": f"http://{ENV}:{PORT_BASE + 80}",
    "walletpass": "f4uc3tw4ll3t-v3g4-p4ssphr4e3",
    # "local_vegatools": f"{ENV}:{PORT_BASE + 100 + VALIDATORS * 10 + 7}"
}

def return_stagnet_erc20_asset_id():
    return "VEGA (testnet)", "fc7fd956078fb1fc9db5c19b88f0874c4299b2a7639ad05a47a28c0aef291b55"