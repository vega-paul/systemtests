import json
import logging
import os
import pathlib
import random
import sys
import time

from web3 import Web3

# Override addresses.json environment variable before we import settings.py, to force using the stagnet contracts
current_dir = pathlib.Path(__file__).resolve().parent
if __name__ == "__main__":
    # We have to do this next step ahead of loading other modules, but we also need to make sure the file is actually
    # being deliberately run to avoid causing problems for other actors.
    # Sadly pytest inspects this file at some point, and imports it in such a way that we would otherwise break all
    # tests by attempting to point them at stagnet.
    os.environ["SMART_CONTRACTS_ADDRESSES"] = str(pathlib.Path(f"{current_dir}/addresses.json"))
    with open(f"{current_dir}/eth_pr_key.txt", 'r') as pr_key_file:
        eth_pr_key = pr_key_file.read().strip()

logging.getLogger().setLevel(logging.INFO)

try:
    from modules.walletMod import walletsMod
except ModuleNotFoundError:
    # Our package structure means we can't import settings from outside of test runs. Work around that.
    path_to_settings = str(current_dir.parent)
    sys.path.append(path_to_settings)
    from modules.walletMod import walletsMod
import modules
from modules.apiMod import apiMod
from modules.bankingMod import bankingMod
from modules.smartContractsMod import contractMod
import settings


WALLETS_PATH = pathlib.Path(f"{settings.ROOT_DIR}/stagnet_test/wallet_ids.json")

eth_account = "0xB27475c7A1CB01840ED106096c52743609CFBCB1"

reward_transfer_wallet = {"stagnet_transfer_wallet": "e2098a6975c50bfe67a52bcfef4e552c8318d61ceac506211bf82258a89f9335"}
validator_wallets = {
    "n01": "399abb77e1dafb8304d3866618cb53bc00b2d578bb643630b9a8b08eefe63291",
    "n02": "68bd4d9ee8f918ad434491d56a3e0a1359e016b020bcbeac38bf384b10c87c8a",
    "n03": "6438a831c86c32683cf225f0f5fab28bc62c2000c66d86d27772a75960966612",
    "n04": "c0f62be08ab69ef152b15f9cbb9cb851c4fd0edfe0d62960677097a7fba02320",
}

# Horrific workaround, but you can save the outputted list of users we did manage to stake here:
# Means that if the script keels over partway, we don't need to try these again.
# Currently empty, and stake_vega_to_wallets() call is commented out, since last use had staked everything already.
already_staked = {}
already_staked_pubkeys = [pubkey for id, pubkey in already_staked.items()]


def main():
    arrange_library_env()
    wallet_dict = read_wallet_ids()
    generate_extra_wallets(wallet_dict)  # If we don't already have 100 wallets, generate some with vegawallet.
    # approve_tokens(100*10**18)  # Only need to approve once. Then do all stakes.
    # stake_vega_to_wallets(wallet_dict)
    # ensure_wallets_delegated(wallet_dict)
    # stake_to_validators()
    # validators_self_delegate()
    # stake_to_transfer_wallet()
    # set_recurring_vega_transfer()
    check_rewards(wallet_dict)
    # save_wallet_ids(wallet_dict)
    # cancel_transfer(id="ADD ID AND UNCOMMENT IF YOU WANT TO CANCEL EXISTING TRANSFER")


def generate_extra_wallets(wallet_dict):
    for i in range(len(wallet_dict.keys()), 100):
        name = f"stagnet_user_{i}"
        logging.info(f"Adding wallet: {name}")
        pubkey = walletsMod.wallet_create_auth(name, settings.good_pass)
        logging.info(pubkey)
        wallet_dict[name] = pubkey
    logging.info(f"{wallet_dict}")


def read_wallet_ids():
    if WALLETS_PATH.exists():
        with open(WALLETS_PATH, 'r') as walletfile:
            return json.load(walletfile)


def save_wallet_ids(wallets):
    with open(WALLETS_PATH, 'w') as walletfile:
        json.dump(wallets, walletfile, indent=4)


