import time
from timeit import default_timer as get_time
from time import sleep
from CoreTesting.modules.govMod.governMod import *
from CoreTesting.modules.smartContractsMod.stakingMod import *
from CoreTesting.modules.assetsMod.astsMod import *
from CoreTesting.modules.marketTrad.marketsTrading import *
from CoreTesting.modules.apiMod.apiMod import *
from CoreTesting.modules.walletMod.walletsMod import *
from CoreTesting.modules.acctsMod.accountsMod import *
from CoreTesting.modules.apiMod.apiMod import *
from definitions import ROOT_DIR
from pathlib import Path
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from CoreTesting.conftest import grpc_stub_trd_data, data_grpc_channel, grpc_stub_trd, fix_worker_id, fix_w3, \
    getEpochData, pause_until_new_epoch, propstate, core_grpc_channel, grpc_stub_trd_core
from CoreTesting import conftest

LOGGER = logging.getLogger(__name__)


@pytest.mark.lnl_create
@pytest.mark.asyncio
async def test_lnl_create(
        NewAsset,
        UpdateNetworkParam,
        GetNetworkParams,
        wallet_create_auth,
        set_stake_holder,
        getEpochData,
        pause_until_new_epoch,
        get_node_details,
        Delegate_Submission,
        ERC20Deposit,
        ERC20Withdrawal,
        fix_w3,
        random_token_amount,
        fix_contract_info,
        grpc_stub_trd_data,
        WithdrawAsset,
        ContractEventStreamCheck,
        EBusGetMatchingEvents,
        get_api_delegations,
        CheckNetworkParam,
        get_api_parties,
        get_parties_stake,
        get_parties_stake_linkings,
        get_api_rewards,
        get_api_accounts,
        fix_all_eth_accounts,
        fix_web3_instance,
        get_api_asset_reward_pool,
        fix_return_erc20_asset_id,
        get_api_statistics,
        grpc_stub_trd_core,
        GetPartyAccountBal,
        context):
    output_folder = Path(
        os.getenv('SYSTEM_TESTS_LNL_STATE', ROOT_DIR / 'LNL' / 'system_state')
    )

    stats = get_api_statistics()
    LOGGER.info(f"Current block {stats.statistics.block_height}")

    clean_output_folder(output_folder)

    LOGGER.info("LNL Generate data step - start")
    test_start = get_time()

    await setup_reward_pool(ERC20Deposit, context, fix_all_eth_accounts, fix_web3_instance, random_token_amount)

    setup_users_and_wallets(context, wallet_create_auth, users_to_create=10)

    # set up staking balances
    min_stake_for_proposals = get_minimum_stake_for_proposals(GetNetworkParams)
    staking_profile = [{"stake": min_stake_for_proposals, "eth_account": 1},
                       {"stake": min_stake_for_proposals * 2, "eth_account": 2},
                       {"stake": min_stake_for_proposals * 3, "eth_account": 3},
                       {"stake": min_stake_for_proposals * 4, "eth_account": 4}]
    responses = setup_stakeholders(context, set_stake_holder, staking_profile)
    pause_until_new_epoch()  # ensures future proposals find stakeholders balances

    #
    # adjust network params to enacted and passed
    #
    proposers = [r[0] for r in responses]
    proposers_eth = [r[1] for r in responses]
    network_params_proposals = [
        {"proposer": proposers[0], "keyChange": "reward.staking.delegation.payoutDelay", "valChange": "1h",
         "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "1m", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
        {"proposer": proposers[2], "keyChange": "governance.proposal.asset.minVoterBalance",
         "valChange": "2", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
        {"proposer": proposers[0],
         "keyChange": "reward.staking.delegation.maxPayoutPerParticipant",
         "valChange": "1", "enactTimeOffset": 36000, "voteVal": "Y", "state": "Passed"},
        {"proposer": proposers[1], "keyChange": "governance.proposal.updateMarket.maxEnact",
         "valChange": "1760h0m0s", "enactTimeOffset": 36000, "voteVal": "Y", "state": "Passed"},
        {"proposer": proposers[2], "keyChange": "market.auction.maximumDuration",
         "valChange": "168h0m1s", "enactTimeOffset": 36000, "voteVal": "Y", "state": "Passed"}
    ]
    update_network_parameters(UpdateNetworkParam, network_params_proposals)

    # await setup_assets()

    # delegations
    delegation_profile = [{'node': 0, 'trader': 0, 'vega_tokens': min_stake_for_proposals},
                          {'node': 1, 'trader': 1, 'vega_tokens': min_stake_for_proposals}]
    delegate_stake_to_nodes(Delegate_Submission, delegation_profile, get_node_details, proposers)

    # # erc20 balances
    # # token deposits erc20 bridge
    deposit_profiles = [{"proposer": 2, "tokens": 4},
                        {"proposer": 3, "tokens": 20}]
    token_instance = fix_contract_info["token"][0]
    ERC20_asset_id = await make_erc20_deposits(EBusGetMatchingEvents,
                                               ERC20Deposit,
                                               GetPartyAccountBal,
                                               context,
                                               deposit_profiles,
                                               fix_return_erc20_asset_id,
                                               fix_w3,
                                               proposers,
                                               proposers_eth,
                                               random_token_amount,
                                               token_instance)

    # partial withdrawals to leave tokens on erc20 bridge
    withdrawal_profiles = [{"proposer": 2, "tokens": 2},
                           {"proposer": 3, "tokens": 10}]
    await make_erc20_withdrawals(EBusGetMatchingEvents, ERC20Withdrawal, ERC20_asset_id, GetPartyAccountBal,
                                 WithdrawAsset, context, grpc_stub_trd_data, proposers, proposers_eth,
                                 random_token_amount, token_instance, withdrawal_profiles)

    LOGGER.info("LNL Generate data step - end %s secs" % (get_time() - test_start))

    LOGGER.info("Need to wait for next two epoch to ensure pending rewards")
    pause_until_new_epoch()
    pause_until_new_epoch()
    LOGGER.info("\n" * 3)

    save_restart_data(GetNetworkParams, context, delegation_profile, deposit_profiles, getEpochData, get_api_accounts,
                      get_api_asset_reward_pool, get_api_delegations, get_api_parties, get_parties_stake_linkings,
                      network_params_proposals, output_folder, proposers)


def clean_output_folder(output_folder):
    LOGGER.info("Clearing output folder %s" % output_folder)
    output_folder.mkdir(parents=True, exist_ok=True)
    [f.unlink() for f in output_folder.glob("*") if f.is_file()]


async def setup_assets():
    pass
    # # # LOGGER.info("Setup Assets - start")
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
    # # # LOGGER.info("Setup Assets - end %s secs" % (get_time() - start))
    # # # LOGGER.info("\n" * 10)


def save_restart_data(GetNetworkParams, context, delegation_profile, deposit_profiles, getEpochData,
                            get_api_accounts, get_api_asset_reward_pool, get_api_delegations, get_api_parties,
                            get_parties_stake_linkings, network_params_proposals, output_folder, proposers):
    #
    # # run APIS to extract data for checking
    LOGGER.info("Output json data - start")
    json_start = get_time()
    # write epoch data - this the first new epoch after delegations
    epoch_data = getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    cur_epoch = epoch_data.epoch.seq
    (output_folder / "epoch.txt").write_text(
        str(cur_epoch) + "," + str(epoch_start) + "," + str(epoch_expiry)
    )
    parties_json = get_api_parties()
    (output_folder / 'parties.json').write_text(
        json.dumps(parties_json)
    )
    networkparams_json = GetNetworkParams()
    (output_folder / 'networkparams.json').write_text(
        json.dumps(networkparams_json)
    )
    with open(output_folder / 'network_params_proposals.txt', 'w') as f:
        for item in network_params_proposals:
            f.write("%s\n" % item)
    delegations_json = get_api_delegations()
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
        accounts_json = get_api_accounts(partyId=pubKey)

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
        response = get_parties_stake_linkings(partyId=pubKey)

        data.append(response)
        with open(output_folder / f"partiesStakeLinkings.json", mode='w+', encoding='utf-8') as json_output:
            json_output.write(json.dumps(data, indent=2))
    reward_bal = get_api_asset_reward_pool()
    LOGGER.info(f"Final reward balance before shutdown {reward_bal}")
    LOGGER.info("Output json data - end %s secs" % (get_time() - json_start))


async def make_erc20_withdrawals(EBusGetMatchingEvents, ERC20Withdrawal, ERC20_asset_id, GetPartyAccountBal,
                                 WithdrawAsset, context, grpc_stub_trd_data, proposers, proposers_eth,
                                 random_token_amount, token_instance, withdrawal_profiles):
    LOGGER.info("ERC20 Token withdrawals for users - start")
    start = get_time()
    for wth in withdrawal_profiles:
        withdrawal_amt = random_token_amount(token_instance, wth['tokens'])
        # ERC20_address = client.getAddresses(ERC20_asset)

        # sign withdraw submission
        trader = proposers[wth["proposer"]]
        await WithdrawAsset(trader=trader,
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
        events = conftest.events_bus_sub(
            conftest.busEventTypeDict.get("Withdrawal")["Name"],
            context=context,
            tmout=now + 60,
            pubkey=pubkey,
            state=state
        )

        Evts = EBusGetMatchingEvents(events,
                                     object='withdrawal',
                                     values=final_event, debug=False)

        assert len(Evts) == 1, "unable to match withdrawal STATUS_FINALIZED event"

        LOGGER.info("Found withdrawal event %s" % Evts)

        # sleep(10)

        request = trd.ERC20WithdrawalApprovalRequest(withdrawal_id=json.loads(Evts[0])['withdrawal']['id'])
        LOGGER.info("ERC20WithdrawalApprovalRequest %s" % request)

        c = 0
        while True:
            try:
                response_ERC20_vega = grpc_stub_trd_data.ERC20WithdrawalApproval(request)
                break
            except Exception as err:
                LOGGER.info("Error retrieving response from grpc %s" % err)
                c += 1
                if c > 20:
                    LOGGER.info("Giving up")
                    sys.exit(1)
                sleep(1)
                continue

        LOGGER.info("ERC20WithdrawalApproval response %s" % response_ERC20_vega)

        withdrawal_logs = await ERC20Withdrawal(
            bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
            token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
            wallet_public_key=context["walletsPubKeys"][trader],
            response_ERC20_vega=response_ERC20_vega,
            test_eth_account=proposers_eth[wth["proposer"]]
        )

        bal = GetPartyAccountBal(trader, "General", ERC20_asset_id)
        LOGGER.info(f"Vega Account Balance after withdrawal {bal}")
    LOGGER.info("ERC20 Token withdrawals for users - end %s secs" % (get_time() - start))
    LOGGER.info("\n" * 3)
    # #


async def make_erc20_deposits(EBusGetMatchingEvents, ERC20Deposit, GetPartyAccountBal, context, deposit_profiles,
                              fix_return_erc20_asset_id, fix_w3, proposers, proposers_eth, random_token_amount,
                              token_instance):
    LOGGER.info("ERC20 Token deposits for users - start")
    start = get_time()
    ERC20_asset, ERC20_asset_id = fix_return_erc20_asset_id
    #
    for dep in deposit_profiles:
        trader = proposers[dep["proposer"]]
        pubkey = context["walletsPubKeys"][trader]
        deposit_amt = random_token_amount(token_instance, fixed=dep["tokens"])
        LOGGER.info(f"Depositing {deposit_amt} for pk {pubkey}")
        deposit_logs = await ERC20Deposit(
            bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
            token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
            wallet_public_key=pubkey,
            test_eth_account=proposers_eth[dep["proposer"]],
            main_eth_account=fix_w3.eth.get_accounts()[0],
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
        events = conftest.events_bus_sub(
            conftest.busEventTypeDict.get("Deposit")["Name"],
            context=context,
            tmout=now + 60,
            pubkey=pubkey,
            state=state
        )

        Evts = EBusGetMatchingEvents(events,
                                     object='deposit',
                                     values=final_event, debug=False)

        assert len(Evts) == 1, "unable to match deposit STATUS_FINALIZED event"

        wait_for_bal = True
        now = time.time()
        bal = 0
        while wait_for_bal and (time.time() < now + 60):
            bal = GetPartyAccountBal(trader, "General", ERC20_asset_id)
            if int(bal) > 0:
                wait_for_bal = False
            else:
                time.sleep(1)
                LOGGER.info(f"Data Node Balance not yet updated for party {pubkey}")
        assert int(bal) > 0, f"Unable to confirm deposit balance for party {pubkey}"
        LOGGER.info(f"Deposit confirmed for party {pubkey} for {deposit_amt}")
    LOGGER.info("ERC20 Token deposits for users - end %s secs" % (get_time() - start))
    LOGGER.info("\n" * 3)
    return ERC20_asset_id


def delegate_stake_to_nodes(Delegate_Submission, delegation_profile, get_node_details, proposers):
    LOGGER.info("Delegate stake to nodes - start")
    start = get_time()
    all_nodes = get_node_details()
    for delegate in delegation_profile:
        node_id = all_nodes[delegate['node']].get('id')
        trader = proposers[delegate['trader']]
        tokens = format(delegate["vega_tokens"], '.0f')
        resp = Delegate_Submission(node_id, trader, str(tokens).encode('utf-8'))
        assert "errors" not in resp, "Delegate_Submission returned an error %s" % resp
    LOGGER.info("Delegate stake to nodes - end %s secs" % (get_time() - start))
    LOGGER.info("\n" * 3)


def update_network_parameters(UpdateNetworkParam, network_params_proposals):
    LOGGER.info("Adjust parameters - start")
    start = get_time()
    loop = asyncio.get_event_loop()
    co_routines = [
        asyncio.ensure_future(UpdateNetworkParam(proposer=np['proposer'],
                                                 voter=np['proposer'],
                                                 enactTimeOffset=np["enactTimeOffset"],
                                                 keyChange=np["keyChange"],
                                                 valChange=np["valChange"],
                                                 state=np["state"]))
        for np in network_params_proposals]
    responses = loop.run_until_complete(asyncio.gather(*co_routines))
    for prop_id in responses:
        assert prop_id is not None and not '', f"No proposal ID found"
    LOGGER.info("Adjust parameters - end %s secs" % (get_time() - start))
    LOGGER.info("\n" * 3)


def get_minimum_stake_for_proposals(GetNetworkParams):
    min_stake_for_proposals = get_network_setting(GetNetworkParams, "spam.protection.proposal.min.tokens")
    return min_stake_for_proposals


def get_network_setting(GetNetworkParams, network_setting):
    networkparams = GetNetworkParams()
    networkparams = networkparams["networkParameters"]
    spam_protection_proposal_min_tokens = \
        [x["value"] for x in networkparams if x["key"] == network_setting][0]
    min_stake_for_proposals = int(spam_protection_proposal_min_tokens)
    return min_stake_for_proposals


def setup_stakeholders(context, set_stake_holder, staking_profile):
    LOGGER.info("Setup stakeholders - start")
    start = get_time()
    loop = asyncio.get_event_loop()
    co_routines = [
        asyncio.ensure_future(set_stake_holder(stake["stake"], stake["eth_account"]))
        for stake in staking_profile]
    responses = loop.run_until_complete(asyncio.gather(*co_routines))
    evtBusTypeList = [conftest.busEventTypeDict.get("Staking")["Name"]]
    state = 'STATUS_ACCEPTED'
    for r in responses:
        pubKey = context["walletsPubKeys"][r[0]]
        accepted_event = {
            'status': state,
            'party': pubKey,
            'amount': str(r[2]),
            'type': 'TYPE_LINK'
        }
        tx_hash = r[3]
        now = time.time()

        staking_events = conftest.events_bus_sub(
            evtBusTypeList, context=context, tmout=now + 60, pubkey=pubKey, extra=tx_hash, state=state
        )
        if len(staking_events) == 0:
            raise Exception(f"Cant find stake linking event {accepted_event}")

        if len(staking_events) > 1:
            raise Exception(f"Multiple stake linking events found {accepted_event}")
    LOGGER.info("Setup stakeholders - end %s secs" % (get_time() - start))
    LOGGER.info("\n" * 3)
    return responses


def setup_users_and_wallets(context, wallet_create_auth, users_to_create=1):
    # # users/wallets
    LOGGER.info("Setting up traders/wallets - start")
    start = get_time()
    traders = []

    walletsPubKeys = {}
    for u in range(users_to_create):
        r_user = conftest.stringRand(10)
        pubKey = wallet_create_auth(r_user, conftest.good_pass)
        walletsPubKeys[r_user] = pubKey
        LOGGER.info("Setup User %s pubkey %s" % (r_user, pubKey))
    context["walletsPubKeys"] = walletsPubKeys
    LOGGER.info("Setting up traders/wallets - end %s secs" % (get_time() - start))


async def setup_reward_pool(ERC20Deposit, context, fix_all_eth_accounts, fix_web3_instance, random_token_amount):
    LOGGER.info("LNL Deposit rewards pool- start")
    pool_start = get_time()
    web3_instances = {
        'token': fix_web3_instance('VEGA', 'Base_Faucet_Token_ABI'),
        'bridge': fix_web3_instance('staking_bridge', 'Vega_Staking_Bridge_ABI')
    }
    context['web3_instances'] = web3_instances
    main_eth_account = fix_all_eth_accounts[0]
    token_instance = context['web3_instances']['token'][0]
    tokens = 100
    vega_pool = '0' * 64
    deposit_logs = await ERC20Deposit(
        bridge_contract=('erc20_bridge_1', 'ERC20_bridge_ABI'),
        token_contract=('VEGA', 'Base_Faucet_Token_ABI'),
        wallet_public_key=vega_pool,
        test_eth_account=main_eth_account,
        main_eth_account=main_eth_account,
        no_of_tokens_to_mint_override=random_token_amount(token_instance, fixed=tokens)
    )
    LOGGER.info("LNL Deposit rewards pool- end %s secs" % (get_time() - pool_start))
