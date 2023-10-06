from decimal import Decimal
import math
import time
import pytest

from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.rewardMod import rewardMod
from modules.transferMod import transferMod
from settings import *
from modules.utils import utils
from modules.govMod import governMod
from google.protobuf.empty_pb2 import Empty
from modules.vegacapsule.network import ERC20Bridge, Network, Token
from modules.vegacapsule import network
from modules.apiMod.apiMod import get_api

api = get_api()


@pytest.fixture(autouse=True, scope="module")
def validator_rewards_setup(context):
    # Reset networkMod param to something reasonable - reward.staking.delegation.minimumValidatorStake
    old_value_min_validator_stake = networkMod.return_network_param("reward.staking.delegation.minimumValidatorStake")
    old_value_epoch_length = networkMod.return_network_param("validators.epoch.length")

    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange="3000000000000000000",
        reset_param=False,
    )
    governMod.param_change(context=context, keyChange="validators.epoch.length", valChange="30s", reset_param=False)
    networkMod.stakeholders(
        context, force_new=True, stakeholder_type=("rewards_trader", 2, governMod.token_threshold(type="NetworkParam"))
    )
    # Deposit Vega tokens for the trader to be used for the rewards transfer
    deposit_vega_tokens = 1000
    token = network.Token()
    network.ERC20Bridge().erc20_deposits(
        context,
        token,
        context["rewards_trader"][0][0],
        networkMod.get_eth_accounts()[8],
        deposit_vega_tokens,
        True,
        True,
    )
    yield
    # check if we need to self delegate again after tests
    networkMod.all_nodes_self_delegate(context, initial_only=True)