def arrange_library_env():
    settings.BASE_URL = {
        "data_grpc_node": "n03.s.vega.xyz:3007",
        "data_gql_node": "http://n03.s.vega.xyz/datanode/gql/playground",
        # "data_rest_url": f"http://{ENV}:{PORT_BASE + 100 + VALIDATORS * 10 + 9}",
        "core_grpc_node": "n03.s.vega.xyz:3002",
        "core_rest_url": "n03.s.vega.xyz/core/rest/",
        # "core_gql_node": f"http://{ENV}:{PORT_BASE + 4}/query",
        # "tendermint_node": f"http://{ENV}:{PORT_BASE + 1}",
        "walletserver": "http://localhost:9101/",
        # "faucetserver": f"http://{ENV}:{PORT_BASE + 790}",
        "ganache_url": "https://ropsten.infura.io/v3/63f0f9cb9e6d4c67aeb84d3a2134e719",
        # "smart_contracts": f"http://{ENV}:{PORT_BASE + 80}",
        "walletpass": "f4uc3tw4ll3t-v3g4-p4ssphr4e3",
        # "local_vegatools": f"{ENV}:{PORT_BASE + 100 + VALIDATORS * 10 + 7}"
    }
    # Also have to update the imported version of this variable for walletsMod & modules, so that it points to the right place.
    # TODO: Make these places call **functions** so that we only have to update one place, and everything else benefits.
    walletsMod.BASE_URL = settings.BASE_URL
    modules.BASE_URL = settings.BASE_URL
    # And contractMod already made its choice about where the ethereum gateway is.
    contractMod.w3 = Web3(Web3.HTTPProvider(settings.BASE_URL["ganache_url"]))
    settings.w3 = contractMod.w3
    # Update the gas strategy
    # settings.w3.eth.setGasPriceStrategy(gas_strategies.time_based.construct_time_based_gas_price_strategy(max_wait_seconds=90))
    modules.refresh_channels()
    logging.info(f"Will connect to wallet at: {settings.BASE_URL['walletserver']}")


def stake_vega_to_wallets(wallet_dict):
    # Library modules want a context object.
    context = {
        "pubkeys": wallet_dict
    }
    staked_keys = {}
    i = 0
    for id, pubkey in wallet_dict.items():
        logging.info(f"Staking wallet: {i}")
        i +=1
        if pubkey in already_staked_pubkeys:
            logging.info(f"Wallet already staked.")
            staked_keys[id] = pubkey
            continue
        # vega_bal = accountsMod.GetPartyAccountBal(context, id, "General", asset=return_stagnet_erc20_asset_id()[1])
        # logging.info(f"{id} has vega balance: {vega_bal}")

        try:
            stake_vega_to_wallet(pubkey, 1 * 10**18)
        except:
            logging.info(f"Successfully staked keys: {staked_keys}")
            raise
        staked_keys[id] = pubkey
        # Allow some time for the transaction to appear on the chain? Seen problems where the "nonce" ends up being too
        # low.
        time.sleep(5)


def ensure_wallets_delegated(wallet_dict):
    # Library modules want a context object.
    context = {
        "pubkeys": wallet_dict
    }
    # Split delegation between two nodes, just to make things more interesting.
    # Vary the delegations too
    all_nodes = apiMod.get_node_details()
    for id, pubkey in wallet_dict.items():
        if pubkey in []: # Can provide a list of pubkeys to skip if desired.
            continue
        nodes = random.choices(all_nodes, k=2)  # Delegate between two nodes.
        n1_tokens = random.randint(0, 10) * 10**17
        contractMod.Delegate_Submission(context,
                                        nodes[0].get("id"),
                                        id,
                                        str(n1_tokens))
        contractMod.Delegate_Submission(context,
                                        nodes[1].get("id"),
                                        id,
                                        str((1 * 10**18) - n1_tokens))


def validators_self_delegate():
    # Library modules want a context object.
    context = {
        "pubkeys": validator_wallets
    }
    all_nodes = apiMod.get_node_details()
    for id, pubkey in validator_wallets.items():
        no_tokens = 3000 * 10 ** 18
        for node in all_nodes:
            if node.get("pubKey") == pubkey:
                contractMod.Delegate_Submission(context,
                                                node.get("id"),
                                                id,
                                                str(no_tokens))


