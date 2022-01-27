from deepdiff import DeepDiff
from timeit import default_timer as get_time
import json
import logging
from pathlib import Path
import pytest
import time
from time import sleep
import sys
from settings import *
from modules import grpc_stub_trd_data
from modules.apiMod import apiMod
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.smartContractsMod import stakingMod
from modules.walletMod import walletsMod
from modules.utils import utils
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd


input_folder = Path(
    os.getenv('SYSTEM_TESTS_LNL_STATE', pathlib.Path(f'{ROOT_DIR}/tests/LNL/system_state'))
)


##############################################################
# Helper functions for create_test

def clean_output_folder(output_folder):
    logging.info("Clearing output folder %s" % output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)
    [f.unlink() for f in output_folder.glob("*") if f.is_file()]


def setup_assets():
    pass
    # # # logging.info("Setup Assets - start")

    # # # start = get_time()
    # # # assets = [{"proposer": proposers[0], "voter": proposers[1], "voteVal": "Y", "state": "Enacted","enactTimeOffset": 22},
    # # #           {"proposer": proposers[1], "voter": proposers[2], "voteVal": "N", "state": "Declined", "enactTimeOffset": 22},
    # # #           {"proposer": proposers[2], "voter": proposers[3], "voteVal": "Y", "state": "Passed",
    # # #            "enactTimeOffset": 999999},
    # # #           {"proposer": proposers[3], "voter": proposers[0], "voteVal": "Y", "state": "Open",
    # # #            "closeTimeOffset": 35000, "enactTimeOffset": 36000}]
    # # # co_routines = [
    # # #     asyncio.ensure_future(NewAsset(proposer=ass['proposer'],
    # # #                                    voter=ass['proposer'],
    # # #                                    enactTimeOffset=ass["enactTimeOffset"],
    # # #                                    voteVal=ass["voteVal"],
    # # #                                    state=ass["state"]))
    # # #     for ass in assets]
    # # # responses = loop.run_until_complete(asyncio.gather(*co_routines))
    # # # logging.info("Setup Assets - end %s secs" % (get_time() - start))
    # # # logging.info("\n" * 10)
    #


def save_restart_data(context, output_folder, network_params_proposals, deposit_profiles, delegation_profile, proposers):
    #
    # # run APIS to extract data for checking
    logging.info("Output json data - start")
    json_start = get_time()
    # write epoch data - this the first new epoch after delegations
    epoch_data = apiMod.getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    cur_epoch = epoch_data.epoch.seq
    (output_folder / "epoch.txt").write_text(
        str(cur_epoch) + "," + str(epoch_start) + "," + str(epoch_expiry)
    )
    parties_json = apiMod.get_api_parties()
    (output_folder / 'parties.json').write_text(
        json.dumps(parties_json)
    )
    networkparams_json = apiMod.GetNetworkParams()
    (output_folder / 'networkparams.json').write_text(
        json.dumps(networkparams_json)
    )
    with open(output_folder / 'network_params_proposals.txt', 'w') as f:
        for item in network_params_proposals:
            f.write("%s\n" % item)
    delegations_json = apiMod.get_api_delegations()
    (output_folder / 'delegations.json').write_text(
        json.dumps(delegations_json)
    )
    with open(output_folder / f"accounts.json", mode='w', encoding='utf-8') as json_output:
        json.dump([], json_output)
    for dep in deposit_profiles:
        with open(output_folder / f"accounts.json") as feedsjson:
            data = json.load(feedsjson)

        trader = proposers[dep['proposer']]
        pubKey = context["walletsPubKeys"][trader]
        accounts_json = apiMod.get_api_accounts(partyId=pubKey)

        data.append(accounts_json)
        with open(output_folder / f"accounts.json", mode='w+', encoding='utf-8') as json_output:
            json_output.write(json.dumps(data, indent=2))
    with open(output_folder / f"partiesStakeLinkings.json", mode='w', encoding='utf-8') as json_output:
        json.dump([], json_output)
    for delegate in delegation_profile:
        with open(output_folder / f"partiesStakeLinkings.json") as feedsjson:
            data = json.load(feedsjson)
        trader = proposers[delegate['trader']]
        pubKey = context["walletsPubKeys"][trader]
        response = apiMod.get_parties_stake_linkings(partyId=pubKey)
        data.append(response)
        with open(output_folder / f"partiesStakeLinkings.json", mode='w+', encoding='utf-8') as json_output:
            json_output.write(json.dumps(data, indent=2))
    reward_bal = apiMod.get_api_asset_reward_pool()
    logging.info(f"Final reward balance before shutdown {reward_bal}")
    logging.info("Output json data - end %s secs" % (get_time() - json_start))