@pytest.mark.network_infra
@pytest.mark.trading_network_infra_rewards
def test_rewards_from_trading_fees_calculated_and_distributed(context, new_node_generator):
    """
    Test to satisfy Acceptance Criteria
    0061-REWP-007 - Rewards from trading fees are calculated and distributed
    Run Vega with at least 5 tendermint validator nodes and at least 3 ersatz validator nodes each with different self-stake and delegation.
    A market is launched with settlement asset A, infrastructure fee of 0.01 = 1%. Market leaves opening auction and at least 10 trades occur with a total traded notial for fee purposes of at least 10000000 A.
    Epoch ends.
    The reward pool from trading in asset A is at least 0.01 x 10000000 = 100000.
    Each validator and delegator receives appropriate share of the 100000.
    """
    # First set the networkMod params
    # Reset networkMod param to something reasonable

    governMod.market(context=context, prefix="MarketID1", create_new=True)
    market = context["MarketID1"]

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    current_balance = rewardMod.get_api_asset_reward_pool(asset_id=vega_asset_id)
    logging.info(f"Starting reward balance {current_balance=}")
    mvs = int(networkMod.get_network_param("reward.staking.delegation.minimumValidatorStake").network_parameter.value)
    tokens_above_min_validator_stake = 3.45
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()

    node_details = networkMod.get_node_details()

    for n in node_details:
        # undelegate the self delegated
        n_staked_total = int(n["stakedByOperator"])
        assert n_staked_total == 0, f"Found a 'stakedByOperator' balance for {n} expected 0"
        networkMod.self_delegate(context, n["id"], tokens_above_min_validator_stake)

    # set an appropriate reward split
    governMod.param_change(context=context, keyChange="network.validators.ersatz.rewardFactor", valChange="0.5")
    governMod.param_change(context, keyChange="rewards.marketCreationQuantumMultiple", valChange="1000")
    # governMod.param_change(context, keyChange='market.fee.factors.infrastructureFee', valChange='0.01')

    # spin up and announce three new nodes and make them ersatz
    logging.info(f"ersatz validator setup...")
    node_generator = new_node_generator
    utils.reset_epoch(context, epoch_len="30s")

    # spin up and announce a new node and make it ersatz
    for node_no in range(1, 2):
        new_node_details = node_generator()
        new_node_details["id"] = utils.announce_node_to_pending(
            new_node_details["network_node"], new_node_details["pubKey"], new_node_details["index"]
        )
        networkMod.self_delegate(context, new_node_details["id"], mvs + ((node_no) * 10**18), already_scaled=True)
    logging.info(f"ersatz validator request submitted with increasing delegation amounts")
    # wait until we have the configuration we expect
    utils.wait_for_node_types(5, 1, 0)

    utils.pause_until_new_epoch()
    fund_global_epoch_seq = networkMod.getEpochData().epoch.seq

    logging.info(f"EPOCH 1 - funding global epoch {fund_global_epoch_seq}")
    reward_bal = rewardMod.fund_global_reward_account(context=context, token_amount=33)

    order_profile_dict = [
        {
            "market": market,
            "size": 100,
            "price": 970,
            "side": "Buy",
            "trader": context["rewards_trader"][1][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
        {
            "market": market,
            "size": 100,
            "price": 970,
            "side": "Sell",
            "trader": context["rewards_trader"][0][0],
            "tforce": "GTC",
            "confirm_order": True,
        },
    ]
    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)
    assert (
        len(marketsTrading.get_trade_for_orders(order_list, wait_time=20)) == 1
    ), f"Failed to confirm 1 trade from 2 orders submitted"
    logging.info(f"post trades epoch {networkMod.getEpochData().epoch.seq}")
    market_cumulative_trade_volume1 = marketsTrading.get_market_cumulative_trade_volume(market_id=market)
    market_threshold1 = marketsTrading.calculate_market_threshold_value(market_id=market)
    assert market_cumulative_trade_volume1 > market_threshold1
    logging.info(f"{market_cumulative_trade_volume1=} > {market_threshold1=}")
    trading_rewards_epoch_seq = networkMod.getEpochData().epoch.seq

    utils.pause_until_new_epoch()

    logging.info(f"EPOCH 2 - {networkMod.getEpochData().epoch.seq}")

    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    # Each validator and delegator receives appropriate share of the 100000
    # Iterate through the node details and ensure reward payouts are made
    rewardMod.verify_validator_staking_pos_rewards(
        epoch=fund_global_epoch_seq,
        transfer_asset=vega_asset_id,
        global_reward_bal=reward_bal,
        trades=market_trades,
    )


@pytest.mark.full
@pytest.mark.testrewards
def test_rewards_minimum_validator_stake(context):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-002
    """
    # Retrieve and store the networkMod param - reward.staking.delegation.minimumValidatorStake
    min_validator_stake = int(networkMod.return_network_param("reward.staking.delegation.minimumValidatorStake"))

    # Set tokens to greater than the reward.staking.delegation.minimumValidatorStake param
    tokens_above_min_validator_stake = 3.45
    token = network.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)
    assert scaled_token > min_validator_stake

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes

    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=tokens_above_min_validator_stake)

    # First get Node details
    node_details = networkMod.get_node_details()

    # Now that the delegations are done , wait for a fresh epoch
    # for the delegations to be updated
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=120)

    # Wait for another epoch for the rewards payouts to happen
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Check events to assert if validator rewards are paid out
    node_details = networkMod.get_node_details()
    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )

        # TODO: To be turned ON after data node defect is closed - https://github.com/vegaprotocol/data-node/issues/649
        # Data node not returning rewards / reward summaries
        # Also check via the data node api
        # reward_amount = Decimal(
        #     get_reward_amount_party_epoch(epoch_seq, n["pubKey"]))
        # logging.info(f"Retrieved rewards for party is {reward_amount}")
        # assert reward_amount > Decimal(
        #     0), f"Rewards generated {reward_amount} for validator when validator stake is less than minimumValidatorStake param"
        # logging.info(
        #     "NO rewards generated for validator when validator self delegation less than minimumValidatorStake param")

    # Now update the reward.staking.delegation.minimumValidatorStake param to be more than the available delegations

    governMod.param_change(
        context=context,
        keyChange="reward.staking.delegation.minimumValidatorStake",
        valChange=str(min_validator_stake * 10),
    )

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Top up the rewards pool
    rewardMod.fund_global_reward_account(context=context, token_amount=100)

    # Wait for a fresh epoch
    for i in range(0, 3):
        utils.pause_until_new_epoch()
        epoch_seq = networkMod.getEpochData().epoch.seq
        node_details = networkMod.get_node_details()
        # Iterate through the node details and ensure reward payouts are NOT made
        for n in node_details:
            rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=epoch_seq,
                reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                asset_id=vega_asset_id,
                expected_events=0,
            )

        # TODO: To be turned ON after data node defect is closed - https://github.com/vegaprotocol/data-node/issues/649
        # Data node not returning rewards / reward summaries
        # Also check via the data node api
        # reward_amount = Decimal(
        #     get_reward_amount_party_epoch(epoch_seq, n["pubKey"]))
        # logging.info(f"Retrieved rewards for party is {reward_amount}")
        # assert reward_amount <= Decimal(
        #     0), f"Rewards generated {reward_amount} for validator when validator stake is less than minimumValidatorStake param"
        # logging.info(
        #     "NO rewards generated for validator when validator self delegation less than minimumValidatorStake param")

    # Now undelegate all validator self delegations from the nodes , so that other tests are unaffected
    undelegate_all_validator_self_delegations(context=context, amount=str(scaled_token))


@pytest.mark.full
@pytest.mark.testrewards
def test_rewards_validator_delegation_share(context):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-003, 0061-REWP-004, 0061-REWP-005, 0061-REWP-011
    """
    # Retrieve and store the delegator share
    val_rewards_delegation_share = float(networkMod.return_network_param("reward.staking.delegation.delegatorShare"))

    # Delegate to nodes the same amounts
    tokens_above_min_validator_stake = 3.89
    token = network.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)

    # Iterate through the node details and ensure same number of tokens are delegated to all nodes

    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=tokens_above_min_validator_stake)

    # First get Node details
    node_details = networkMod.get_node_details()

    # Make sure there are delegations from users
    tokens_to_delegate = str(1500000000000000000)
    i = 0
    for n in node_details:
        networkMod.submit_delegation_trx(
            context=context, node_id=n["id"], trader=context["rewards_trader"][i][0], amount=tokens_to_delegate
        )
        i += 1

    # Now that the delegations are done , wait for a fresh epoch
    # for the delegations to be updated
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for another epoch for the rewards payouts to happen
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    vega_asset_id = networkMod.return_VEGA_asset_details()[1]

    # Check events to assert if validator rewards are paid out
    node_details = networkMod.get_node_details()
    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Iterate through the  traders and ensure reward payouts are made
    for i in range(0, 1):
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Now that both the validators and delegators are being paid the rewards , change the delegator share param to 0
    # Then only the validators will receive rewards and the delegators will NOT receive any rewards
    governMod.param_change(context=context, keyChange="reward.staking.delegation.delegatorShare", valChange="0")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    val_rewards_delegation_share = float(networkMod.return_network_param("reward.staking.delegation.delegatorShare"))
    logging.info(f"Delegator share is {val_rewards_delegation_share}")
    epoch_seq = networkMod.getEpochData().epoch.seq
    logging.info(f"Epoch seq of fund transfer is {epoch_seq}")
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Iterate through the  traders and ensure NO reward payouts are made
    for i in range(0, 1):
        logging.info(f"Rewards Trader {i} is {context['pubkeys'][context['rewards_trader'][i][0]]}")
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
            expected_events=0,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
            expected_events=0,
        )

    # Now change the delegator share param to 1
    # Then only the delegators will receive rewards and the validators will NOT receive any rewards
    # Question: is the validator still a delegator - if so will reward be paid ???

    governMod.param_change(context=context, keyChange="reward.staking.delegation.delegatorShare", valChange="1")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    # Wait for Zohar's response and then update test
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Iterate through the  traders and ensure reward payouts are made
    for i in range(0, 1):
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Now change the delegator share param to 0.5
    # Then both the delegators and validators will receive rewards
    governMod.param_change(context=context, keyChange="reward.staking.delegation.delegatorShare", valChange="0.5")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Now that we are in a fresh epoch , fund the global rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Iterate through the  traders and ensure reward payouts are made
    for i in range(0, 1):
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=context["pubkeys"][context["rewards_trader"][i][0]],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Now undelegate all validator self delegations from the nodes , so that other tests are unaffected
    undelegate_all_validator_self_delegations(context=context, amount=str(scaled_token))

    # Also, undelegate all delegator delegations from the nodes, so that other tests are unaffected
    undelegate_all_delegator_delegations(context=context, amount=tokens_to_delegate)