def approve_tokens(no_tokens=100*10**18):
    """Approves the use of this many tokens by this eth account, for other functions on this contract.
    Necessary for the eth account to be approved to use at least as many tokens as we plan to stake."""
    token_instance = contractMod.contract_info()['token'][0]
    bridge_checksum = contractMod.contract_info()['bridge'][1]

    # Approve the use of the tokens
    approval_receipt = contractMod.approveTransaction(token_instance,
                                                      bridge_checksum,
                                                      no_tokens,
                                                      eth_account,
                                                      eth_pr_key,
                                                      timeout=10 * 60,
                                                      )
    logging.info(approval_receipt)


def stake_vega_to_wallet(wallet_pubkey, no_tokens=1*10**18):
    bridge_instance = contractMod.contract_info()['bridge'][0]
    logging.info('Stake VEGA %s tokens to staking bridge for wallet %s' % (no_tokens, wallet_pubkey))

    stake_receipt = contractMod.stakeAssetToStakingBridge(bridge_instance,
                                                          no_tokens,
                                                          wallet_pubkey,
                                                          eth_account,
                                                          eth_pr_key,
                                                          timeout=5*60,
                                                          )
    logging.info(stake_receipt)


def stake_to_validators(stake=3000):
    all_nodes = apiMod.get_node_details()

    pubkeys = [node.get("pubKey") for node in all_nodes]
    logging.info(f"Approving tokens for validators")
    approve_tokens(no_tokens=(stake*10**18) * len(all_nodes))
    for key in pubkeys:
        stake_vega_to_wallet(key, stake*10**18)


def stake_to_transfer_wallet(stake=1):
    pubkey = reward_transfer_wallet['stagnet_transfer_wallet2']
    logging.info(f"Approving tokens for validators")
    approve_tokens(no_tokens=stake*10**18)
    stake_vega_to_wallet(pubkey, stake*10**18)


def set_recurring_vega_transfer():
    context = {
        "pubkeys": reward_transfer_wallet
    }
    transfer_to_account = return_stagnet_erc20_asset_id()[1]
    vega_asset_id = transfer_to_account
    transfer_amount = 2*10**18
    transfers = bankingMod.Transfers(context=context,
                                     transfer_from_account="stagnet_transfer_wallet2",
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_to_account_type="Reward",
                                     transfer_amount=str(transfer_amount))
    epoch = apiMod.getEpochData()
    logging.info(f"Current Epoch is {epoch.epoch.seq}")
    start_epoch = epoch.epoch.seq
    transfers.transfer_recurring(transfer_start_epoch=start_epoch)


def check_rewards(wallet_dict):
    # Library modules want a context object.
    context = {
        "pubkeys": wallet_dict
    }
    results = []
    epoch = apiMod.getEpochData().epoch.seq - 1  # Check last epoch. Current one won't have rewards yet.
    for id, pubkey in wallet_dict.items():
        rd = apiMod.get_rewards(pubkey)
        found = 0
        if rd is not None:
            for epoch_reward in rd:
                if int(epoch_reward.get('epoch')) == epoch:
                    logging.info(epoch_reward)
                    found += 1
            if found != 2:
                logging.info(f"Party had {found} rewards for this epoch. {pubkey}")

        else:
            logging.info(f"Party did not have reward: {pubkey}")
        results.append(found == 2)
    assert all(results), "Did not find expected number of rewards for all parties for epoch {}. Check logs for details."


def cancel_transfer(id):
    context = {
        "pubkeys": reward_transfer_wallet
    }
    # Cancel is currently an instance method. Create a dummy object to make the call.
    transfer_to_account = return_stagnet_erc20_asset_id()[1]
    vega_asset_id = transfer_to_account
    transfer_amount = 2 * 10 ** 18
    t = bankingMod.Transfers(context=context,
                                     transfer_from_account="stagnet_transfer_wallet2",
                                     transfer_to_account=transfer_to_account,
                                     transfer_asset=vega_asset_id,
                                     transfer_to_account_type="Reward",
                                     transfer_amount=str(transfer_amount))
    t.transfer_cancel(transfer_id=id)


def return_stagnet_erc20_asset_id():
    return "VEGA (stagnet)", "fc7fd956078fb1fc9db5c19b88f0874c4299b2a7639ad05a47a28c0aef291b55"


if __name__ == "__main__":
    main()