def make_erc20_withdrawals(context, ERC20_asset_id, proposers, token_instance, proposers_eth, withdrawal_profiles):
    global response_ERC20_vega
    logging.info("ERC20 Token withdrawals for users - start")
    start = get_time()
    for wth in withdrawal_profiles:
        withdrawal_amt = stakingMod.random_token_amount(token_instance, wth['tokens'])

        # sign withdraw submission
        trader = proposers[wth["proposer"]]
        astsMod.WithdrawAsset(context,
                              trader=trader,
                              assetId=ERC20_asset_id,
                              amount=withdrawal_amt,
                              erc20_address=proposers_eth[wth["proposer"]])

        # obtain withdrawal Id from event
        ext_dict = {'erc20':
                        {'receiverAddress': proposers_eth[wth["proposer"]]}}
        pubkey = context["walletsPubKeys"][trader]
        state = 'STATUS_FINALIZED'
        final_event = {
            'status': state,  # STATUS_OPEN
            'partyId': pubkey,
            'asset': ERC20_asset_id,
            'amount': str(withdrawal_amt),
            'ext': ext_dict
        }
        now = time.time()
        events = utils.events_bus_sub(
            busEventTypeDict.get("Withdrawal")["Name"],
            context=context,
            tmout=now + 60,
            pubkey=pubkey,
            state=state
        )

        Evts = marketsTrading.EBusGetMatchingEvents(events,
                                                    object='withdrawal',
                                                    values=final_event, debug=False)

        assert len(Evts) == 1, "unable to match withdrawal STATUS_FINALIZED event"

        logging.info("Found withdrawal event %s" % Evts)

        # sleep(10)

        request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=json.loads(Evts[0])['withdrawal']['id'])
        logging.info("ERC20WithdrawalApprovalRequest %s" % request)

        c = 0
        while True:
            try:
                response_ERC20_vega = grpc_stub_trd_data().ERC20WithdrawalApproval(request)
                break
            except Exception as err:
                logging.info("Error retrieving response from grpc %s" % err)
                c += 1
                if c > 20:
                    logging.info("Giving up")
                    sys.exit(1)
                sleep(1)
                continue

        logging.info("ERC20WithdrawalApproval response %s" % response_ERC20_vega)

        withdrawal_logs = stakingMod.ERC20Withdrawal(
            bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
            token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
            wallet_public_key=context["walletsPubKeys"][trader],
            response_ERC20_vega=response_ERC20_vega,
            test_eth_account=proposers_eth[wth["proposer"]]
        )

        bal = accountsMod.GetPartyAccountBal(context, trader, "General", ERC20_asset_id)
        logging.info(f"Vega Account Balance after withdrawal {bal}")

    logging.info("ERC20 Token withdrawals for users - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)
    # #


def make_erc20_deposits(context, token_instance, deposit_profiles, proposers, proposers_eth):
    logging.info("ERC20 Token deposits for users - start")
    start = get_time()
    ERC20_asset, ERC20_asset_id = stakingMod.return_erc20_asset_id()

    for dep in deposit_profiles:
        trader = proposers[dep["proposer"]]
        pubkey = context["walletsPubKeys"][trader]
        deposit_amt = stakingMod.random_token_amount(token_instance, fixed=dep["tokens"])
        logging.info(f"Depositing {deposit_amt} for pk {pubkey}")
        deposit_logs = stakingMod.ERC20Deposit(
            bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
            token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
            wallet_public_key=pubkey,
            test_eth_account=proposers_eth[dep["proposer"]],
            main_eth_account=stakingMod.get_eth_accounts()[0],
            no_of_tokens_to_mint_override=deposit_amt
        )

        state = 'STATUS_FINALIZED'
        final_event = {
            'status': state,
            'partyId': bytearray(deposit_logs['vega_public_key']).hex(),
            'asset': bytearray(deposit_logs["asset_id"]).hex(),
            'amount': str(deposit_logs["amount"]),
            'txHash': '0x' + deposit_logs['txn_hash']
        }
        now = time.time()
        events = utils.events_bus_sub(
            busEventTypeDict.get("Deposit")["Name"],
            context=context,
            tmout=now + 60,
            pubkey=pubkey,
            state=state
        )

        Evts = marketsTrading.EBusGetMatchingEvents(events,
                                                    object='deposit',
                                                    values=final_event, debug=False)

        assert len(Evts) == 1, "unable to match deposit STATUS_FINALIZED event"

        wait_for_bal = True
        now = time.time()
        bal = 0
        while wait_for_bal and (time.time() < now + 60):
            bal = accountsMod.GetPartyAccountBal(context, trader, "General", ERC20_asset_id)
            if int(bal) > 0:
                wait_for_bal = False
            else:
                time.sleep(1)
                logging.info(f"Data Node Balance not yet updated for party {pubkey}")
        assert int(bal) > 0, f"Unable to confirm deposit balance for party {pubkey}"
        logging.info(f"Deposit confirmed for party {pubkey} for {deposit_amt}")
    logging.info("ERC20 Token deposits for users - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)
    return ERC20_asset_id


def update_network_parameters(context, network_params_proposals):
    logging.info("Adjust parameters - start")
    start = get_time()

    responses = []
    for np in network_params_proposals:
        result = governMod.UpdateNetworkParam(context,
                                              proposer=np['proposer'],
                                              voter=np['proposer'],
                                              enactTimeOffset=np["enactTimeOffset"],
                                              keyChange=np["keyChange"],
                                              valChange=np["valChange"],
                                              state=np["state"])

        responses.append(result)
    for prop_id in responses:
        assert prop_id is not None and not '', f"No proposal ID found"
    logging.info("Adjust parameters - end %s secs" % (get_time() - start))
    logging.info("\n" * 3)


def get_minimum_stake_for_proposals():
    min_stake_for_proposals = get_network_setting("spam.protection.proposal.min.tokens")
    return min_stake_for_proposals


def get_network_setting(network_setting):
    networkparams = apiMod.GetNetworkParams()
    networkparams = networkparams["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in networkparams if x["key"] == network_setting][0]
    min_stake_for_proposals = int(spam_protection_proposal_min_tokens)
    return min_stake_for_proposals


def setup_users_and_wallets(context, users_to_create=1):
    # # users/wallets
    logging.info("Setting up traders/wallets - start")
    start = get_time()
    traders = []

    walletsPubKeys = {}
    for u in range(users_to_create):
        r_user = utils.stringRand(10)
        pubKey = walletsMod.wallet_create_auth(r_user, good_pass)
        walletsPubKeys[r_user] = pubKey
        logging.info("Setup User %s pubkey %s" % (r_user, pubKey))
    context["walletsPubKeys"] = walletsPubKeys
    logging.info("Setting up traders/wallets - end %s secs" % (get_time() - start))


def setup_reward_pool(context):
    logging.info("LNL Deposit rewards pool- start")
    start_balance = apiMod.get_api_asset_reward_pool()
    pool_start = get_time()
    web3_instances = {
        'token': stakingMod.web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': stakingMod.web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    main_eth_account = stakingMod.get_eth_accounts()[0]
    token_instance = context['web3_instances']['token'][0]
    tokens = 100
    vega_pool = '0' * 64
    deposit_logs = stakingMod.ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=vega_pool,
        test_eth_account=main_eth_account,
        main_eth_account=main_eth_account,
        no_of_tokens_to_mint_override=stakingMod.random_token_amount(token_instance, fixed=tokens)
    )
    logging.info("LNL Deposit rewards pool- end %s secs" % (get_time() - pool_start))
    # Wait to confirm that the reward pool is active.
    now = time.time()
    timeout = 60
    new_balance = apiMod.get_api_asset_reward_pool()
    expected_balance = start_balance + tokens * (10**18) # Balance is returned based on 18 place decimal notation.
    while time.time() < now + timeout and new_balance != expected_balance:
        logging.info(f"Current reward balance: {new_balance}. Expecting: {expected_balance}")
        sleep(1)
        new_balance = apiMod.get_api_asset_reward_pool()
    assert new_balance == expected_balance


##############################################################
# Helper functions for assert_test

def get_LNL_load_checkpoint_timeout():
    # Annoyingly have to do this in two steps, since an explicitly set empty string would override a default passed
    # to os.getenv(). Test for empty string, return default if not. (Explicitly setting to '0' is still respected)
    timeout = os.getenv("SYSTEM_TESTS_LNL_LOAD_TIMEOUT", '')
    if not timeout:
        timeout = 15*60
    return int(timeout)

@pytest.fixture(scope="session")
def checkpoint_loaded(
    checkpoint_delegations,
    ):
    # We currently use the delegations check as a proxy to check that the checkpoint is loaded.
    # Delegations are (currently) the last thing to be loaded by the network, out of the things we currently create in
    # the create portion of the test, so we check these first, and thus "know" that the rest
    # of the data should be ready to test. This means that in a failure case we'd be a little slower to fail, but is
    # the fastest way to reliably detect the network is ready. Later, when available, we should query a Vega API for 
    # this information.
    timeout = get_LNL_load_checkpoint_timeout()
    current_epoch = apiMod.getEpochData().epoch.seq

    # The current format of saved delegations is a list of delegations repeated over several epochs.
    # The speed of epochs means we may not actually see those specific delegations when we request from the API,
    # We only need to check the correct set is available for one epoch to be happy we've loaded them.
    chosen_epoch = checkpoint_delegations[0]['epochSeq']
    expected_delegations = _convert_chk_deles_to_unique_current_set(checkpoint_delegations, chosen_epoch)

    now = time.time()
    delegations_result = False
    while (time.time() < timeout + now) and delegations_result is False:
        try:
            # No expected rewards, since global reward pool will be empty,
            delegations_result = check_delegations(expected_delegations, current_epoch, do_reward_check=False)
            if not delegations_result:
                logging.info("Found a mismatch in delegations. Hoping this is because the test network is not live yet.")
            else:
                logging.info("Delegations check successful. Network is up. Test can proceed.")
                break
        except AssertionError as e:
            # Sometimes the underlying function asserts, sometimes it just returns a bool.
            logging.info(f"Ignoring assertion error while waiting for network start: \n{e}")

        logging.info("Max wait before marking as fail: {0} seconds".format(int(timeout - (time.time() - now))))
        time.sleep(1)

    assert time.time() < timeout + now, "Timed out waiting for checkpoint load."

@pytest.fixture(scope="session")
def checkpoint_delegations():
    filename = input_folder / 'delegations.json'
    delegations_json = json.loads(filename.read_bytes())
    checkpoint_delegations = delegations_json["delegations"]
    return checkpoint_delegations


def check_stake_linkings():
    check_stake_linkings_success = True
    with open(input_folder / 'partiesStakeLinkings.json') as psl_file:
        psl_data = json.load(psl_file)
        with open(input_folder / "restored_partiesStakeLinkings.json", mode='w', encoding='utf-8') as json_output:
            json.dump([], json_output)

        if psl_data is []:
            return False

        for psl in psl_data:
            stake_record = psl["stakeLinkings"]
            pubkey = stake_record[0]["party"]
            logging.info(f"Comparing stake linkings for {pubkey}")

            new_parties_stake_linkings_json = apiMod.get_parties_stake_linkings(partyId=pubkey)
            with open(input_folder / 'restored_partiesStakeLinkings.json') as feedsjson:
                data = json.load(feedsjson)

            data.append(new_parties_stake_linkings_json)
            with open(input_folder / f"restored_partiesStakeLinkings.json", mode='w+', encoding='utf-8') as json_output:
                json_output.write(json.dumps(data, indent=2))

            mismatch = json_compare(new_parties_stake_linkings_json["stakeLinkings"], stake_record,
                                    exclude=["id", "finalizedAt"])

            if mismatch:
                check_stake_linkings_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!stake_linkings for {pubkey} mismatch")
            else:
                logging.info(f"stake_linkings for {pubkey} match")

    return check_stake_linkings_success


def check_account_balances():
    check_account_balances_success = True
    with open(input_folder / 'accounts.json') as acc_file:
        acc_data = json.load(acc_file)
        with open(input_folder / "restored_accounts.json", mode='w', encoding='utf-8') as json_output:
            json.dump([], json_output)

        if acc_data is []:
            return False

        for acc in acc_data:
            accounts = acc["accounts"][0]
            pubkey = accounts["owner"]
            logging.info(f"Comparing account balances for {pubkey}")
            with open(input_folder / 'restored_accounts.json') as feedsjson:
                data = json.load(feedsjson)

            new_accounts_json = apiMod.get_api_accounts(partyId=pubkey)
            data.append(new_accounts_json)
            with open(input_folder / f"restored_accounts.json", mode='w+', encoding='utf-8') as json_output:
                json_output.write(json.dumps(data, indent=2))

            if new_accounts_json["accounts"][0]["balance"] != accounts["balance"]:
                check_account_balances_success = False
                logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Account balances for key {pubkey} mismatch")
            else:
                logging.info(f"Account balances for key {pubkey} match")
    return check_account_balances_success


def check_parties():
    check_parties_success = True
    filename = input_folder / 'parties.json'
    parties_json = json.loads(filename.read_bytes())
    new_parties_json = apiMod.get_api_parties()

    (input_folder / "restored_parties.json").write_text(
        json.dumps(new_parties_json)
    )
    party_list = parties_json["parties"]
    if party_list is [] or len(new_parties_json) is []:
        check_parties_success = False
        return

    for party in party_list:
        if party in new_parties_json["parties"]:
            logging.info(f"Party {party} match")
        else:
            logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Party {party} mismatch")
            check_parties_success = False
    return check_parties_success

  
def check_the_rewards(global_reward_balance, checkpoint_delegations, reward_epoch_start, skip_global=False):
    check_the_rewards_success = True
    if not skip_global:
        reward_balance = apiMod.get_api_asset_reward_pool()
        assert int(reward_balance) == global_reward_balance, f"Reward balance has not been restored {reward_balance}"
        logging.info(f"Reward balance has been restored {reward_balance}")

    # Check all the delegations in the checkpoint file are there
    assert check_delegations(checkpoint_delegations)

    # Now check that any additional epochs are also present, if we missed those.
    # No need to check rewards, since the balance will have been 0.
    current_epoch = apiMod.getEpochData().epoch.seq
    for i in range(reward_epoch_start, current_epoch+1):
        logging.info(f"Checking deles for {i} until {current_epoch}")
        assert check_delegations(_convert_chk_deles_to_unique_current_set(checkpoint_delegations, i), do_reward_check=False)

    # Collect node ids so that we know which nodes have pending rewards.
    nodes_to_check = set()
    for nodeid in [dele["nodeId"] for dele in checkpoint_delegations]:
        nodes_to_check.add(nodeid)
    for node in nodes_to_check:
        # check node party for validator rewards
        node_pubkey = apiMod.get_node_details(node=node)["pubKey"]
        found_rewards = check_rewards(reward_epoch_start, node_pubkey)
        if not found_rewards:
            check_the_rewards_success = False
            logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find rewards for node pk {node_pubkey}")
    return check_the_rewards_success

def check_delegations(expected_delegations, epoch=None, do_reward_check=False):
    # Will return success if we find no failures
    check_the_delegations_success = True

    new_delegations_json = apiMod.get_api_delegations(epoch_seq=epoch)
    new_delegations_json = new_delegations_json["delegations"]
    (input_folder / "restored_delegations.json").write_text(
        json.dumps(new_delegations_json)
    )
    for dele in expected_delegations:
        party = dele["party"]
        nodeId = dele['nodeId']
        amt = dele["amount"]

        found_dele = False
        for r_dele in new_delegations_json:
            r_party = r_dele["party"]
            r_nodeId = r_dele['nodeId']
            r_amt = r_dele["amount"]
            if party == r_party and nodeId == r_nodeId and amt == r_amt:
                found_dele = True
                found_rewards = check_rewards(dele['epochSeq'], party)
                if do_reward_check:
                    if not found_rewards:
                        logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Didn't find expected rewards for {party}.")
                        return False
                    else:
                        break
        if not found_dele:
            logging.info(f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Cant find delegation {dele}")
            check_the_delegations_success = False
            break
    return check_the_delegations_success

def check_nps():
    check_nps_success = True
    # Get list of network params to override from the original genesis file
    with open(ROOT_DIR / 'docker/zero-genesis.json') as f:
        genesis = json.load(f)
        np = genesis["app_state"]["network_parameters"]
        network_params_to_override = genesis["app_state"]["network_parameters_checkpoint_overwrite"]
        logging.info(f"List of Network Params to override from genesis {network_params_to_override} !")

    filename = input_folder / 'networkparams.json'
    networkparams_json = json.loads(filename.read_bytes())
    new_networkparams_json = apiMod.GetNetworkParams()

    if new_networkparams_json is []:
        return False

    (input_folder / "restored_networkparams.json").write_text(
        json.dumps(new_networkparams_json)
    )

    if ordered(new_networkparams_json["networkParameters"]) != ordered(networkparams_json["networkParameters"]):
        # If mismatches are found, check if they are the ones that are to be overridden
        ddiff = DeepDiff(networkparams_json, new_networkparams_json, view="tree", ignore_order=True,
                         report_repetition=True)
        network_params_with_difference = ddiff["values_changed"]
        # For the list of network params which are different, get the network param key and check if its in the override list
        for i in range(len(network_params_with_difference)):
            changes = list(network_params_with_difference)[i]
            logging.info(f"Network Param mismatching values {changes}")
            network_param_changed = changes.up.t1["key"]
            logging.info(f"Network Param key that mismatches  {network_param_changed}")
            # If the network param key is NOT in the list of network params to override - then fail the test
            if network_param_changed not in network_params_to_override:
                logging.info(
                    f"Network param {network_param_changed} not restored correctly after checkpoint load - network param value mismatch !!!")
                check_nps_success = False
            else:
                if str(np[network_param_changed]) == str(changes.t2):
                    logging.info(
                        f"Network param {network_param_changed} value has been overridden from genesis file as per genesis config.")
                else:
                    check_nps_success = False
                    logging.info(
                        f"Network param {network_param_changed} value has NOT been overridden from genesis file as per genesis config.")
        if check_nps_success == False:
            logging.info(ddiff)
            logging.info("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!Network Params mismatch")
    else:
        logging.info("Network Params match!")

    return check_nps_success


def ordered(obj):
    if isinstance(obj, dict):
        return sorted((k, ordered(v)) for k, v in obj.items())
    if isinstance(obj, list):
        return sorted(ordered(x) for x in obj)
    else:
        return obj


def json_compare(json1, json2, exclude=None, mismatch=False):
    mismatch = False
    # If we've been given a list, return the iterated result.
    if type(json1) == list:
        for j1, j2 in zip(json1, json2):
            mismatch = mismatch or json_compare(j1, j2, exclude=exclude)
        return mismatch

    # Otherwise...
    # Compare all keys
    for key in json1.keys():
        # if key exist in json2:
        if exclude is not None:
            if key in exclude:
                continue
        if key in json2.keys():
            # If subjson
            if type(json1[key]) == list or type(json1[key]) == dict:
                mismatch = mismatch or json_compare(json1[key], json2[key], exclude=exclude)
            else:
                if json1[key] != json2[key]:
                    logging.info('FAIL Compare--->%s key values ***MISMATCH*** %s %s' % (key, json1[key], json2[key]))
                    mismatch = True
                else:
                    logging.info("OK Compare--->%s key values %s %s match" % (key, json1[key], json2[key]))
        else:
            logging.info("***MISMATCH*** Comparing json found a missing key %s in json2" % (key))
            mismatch = True

        if 'mismatch' in locals():
            if mismatch:
                logging.info(json1)
                logging.info(json2)
    return mismatch


def check_rewards(reward_epoch_start, party):
    rd = apiMod.get_rewards(party)
    if not rd:
        return 0

    logging.info(f"Searching for accrued rewards for delegator {party} after epoch {reward_epoch_start}")

    number_of_rewards = 0
    for epoch_reward in rd:
        if int(epoch_reward.get('epoch')) < int(reward_epoch_start):
            continue
        else:
            number_of_rewards += 1

    logging.info(f"Delegator {party} has {number_of_rewards} rewards after restore epoch {reward_epoch_start}")
    return number_of_rewards

def _convert_chk_deles_to_unique_current_set(delegations, chosen_epoch):
    # Get a unique set. Say they apply to the chosen epoch.
    selection_epoch = delegations[0]['epochSeq']
    delegations = [dele for dele in delegations if dele['epochSeq'] == selection_epoch]
    for dele in delegations:
        dele['epochSeq'] = chosen_epoch
    return delegations