@pytest.mark.network_infra
@pytest.mark.big_network
@pytest.mark.testrewards
def test_rewards_five_validator_tm_ersatz_pending(context, require_five_nodes):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-001
    Rewards payment when TM validator goes offline but the multi sig key NOT removed
    i.e. spare key on the multi sig contract
    """
    # Change networkMod param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="0")

    # make sure everyone has something delegated
    node_details = networkMod.get_node_details()
    for n in node_details:
        if int(n["stakedByOperator"]) == 0:
            to_delegate = int(networkMod.return_network_param("spam.protection.delegation.min.tokens"))
            networkMod.self_delegate(
                context,
                node_id=n["id"],
                tokens_to_stake=to_delegate,
                already_scaled=True,
            )

    # Get the number of signers on the multisig contract
    node = Network.get_node(node_details[0]["id"])

    # Wait for an epoch for the delegations to be processed
    utils.pause_until_new_epoch()

    # All nodes have equal delegations, now fund the reward pool
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Now that all nodes get reward payments, change networkMod param so that
    # one of the nodes is demoted and there is a spare key on the multisig contract
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")

    utils.pause_until_new_epoch(no_epochs=1)
    utils.wait_for_node_types(n_tendermint=4, n_ersatz=1, n_pending=0)

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Top up the rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Identify the ersatz validator
    node_details = networkMod.get_node_details()
    for n in node_details:
        if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ":
            logging.info("Found the ersatz validator")
            ersatz_validator_pub_key = n["pubKey"]
            ersatz_validator_node_id = n["id"]

    # Wait for a fresh epoch
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Ensure the ersatz validator gets reward payments
    rewardMod.check_reward_payouts_from_events(
        event_type="Rewards",
        party_id=ersatz_validator_pub_key,
        epoch_seq=epoch_seq,
        reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
        asset_id=vega_asset_id,
    )
    rewardMod.check_reward_payouts_from_events(
        event_type="Rewards",
        party_id=ersatz_validator_pub_key,
        epoch_seq=epoch_seq,
        reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
        asset_id=vega_asset_id,
    )

    # Iterate through the node details and ensure NO reward payouts are made for the TM validators
    for n in node_details:
        if n["pubKey"] != ersatz_validator_pub_key:
            rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=epoch_seq,
                reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                asset_id=vega_asset_id,
                expected_events=0,
            )
            rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=epoch_seq,
                reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                asset_id=vega_asset_id,
                expected_events=0,
            )

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")


@pytest.mark.network_infra
@pytest.mark.big_network
@pytest.mark.testrewards
def test_rewards_five_validator_no_multisig_for_ersatz(context, require_five_nodes):
    """
    Test to satisfy Acceptance Criteria - 0061-REWP-006
    Reward payments when multisig contract NOT updated after a validator set change
    """
    # Change networkMod param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="0")

    # Delegate to nodes the same amounts
    tokens_above_min_validator_stake = 3.89
    token = network.Token()
    scaled_token = token.erc20_token_formatter(fixed=tokens_above_min_validator_stake)

    # ensure clean slate, no total delegations and nothing on the staking bridge
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=tokens_above_min_validator_stake)

    # Get the number of signers on the multisig contract
    # First get Node details
    node_details = networkMod.get_node_details()

    node = Network.get_node(node_details[0]["id"])
    multisig_valid_signers = network.MultiSigControlContract.get_valid_signer_count()

    # Wait for an epoch for the delegations to be processed
    utils.pause_until_new_epoch()

    # All nodes have equal delegations, now fund the reward pool
    vega_asset_id = networkMod.return_VEGA_asset_details()[1]
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch for the rewards to be paid out
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
            asset_id=vega_asset_id,
        )
        rewardMod.check_reward_payouts_from_events(
            event_type="Rewards",
            party_id=n["pubKey"],
            epoch_seq=epoch_seq,
            reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
            asset_id=vega_asset_id,
        )

    # Now that all nodes get reward payments, change networkMod param to 4
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    # governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners",
    #                        valChange="4")

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Wait for the nodes to be updated
    utils.wait_for_node_types(n_tendermint=4, n_ersatz=1, n_pending=0)

    # Now, there will be 3 TM , 1 ersatz and 1 pending validator
    # Identify the ersatz validator and remove their multisig key
    node_details = networkMod.get_node_details()

    for n in node_details:
        if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ":
            logging.info("Found the ersatz validator")
            ersatz_validator_pub_key = n["pubKey"]
            ersatz_validator_node_id = n["id"]
            to_remove = Network.get_node(ersatz_validator_node_id)
            networkMod.remove_node_from_multisig_contract(to_remove)

    # Once again get the number of signers after the node has been removed
    new_multisig_valid_signers = network.MultiSigControlContract.get_valid_signer_count()
    assert multisig_valid_signers > new_multisig_valid_signers

    # Now undelegate from one of the TM validators , so that they are pushed down and the ersatz validator is promoted
    node_details = networkMod.get_node_details()
    for n in node_details:
        if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT":
            validator_to_be_demoted_pk = n["pubKey"]
            validator_to_be_demoted_node_id = n["id"]
            n_staked_total = int(n["stakedByOperator"])
            if n_staked_total > 0:
                # Un delegate some the tokens from the node
                networkMod.self_undelegate(
                    context, n["id"], int(n_staked_total - 3000000000000000000), already_scaled=True
                )
                break

    # Wait for an epoch for the undelegation to be applied
    utils.pause_until_new_epoch(no_epochs=2)

    # Check if the validator status have changed
    # First check if the ersatz validator has been upgraded to TM
    node_details = networkMod.get_node_details(node=ersatz_validator_node_id)
    assert node_details["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"

    # Next check if the ersatz validator has been upgraded to TM
    node_details = networkMod.get_node_details(node=validator_to_be_demoted_node_id)
    assert node_details["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ"

    # Wait for a fresh epoch
    utils.pause_until_new_epoch()

    # Top up the rewards account
    rewardMod.fund_global_reward_account(context=context, token_amount=12)

    # Wait for a fresh epoch
    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    # Ensure reward payouts are made for the demoted node i.e. the new ersatz validator
    rewardMod.check_reward_payouts_from_events(
        event_type="Rewards",
        party_id=validator_to_be_demoted_pk,
        epoch_seq=epoch_seq,
        reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
        asset_id=vega_asset_id,
    )
    rewardMod.check_reward_payouts_from_events(
        event_type="Rewards",
        party_id=validator_to_be_demoted_pk,
        epoch_seq=epoch_seq,
        reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
        asset_id=vega_asset_id,
    )

    # Iterate through the node details and ensure reward payouts are made for all validators except
    # for the promoted ersatz validator who does not have the mutlisig key
    node_details = networkMod.get_node_details()
    for n in node_details:
        if n["pubKey"] != validator_to_be_demoted_pk:
            rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=epoch_seq,
                reward_type="ACCOUNT_TYPE_GLOBAL_REWARD",
                asset_id=vega_asset_id,
                expected_events=0,
            )
            rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=epoch_seq,
                reward_type="ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                asset_id=vega_asset_id,
                expected_events=0,
            )

    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="5")


@pytest.mark.network_infra
@pytest.mark.big_network
@pytest.mark.testrewards
def test_validator_score_competition_level(context, require_five_nodes):
    """
    Test to satisfy Acceptance Criteria
    0061-REWP-008 - Change of networkMod parameter reward.staking.delegation.competitionLevel
    will change the level of competition of the validators
    0061-REWP-009 - Change of networkMod parameter reward.staking.delegation.minimumValidatorStake
    will change minimum amount required for own stake a validator has.
    """
    # Change networkMod param
    governMod.param_change(
        context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="8000000000000000000"
    )

    utils.pause_until_new_epoch(no_epochs=2)
    epoch_seq = networkMod.getEpochData().epoch.seq
    epoch_details = networkMod.getEpochData(id=epoch_seq - 1, return_json=True)

    for validator in epoch_details["epoch"]["validators"]:
        assert float(validator["rewardScore"]["validatorScore"]) == 0

    governMod.param_change(context=context, keyChange="reward.staking.delegation.minimumValidatorStake", valChange="0")

    utils.pause_until_new_epoch(no_epochs=2)
    epoch_seq = networkMod.getEpochData().epoch.seq

    epoch_details = networkMod.getEpochData(id=epoch_seq - 1, return_json=True)

    for validator in epoch_details["epoch"]["validators"]:
        assert float(validator["rewardScore"]["validatorScore"]) > 0

    node_details = networkMod.get_node_details()

    total_staked = 0
    number_of_nodes = 0
    for n in node_details:
        n_id = n["id"]
        n_pub_key = n["pubKey"]
        n_staked_total = n["stakedTotal"]
        total_staked += int(n["stakedTotal"])
        number_of_nodes += 1

    # Retrieve the networkMod params to calculate the validator score
    min_number_of_validators = int(networkMod.return_network_param("reward.staking.delegation.minValidators"))
    competition_level = float(networkMod.return_network_param("reward.staking.delegation.competitionLevel"))
    optimal_stake_multiplier = float(
        networkMod.return_network_param("reward.staking.delegation.optimalStakeMultiplier")
    )

    epoch_seq = networkMod.getEpochData().epoch.seq
    utils.pause_until_new_epoch()

    n_linear_score, n_total_val_score = get_validator_score(
        node_details=node_details,
        node_id=n_id,
        totalStake=total_staked,
        minVal=min_number_of_validators,
        numVall=number_of_nodes,
        compLevel=competition_level,
        optimal_stake_multiplier=optimal_stake_multiplier,
    )

    logging.info(f"raw val score calculated is {n_linear_score}")

    # Assert the value against the values from the api
    epoch_details = networkMod.getEpochData(id=epoch_seq, return_json=True)
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == n_id:
            assert math.isclose(float(n_linear_score), float(validator["rewardScore"]["rawValidatorScore"]))

    # Amend the competition level networkMod param
    governMod.param_change(context=context, keyChange="reward.staking.delegation.competitionLevel", valChange="3.1")
    competition_level = float(networkMod.return_network_param("reward.staking.delegation.competitionLevel"))

    utils.pause_until_new_epoch()
    n_linear_score, n_total_val_score = get_validator_score(
        node_details=node_details,
        node_id=n_id,
        totalStake=total_staked,
        minVal=min_number_of_validators,
        numVall=number_of_nodes,
        compLevel=competition_level,
        optimal_stake_multiplier=optimal_stake_multiplier,
    )

    logging.info(f"raw val score calculated after comp level param change is {n_linear_score}")
    epoch_details = networkMod.getEpochData(id=epoch_seq, return_json=True)
    for validator in epoch_details["epoch"]["validators"]:
        if validator["id"] == n_id:
            assert math.isclose(float(n_linear_score), float(validator["rewardScore"]["rawValidatorScore"]))


@pytest.mark.testrewards
def test_no_cap_delegation_amount(
    context,
):
    """
    No max cap on delegation amount is applied
    Delegators and validators are free to delegate any number of tokens
    Refer to Ticket for details - https://github.com/vegaprotocol/vega/pull/4391
    """
    reset_epoch_length = False

    # Get the Network Params, check and update them as appropriate
    params = networkMod.GetNetworkParams()
    nps = params["networkParameters"]

    validators_epoch_length = [x["value"] for x in nps if x["key"] == "validators.epoch.length"][0]
    if validators_epoch_length != "1m":
        reset_epoch_length = True
        utils.reset_epoch(context, "1m")

    # Set up the config for the Web 3 instances to mint, stake and delegate tokens
    main_eth_account = networkMod.get_eth_accounts()[0]
    test_eth_account1 = networkMod.get_eth_accounts()[1]
    test_eth_account2 = networkMod.get_eth_accounts()[2]
    context["test_eth_account1"] = test_eth_account1
    context["test_eth_account2"] = test_eth_account2
    context["main_eth_account"] = main_eth_account
    token = network.Token()

    # Set up the stakeholders to delegate tokens to the nodes
    stake_holders = []
    stake_holderskeys = {}
    staked_tokens = token.erc20_token_formatter(fixed=1000000)
    for sh in range(2):
        start = time.time()
        logging.info("Setup stakeholder - start %s " % time.time())
        stake_holder, pub_wallet, test_eth_account1, no_tokens = networkMod.set_stake_holder(
            context, staked_tokens, already_scaled=True
        )
        pk = context["pubkeys"][stake_holder]
        logging.info(f"Setup stakeholder {pk} - {(time.time() - start)} %s secs")
        stake_holderskeys[stake_holder] = pk
        stake_holders.append(stake_holder)

    # Get node details and store the total stake
    before_stakedByDelegates = {}
    after_stakedByDelegates = {}
    node_details = networkMod.get_node_details()
    n = node_details[0]
    n_id = n["id"]
    before_stakedByDelegates = int(n["stakedByDelegates"])

    # Delegate large number of tokens - 1M to a node - No cap should be applied and the delegation should be successful

    staked_total_node1 = before_stakedByDelegates
    delegated_tokens_large = 1000000
    user_delegated_tokens = token.erc20_token_formatter(fixed=delegated_tokens_large)
    cur_epoch = int(api.grpc_stub_trd_data_v2.GetEpoch(Empty()).epoch.seq)
    logging.info(f"{stake_holders[0]} Delegating {user_delegated_tokens} tokens in epoch {cur_epoch}")
    # submit delegation for party
    submit_delegation(context, user_delegated_tokens, n_id, stake_holders[0])

    utils.pause_until_new_epoch()

    node_details = networkMod.get_node_details()
    n = node_details[0]
    after_stakedByDelegates = int(n["stakedByDelegates"])

    logging.info(
        f"Node [n_id] total stake before large delegation {staked_total_node1}, after delegating {user_delegated_tokens} tokens total now {after_stakedByDelegates}"
    )
    # assert before_stakedByDelegates + user_delegated_tokens == after_stakedByDelegates, "Large value delegation unsuccessful"

    # now self delegate super large amount

    before_stakedByOperator = int(n["stakedByOperator"])
    after_stakedByOperator = {}
    operator_delegated_tokens = 1000000

    # operator self delegates
    networkMod.self_delegate(context, n_id, operator_delegated_tokens)
    utils.pause_until_new_epoch()

    node_details = networkMod.get_node_details()
    n = node_details[0]
    after_stakedByOperator = int(n["stakedByOperator"])

    logging.info(
        f"Node total stake before large self delegation {before_stakedByOperator}, after delegating {user_delegated_tokens} tokens total now {after_stakedByOperator}"
    )
    # assert before_stakedByOperator + operator_delegated_tokens == after_stakedByOperator, "Large value self delegation unsuccessful"

    # Reset networkMod params to original values
    # TODO: To be revisited during refactor
    if reset_epoch_length == True:
        reset_network_param("validators.epoch.length", validators_epoch_length, context)


@pytest.mark.network_infra
@pytest.mark.testrewards
def test_rewards_ranking_metric(context, require_five_nodes, market, new_traders, new_node_generator):
    """
    0056-REWA-091
    If a party is a consensus or standby validator their validator ranking reward metric
    should be set to their ranking score

    0056-REWA-092
    If a party is not a consensus or standby validator their validator ranking reward metric should be set to 0
    """
    # Delegate to nodes the same amounts
    tokens_above_min_validator_stake = 3

    # make sure standby nodes get rewards
    ersatz_rewardFactor = Decimal(
        networkMod.get_network_param("network.validators.ersatz.rewardFactor").network_parameter.value
    )
    assert ersatz_rewardFactor > Decimal(0)

    # ensure clean slate, no total delegations and nothing on the staking bridge
    networkMod.undelegate_all_existing_parties(context)
    networkMod.all_nodes_undelegate()
    networkMod.all_nodes_remove_self_stake()
    networkMod.all_nodes_self_delegate(context, tokens=tokens_above_min_validator_stake)

    # demote one of 5 nodes to a standby node
    governMod.param_change(context=context, keyChange="network.validators.multisig.numberOfSigners", valChange="4")
    governMod.param_change(context=context, keyChange="network.validators.tendermint.number", valChange="4")
    utils.wait_for_node_types(4, 1, 0)

    # add a pending node (non-consensus or standby)
    governMod.param_change(
        context=context, keyChange="network.validators.ersatz.multipleOfTendermintValidators", valChange="0.3"
    )
    # self delegate to get the positive performance score and wait for some heartbeats to be sent
    # node_generator = new_node_generator
    new_node = new_node_generator()

    # Announce a new node
    new_node["id"] = utils.announce_node_to_pending(new_node["network_node"], new_node["pubKey"], new_node["index"])
    networkMod.self_delegate(context, new_node["id"], tokens_above_min_validator_stake)
    utils.wait_for_node_types(4, 1, 1)

    # # self delegate to get the positive performance score and wait for some heartbeats to be sent
    # networkMod.self_delegate(context, new_node["id"], tokens_above_min_validator_stake)
    # utils.pause_until_new_epoch()
    # utils.wait_for_node_types(5, 1, 0)

    # Create a Trade
    _, ord_id_buy = limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Buy",
        trader=new_traders[0],
        tforce="GTC",
    )
    limit_order_submit(
        context,
        market=context["MarketID"],
        size=10,
        price=960,
        side="Sell",
        trader=new_traders[1],
        tforce="GTC",
        confirm_datanode=True,
    )

    # check we have a trade
    market_trades = marketsTrading.GetTradesForMarket(marketId=market)
    test_trade = next((t for t in market_trades if t["buyOrder"] == ord_id_buy), None)
    assert test_trade, f"Test pre-requisite - must have a trade {ord_id_buy}"

    # fund the reward pool
    transfer = transferMod.Transfers(
        transfer_submitter=context["rewards_trader"][0][0],
        transfer_to_account=context["AssetID"],
        transfer_to_account_type="RewardValidatorRanking",
        transfer_market=market,
        transfer_amount=1,
    )
    start_epoch = int(networkMod.getEpochData().epoch.seq)
    transfer.recurring = True
    transfer.transfer_recurring(
        add_precision=True,
        transfer_start_epoch=start_epoch,
        transfer_end_epoch=start_epoch + 3,
        use_dispatch_strategy=True,
        entity_scope="Individual",
        metric="ValidatorRanking",
        lock_period=1,
    )

    # rewards to be paid out after the end of epoch, so wait until next epoch to start then check
    utils.pause_until_new_epoch()

    # get node details
    node_details = networkMod.get_node_details()

    sum_ranking = float(0)
    node_rewards = {}
    # Iterate through the node details and ensure reward payouts are made
    for n in node_details:
        logging.info(f"Node details: {n}")
        node_ranking_score = n["rankingScore"]["rankingScore"]
        assert float(node_ranking_score) > 0, f"Expecting node to have a ranking score by this point - {n=}"

        # non-validator node will not get reward
        if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_PENDING":
            rp = rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=start_epoch,
                reward_type="ACCOUNT_TYPE_REWARD_VALIDATOR_RANKING",
                asset_id=context["AssetID"],
                expected_events=0,
            )

        # validator and standy node will get reward
        if (
            n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT"
            or n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ"
        ):
            rp = rewardMod.check_reward_payouts_from_events(
                event_type="Rewards",
                party_id=n["pubKey"],
                epoch_seq=start_epoch,
                reward_type="ACCOUNT_TYPE_REWARD_VALIDATOR_RANKING",
                asset_id=context["AssetID"],
                return_events=True,
            )
            assert len(rp) == 1, f"expected one payout per epoch - {rp}"

            percentOfTotalReward = rp[0]["rewardPayout"]["percentOfTotalReward"]
            node_rewards[n["id"]] = {
                "rankingScore": node_ranking_score,
                "percentOfTotalReward": percentOfTotalReward,
            }
            sum_ranking = sum_ranking + float(node_ranking_score)

    # validator ranking reward metric == their node ranking score
    for id in node_rewards:
        ranking_score = float(node_rewards[id]["rankingScore"])
        actual_reward_pct = node_rewards[id]["percentOfTotalReward"]

        # round to same dp as actual_reward_pct
        dp = str(actual_reward_pct)[::-1].find(".")
        normalised_ranking_score = round(((ranking_score / sum_ranking) * 100), dp)

        assert normalised_ranking_score == float(
            actual_reward_pct
        ), f"scores are not the same {normalised_ranking_score} == {float(actual_reward_pct)}"


def get_normalised_score(node_details, node_id, totalStake, minVal, numVall, compLevel):
    valScore = {}
    totalValScore = 0
    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            valScore[n_id] = min(int(n["stakedTotal"]) / totalStake, 1 / max(minVal, numVall / compLevel))
        totalValScore += valScore[n_id]

    if totalValScore != 0:
        normalisedScore = valScore[node_id] / totalValScore
    else:
        normalisedScore = 1.0
    logging.info(f"normalisedScore is {normalisedScore}")
    return normalisedScore


def get_validator_score(node_details, node_id, totalStake, minVal, numVall, compLevel, optimal_stake_multiplier):
    """
    New Logic for calculate validator score
    Refer Specs for more details - https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0061-simple-POS-rewards-SweetWater.md
    """
    valScore = {}
    totalValScore = 0
    linearScore = 0
    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            a = max(minVal, (numVall / compLevel))
            logging.debug(f"Value of a is {a}")
            optStake = totalStake / a
            penaltyFlatAmt = max(0.0, int(n["stakedTotal"]) - optStake)
            penaltyDownAmt = max(0.0, int(n["stakedTotal"]) - optimal_stake_multiplier * optStake)
            valScore[n_id] = (int(n["stakedTotal"]) - penaltyFlatAmt - penaltyDownAmt) / totalStake
            valScore[n_id] = min(1.0, max(0.0, valScore[n_id]))
            if n_id == node_id:
                linearScore = valScore[n_id]
        totalValScore += valScore[n_id]

    logging.info(f"Linear Score is {linearScore}")
    logging.info(f"Total validator Score is {totalValScore}")
    return linearScore, totalValScore


def submit_delegation(context, delegated_tokens, node_id, stake_holder):
    resp, epoch = networkMod.submit_delegation_trx(
        context, node_id, stake_holder, str(delegated_tokens).encode("utf-8")
    )
    if "errors" in resp:
        return False
    pk = context["pubkeys"][stake_holder]
    logging.info(f"{pk} Delegated {delegated_tokens} to {node_id=} {epoch=}")
    return


def reset_network_param(network_param_name, network_param_value, context):
    governMod.param_change(context, network_param_name, network_param_value)


def undelegate_all_validator_self_delegations(context=None, amount=None):
    node_details = networkMod.get_node_details()

    # Iterate through the node details and undelegate
    for n in node_details:
        n_staked_by_operator = int(n["stakedByOperator"])
        if n_staked_by_operator > 0:
            # Un delegate all the tokens from the node
            networkMod.self_undelegate(context, n["id"], amount, already_scaled=True)


def undelegate_all_delegator_delegations(context=None, amount=None):
    node_details = networkMod.get_node_details()
    i = 0
    for n in node_details:
        n_staked_by_delegator = int(n["stakedByDelegates"])
        networkMod.submit_undelegation_trx(
            context=context, node_id=n["id"], trader=context["rewards_trader"][i][0], amount=amount
        )
        i += 1
