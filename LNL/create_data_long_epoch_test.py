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

from LNL.create_data_test import clean_output_folder, setup_reward_pool, setup_users_and_wallets,\
    get_minimum_stake_for_proposals, setup_stakeholders, update_network_parameters, delegate_stake_to_nodes,\
    make_erc20_deposits, make_erc20_withdrawals, save_restart_data

LOGGER = logging.getLogger(__name__)


@pytest.mark.lnl_create
@pytest.mark.asyncio
async def test_lnl_create_long_epoch(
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

    # For this test, we want to make sure that we come back up in the middle of the epoch that we last saw. Let's
    # update to a longer epoch time to make sure this can happen.
    # We do this at the end so as not to slow down all of the other stuff previously arranged in the test..

    network_params_proposals = [
        {"proposer": proposers[1], "keyChange": "validators.epoch.length",
         "valChange": "10m", "enactTimeOffset": 16, "voteVal": "Y", "state": "Enacted"},
    ]
    update_network_parameters(UpdateNetworkParam, network_params_proposals)
    wait_until_epoch_length_updated(getEpochData, 10*60)

    save_restart_data(GetNetworkParams, context, delegation_profile, deposit_profiles, getEpochData,
                            get_api_accounts, get_api_asset_reward_pool, get_api_delegations, get_api_parties,
                            get_parties_stake_linkings, network_params_proposals, output_folder, proposers)


def wait_until_epoch_length_updated(getEpochData, epoch_length):
    timeout = 5 * 60
    now = time.time()
    epoch_data = getEpochData()
    epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
    epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    cur_epoch = epoch_data.epoch.seq
    last_epoch = 0

    while (epoch_expiry - epoch_start) != epoch_length and time.time() - now < timeout:
        if cur_epoch > last_epoch:
            LOGGER.info(f"Waiting for updated epoch length {epoch_length}. Epoch: {cur_epoch} Length: {epoch_expiry - epoch_start}")
            LOGGER.info(f"Time until current epoch expiry: {epoch_expiry-now}")
        time.sleep(1)
        last_epoch = cur_epoch
        epoch_data = getEpochData()
        cur_epoch = epoch_data.epoch.seq
        epoch_start = float(epoch_data.epoch.timestamps.start_time) / 1000000000
        epoch_expiry = float(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    assert time.time() - now < timeout, f"Timed out waiting for epoch length to update. Expected: {epoch_length} Current length: {epoch_expiry - epoch_start}"
    LOGGER.info(f"Epoch length updated. Epoch: {cur_epoch} Length: {epoch_expiry - epoch_start}")
