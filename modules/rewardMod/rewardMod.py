import json
import logging
import math
import sys
import time
from collections import defaultdict
import grpc
import pandas as pd
import settings
from modules import exceptionHandler
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.vegacapsule import network
from modules.orderMod import ordersMod
from modules.transferMod.transferMod import Transfers
from modules.utils import utils
from settings import busEventTypeDict, GLOBAL_REWARDS_ACCOUNT_NUMBER
from modules.apiMod.apiMod import get_api
from data_node.api.v2 import trading_data_pb2 as trd_v2
from google.protobuf.json_format import MessageToDict
from modules.acctsMod import accountsMod
from timeit import default_timer as get_time
from decimal import *

api = get_api()

tol = 1e-5


def calc_vested_reward(start_epoch, vesting_start_bal, pubkey, asset_id):
    wallet_name = utils.inverse_trader_lookup(settings.context, pubkey)
    bal = int(accountsMod.get_balances([wallet_name], asset=asset_id, type="Vesting")[0])


def setup_rewards_trader(deposit=1000):
    """
    Setup a trader that will fund the global rewards accounts throughout the rewardsMod
    """
    context = settings.get_context()
    networkMod.stakeholders(
        context,
        force_new=True,
        stakeholder_type=("rewards_trader", 2, 2000000000000000000000),
    )

    if deposit > 0:
        network.ERC20Bridge().erc20_deposits(
            context,
            network.Token(),
            context["rewards_trader"][0][0],
            networkMod.get_eth_accounts()[8],
            deposit,
            True,
            True,
        )
    return context["rewards_trader"][0][0]


def check_for_pk_reward_payment(
    epoch: int,
    party: str,
    asset: str = None,
    reward_type: str = None,
    expected_events: bool = True,
):
    e_filter = f'"epochSeq":"{str(epoch)}'
    p_filter = f'"party":"{party}'
    a_filter = f'"asset":"{asset}' if asset is not None else None
    r_filter = f'"rewardType":"{reward_type}' if reward_type is not None else None
    full_list = [e_filter, p_filter, a_filter, r_filter]
    search_list = [filter for filter in full_list if filter is not None]
    reward_payouts = utils.scan_events(
        busEventTypeDict.get("Rewards")["Name"],
        tmout=time.time() + 5,
        search_list=search_list,
    )
    if expected_events:
        assert len(reward_payouts) > 0, f"{expected_events} but found events"
    else:
        assert len(reward_payouts) == 0, f"{expected_events} but didnt find events"
    return


def sum_by_party_asset_epoch_rewardType(data_in):
    df = pd.DataFrame.from_records(data_in)
    grouped_df = df.groupby(
        ["rewardType", "party", "asset", "market"],
        sort=True,
        dropna=False,
        as_index=False,
    )[
        "amount"
    ].agg("sum")
    filled_df = grouped_df.fillna("!")
    data_out = filled_df.to_dict("records")
    return data_out


def verify_validator_staking_pos_rewards(
    epoch: int,
    transfer_amnt: list = None,
    transfer_asset: str = None,
    trades: list = None,
    markets: list = None,
    global_reward_bal=0,
    maker_fund=0,
    already_scaled=True,
):
    """
    global_reward_bal - if supplied we expect ACCOUNT_TYPE_GLOBAL_REWARD for all network participants (split TM/ersatz)
    trades - allows us to iterate and calc trade level infra payments using normalised node scores
    markets - if provided then we expect proposer rewards to be produced for the market proposer
    transfer_amnt - if supplied we use to calc stakers ACCOUNT_TYPE_FEES_INFRASTRUCTURE

    First, validatorScore is calculated to obtain the relative weight of the validator given stake_val is
    both own and delegated tokens, that is stake_val = allDelegatedTokens + validatorsOwnTokens. Here allDelegatedTokens
    is the count of the tokes delegated to this validator. Note validatorScore also depends on the other
    network parameters, see below where the exact validatorScore function is defined.
    Obtain the performance score as per validator performance specification. Update validatorScore <- validatorScore x performance_score.
    """

    if not already_scaled:
        global_reward_bal = astsMod.scale_to_asset_decimal_places(amount=global_reward_bal, override_asset_precision=18)
    if transfer_amnt is None:
        transfer_amnt = []

    infra_fee = Decimal(networkMod.get_network_param("market.fee.factors.infrastructureFee").network_parameter.value)
    delegators_share = Decimal(networkMod.return_network_param("reward.staking.delegation.delegatorShare"))

    logging.info(f"Verify rewards start...{epoch=} {infra_fee=} {delegators_share=}")

    reward_scores = get_scores(epoch)
    reward_payouts = []  # will hold all calcd payments
    node_details = networkMod.get_node_details()
    # get latest status from rewardscore not rankingscore

    # if the global reward account was updated then that would generte global fees and infra fees for all stakeholders in network
    # included TM and Ersatz so split of rewards are needed to be calculated

    if global_reward_bal > 0 and epoch > 0:
        # Split asset trade value total across node types
        tm_balance, ersatz_balance = calc_reward_split(global_reward_bal)
        split_by_node_type = {
            "tm_balance": tm_balance,
            "ersatz_balance": ersatz_balance,
        }

        validators_rewards = {}
        delegators_rewards = {}
        delegators_total_for_node = {}

        # split validator rewards across nodes by rewardscore normalised_score
        node_details = networkMod.get_node_details()
        for n in node_details:
            pubkey = n["pubKey"]

            # only interested in validators which have a rewardScore
            try:
                # get the node status and score at reward payment
                validator_status = reward_scores[pubkey]["validatorStatus"]
                normalised_score = reward_scores[pubkey]["normalisedScore"]

                if Decimal(normalised_score) > 0:
                    #  The fraction of the total available reward that goes to a node (some of this will be for the validator ,
                    #  some is for their delegators) is then nodeAmount := stakingRewardAmtForEpoch x validatorScore / sumAllValidatorScores
                    #  where sumAllValidatorScores is the sum of all scores achieved by the validators.
                    #  Note that this is subject to min_own_stake criteria being met. (see below).
                    # validatorScore / sumAllValidatorScores = normalisedScore from the reward scores so you can use it directly
                    #  The amount that is for the validator to keep (subject to delay and max payout per participant) is
                    #  valAmt = nodeAmount x (1 - delegatorShare).

                    node_type_balance = tm_balance if "TENDERMINT" in validator_status else ersatz_balance
                    staked_by_operator = int(n["stakedByOperator"])
                    staked_by_delegator = int(n["stakedByDelegates"])

                    # using full normalisescore precision has a problem in that we lose all precision at 15dps
                    # 10 is enough for matching reward payments
                    nodeAmount = node_type_balance * Decimal(normalised_score)
                    delegators_fraction = (
                        delegators_share * staked_by_delegator / (staked_by_delegator + staked_by_operator)
                    )
                    validator_fraction = 1 - delegators_fraction
                    validator_amount = nodeAmount * validator_fraction
                    delegators_amount = nodeAmount * delegators_fraction

                    logging.info(
                        f"Node interim scores={epoch=} {pubkey=} {validator_status=} {normalised_score=} {node_type_balance} {nodeAmount=} {delegators_share=} {validator_fraction=} {validator_amount=} {delegators_fraction=} {delegators_amount=}"
                    )

                    # The amount to be distributed among all the parties that delegated to this validator is
                    # allDelegatorsAmt := nodeAmount x delegatorShare x score_val / total_score.

                    validators_rewards[n["pubKey"]] = validator_amount
                    delegators_rewards[n["pubKey"]] = delegators_amount
                    delegators_total_for_node[n["pubKey"]] = int(n["stakedByDelegates"])
            except KeyError:
                logging.info(f"No rewardScore from epoch data for {pubkey=} no need to calc payouts")

        # build pk list and delegation amounts
        node_pks = [n["pubKey"] for n in node_details]
        epoch_delegations = networkMod.get_api_delegations(epoch_seq=epoch)
        delegators_pks = [d["party"] for d in epoch_delegations["delegations"] if d["party"] not in node_pks]
        delegators_pks = list(set(delegators_pks))
        all_pks = node_pks + delegators_pks

        # build expected reward results
        node_level_reward_payouts = []
        for pk in all_pks:
            if pk in node_pks:
                payout = validators_rewards.get(pk)
                # node level POS rewards (delegations) and infra rewards (delegations)
                logging.info(
                    f"Global Reward/Node Interim calc {pk=} 'ACCOUNT_TYPE_GLOBAL_REWARD' {epoch=} {transfer_asset=} {payout=}"
                )
                if payout is not None:
                    node_level_reward_payouts.append(
                        {
                            "type": "Global Reward/Node",
                            "party": pk,
                            "source": f"{pk=}",
                            "rewardType": "ACCOUNT_TYPE_GLOBAL_REWARD",
                            "epochSeq": str(epoch),
                            "asset": transfer_asset,
                            "amount": payout,
                            "market": "!",
                        }
                    )
                    i_payout = payout * infra_fee
                    logging.info(
                        f"Global Reward/Node Interim calc {pk=} 'ACCOUNT_TYPE_FEES_INFRASTRUCTURE' {epoch=} {transfer_asset=} {i_payout=}"
                    )

                    node_level_reward_payouts.append(
                        {
                            "type": "Global Reward/Node",
                            "party": pk,
                            "source": f"{pk=}",
                            "rewardType": "ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                            "epochSeq": str(epoch),
                            "asset": transfer_asset,
                            "amount": i_payout,
                        }
                    )
            if pk in delegators_pks and delegators_share > 0:
                # get delegation details
                eds = [d for d in epoch_delegations["delegations"] if d["party"] == pk]
                for ed in eds:
                    party = ed["party"]
                    node_id = ed["nodeId"]
                    delegator_i_delegation = int(ed["amount"])
                    node_pk = [n["pubKey"] for n in node_details if n["id"] == node_id][0]
                    nodes_delegators_share = delegators_rewards.get(node_pk)
                    logging.info(
                        f"Global Reward/Delegator interim calc {pk=} 'ACCOUNT_TYPE_GLOBAL_REWARD' {epoch=} {transfer_asset=} {nodes_delegators_share=}"
                    )
                    node_level_reward_payouts.append(
                        {
                            "type": "Global Reward/Delegator",
                            "party": party,
                            "source": f"{pk=}",
                            "rewardType": "ACCOUNT_TYPE_GLOBAL_REWARD",
                            "epochSeq": str(epoch),
                            "asset": transfer_asset,
                            "amount": nodes_delegators_share,
                        }
                    )

        reward_payouts = reward_payouts + node_level_reward_payouts

    # if a reward account was updated via a transfer
    # Vega transfer fee should result in node infra fee payments for stakers
    if len(transfer_amnt) > 0:
        # test may of executed multiple transfers for same market
        # iterate over supplied tranfers amnts and transfer assets

        for idx, trans_amt in enumerate(transfer_amnt):
            trans_asset = transfer_asset[idx]
            if not already_scaled:
                asset_precision = int(astsMod.get_asset_by_id(asset=trans_asset)["details"]["decimals"])
                trans_amt = trans_amt * (10**asset_precision)

            # Split asset trade value total across node types
            tm_balance, ersatz_balance = calc_reward_split(trans_amt)
            split_by_node_type = {
                "tm_balance": tm_balance,
                "ersatz_balance": ersatz_balance,
            }
            logging.info(f"Transfer/Node/Interim calc {split_by_node_type=}")

            # calculate validator infra rewards based on transfer amount
            # refresh node scores again to hopefully get latest normalisedScore
            reward_scores = get_scores(epoch)
            for asset_payout in split_by_node_type:
                payout = Decimal(split_by_node_type[asset_payout])
                if payout > 0:
                    for n in node_details:
                        node_pubkey = n["pubKey"]
                        normalised_score = Decimal(reward_scores[node_pubkey]["normalisedScore"])
                        if normalised_score > 0:
                            infra_reward = payout * infra_fee
                            payment = int(infra_reward * normalised_score)
                            logging.info(
                                f"Transfer/Node/Interim calc {node_pubkey=} 'ACCOUNT_TYPE_FEES_INFRASTRUCTURE' {epoch=} {trans_asset=} {infra_reward=} {normalised_score=} {payment=}"
                            )
                            reward_payouts.append(
                                {
                                    "type": "Transfer/Node",
                                    "party": node_pubkey,
                                    "source": f"{asset_payout=} {node_pubkey=}",
                                    "rewardType": "ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                    "epochSeq": epoch,
                                    "asset": trans_asset,
                                    "amount": payment,
                                    "market": "!",
                                }
                            )

            if markets is not None:
                # Calc transfer amount is equally paid across all markets provided
                number_of_markets = len(markets)
                reward_distribution = int(trans_amt / number_of_markets)
                for marketId in markets:
                    proposer = governMod.GetProposalByID(marketId)["data"]["proposal"]["partyId"]
                    logging.info(
                        f"Transfer/Market/Interim calc 'ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS' {epoch=} {marketId=} {number_of_markets=} {trans_asset=} {trans_amt=} {reward_distribution=}"
                    )
                    reward_payouts.append(
                        {
                            "type": "Transfer/Market",
                            "party": proposer,
                            "source": f"{marketId=}",
                            "rewardType": "ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS",
                            "epochSeq": epoch,
                            "asset": trans_asset,
                            "market": marketId,
                            "amount": reward_distribution,
                        }
                    )

    # if trades were executed then that would generate infra payments for stakeholders
    # but we need transfer into the reward account to fund the payments
    global_trade_epoch = epoch
    if trades is not None:
        # if we funded the reward account then expect maker fees
        # calculate maker fee contribution split for each market and
        # build search criteria ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES

        if maker_fund > 0:
            assert type(trades) == list

            # total maker fees across all trades by market
            total_maker_fee_by_market = {}
            total_maker_fee_by_market_party = {}
            total_maker_fees = 0
            for t in trades:
                m = t["marketId"]
                p = t["buyer"] if int(t["sellerFee"]["makerFee"]) > 0 else t["seller"]
                if m + "/" + p not in total_maker_fee_by_market:
                    total_maker_fee_by_market[m + "/" + p] = 0
                total_maker_fee_by_market[m + "/" + p] += int(t["sellerFee"]["makerFee"])
                total_maker_fee_by_market[m + "/" + p] += int(t["buyerFee"]["makerFee"])
                total_maker_fee_by_market_party[m + "/" + p] = (
                    t["buyer"] if int(t["sellerFee"]["makerFee"]) > 0 else t["seller"]
                )
                total_maker_fees += total_maker_fee_by_market[m + "/" + p]

            for m_p in total_maker_fee_by_market:
                m, p = m_p.split("/")
                contribution = total_maker_fee_by_market[m_p] / (total_maker_fees)
                if contribution > 0:
                    payment = maker_fund * contribution
                    logging.info(
                        f"Transfer/maker_fee/Interim calc 'ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES' {epoch=} {m=} {p=} {transfer_asset=} {transfer_amnt=} {contribution=} {payment=}"
                    )
                    reward_payouts.append(
                        {
                            "type": "Transfer/maker_fee",
                            "source": f"{m=} {p=}",
                            "party": p,
                            "rewardType": "ACCOUNT_TYPE_REWARD_MAKER_RECEIVED_FEES",
                            "epochSeq": epoch,
                            "asset": transfer_asset,
                            "market": m,
                            "amount": payment,
                        }
                    )

        # Calculate trade level infra fees rewards for stakers
        # Calculate the infra fee based on trade value rather than taking the trade infra fee field
        trade_level_reward_payouts = []
        reward_scores = get_scores(epoch)
        for t in trades:
            m = t["marketId"]
            infrastructure_fee = int(t["buyerFee"]["infrastructureFee"]) + int(t["sellerFee"]["infrastructureFee"])
            if infrastructure_fee > 0:
                trade_asset = marketsTrading.get_product(m)["settlementAsset"]
                for n in node_details:
                    node_pubkey = n["pubKey"]
                    try:
                        validator_status = reward_scores[node_pubkey]["validatorStatus"]
                        normalised_score = reward_scores[node_pubkey]["normalisedScore"]

                        if Decimal(normalised_score) > 0:
                            tm_balance, ersatz_balance = calc_reward_split(infrastructure_fee)
                            node_type_infra_payment = tm_balance if "TENDERMINT" in validator_status else ersatz_balance
                            payment = int(node_type_infra_payment) * Decimal(normalised_score)
                            trade_id = t["id"]
                            logging.info(
                                f"Trade/Node/Interim calc {node_pubkey=} 'ACCOUNT_TYPE_FEES_INFRASTRUCTURE' {epoch=} {trade_asset=} {infrastructure_fee=} {payment=} {validator_status=} {node_type_infra_payment=} {normalised_score=}"
                            )
                            trade_level_reward_payouts.append(
                                {
                                    "type": "Trade/Node",
                                    "source": f"{trade_id=} {node_pubkey=}",
                                    "party": node_pubkey,
                                    "rewardType": "ACCOUNT_TYPE_FEES_INFRASTRUCTURE",
                                    "epochSeq": epoch,
                                    "asset": trade_asset,
                                    "market": "!",
                                    "amount": payment,
                                }
                            )
                    except KeyError:
                        continue

        if len(trade_level_reward_payouts) > 0:
            reward_payouts = reward_payouts + trade_level_reward_payouts

    reward_payouts = sum_by_party_asset_epoch_rewardType(data_in=reward_payouts)

    # now grab all events for epoch under test (for all pubkeys)
    e_filter = f'"epochSeq":"{str(epoch)}'
    reward_payouts_events = utils.scan_events(
        busEventTypeDict.get("Rewards")["Name"],
        tmout=time.time() + 5,
        epoch_seq=e_filter,
    )
    verify_reward_payment(epoch, reward_payouts, reward_payouts_events)


def verify_reward_payment(reward_epoch, reward_payouts, reward_payouts_events):
    mismatch = False
    found_calculated = 0
    for nr in reward_payouts:
        rewarded_party = nr["party"]
        rewarded_type = nr["rewardType"]
        rewarded_amount = nr["amount"]
        rewarded_asset = nr["asset"]
        rewarded_market = nr["market"] if "market" in nr else "!"
        matched_event = False

        logging.info(f"Checking calcd event {nr}")
        for rew_ev in reward_payouts_events:
            json_event = json.loads(rew_ev)["rewardPayout"]
            reward_epoch_event = int(json_event["epochSeq"])
            if reward_epoch_event != reward_epoch:
                continue

            rewarded_party_event = json_event["party"]
            if rewarded_party_event != rewarded_party:
                continue

            rewarded_type_event = json_event["rewardType"]
            if rewarded_type_event != rewarded_type:
                continue

            rewarded_asset_event = json_event["asset"]
            if rewarded_asset_event != rewarded_asset:
                continue

            if "market" in json_event:
                rewarded_market_event = json_event["market"]
                if rewarded_market_event != rewarded_market:
                    continue
            else:
                if rewarded_market is not None:
                    continue

            rewarded_amount_event = json_event["amount"]
            if not math.isclose(Decimal(rewarded_amount_event), Decimal(rewarded_amount), rel_tol=tol):
                logging.info(
                    f"Only reward diff was amount {Decimal(rewarded_amount)} <> {Decimal(rewarded_amount_event)}"
                )
                continue
            matched_event = True
            logging.info(f"***Reward reconciled {nr}")
            break
        if not matched_event:
            logging.info(f"***Reward failed to reconcile {nr}")
            logging.info(f"Couldnt find {nr} with event {reward_payouts_events}")
        else:
            found_calculated += 1

    if found_calculated != len(reward_payouts):
        logging.info(f"{found_calculated=} <> {len(reward_payouts)=} mismatch")
        logging.info(f"Dumping rewards found {reward_epoch=}")
        for event in reward_payouts_events:
            logging.info(event)
        mismatch = True
    assert not mismatch
    return


def get_global_balance(hash):
    account_balance = utils.scan_events(
        busEventTypeDict.get("Transfer")["Name"],
        tmout=time.time() + 5,
        tx_hash=hash,
        rows_reqd=1,
    )
    assert len(account_balance) > 0
    return int(json.loads(account_balance[0]).get("transfer", 0).get("amount"))


def calc_reward_split(reward_pool) -> tuple:
    """
    The reward pool is split into two parts, proportional to the total own+delegated stake the primary- and ersatz validators have. Thus, if s_t =
    network.ersatzvalidators.reward.factor x s_e + s_p is the total amount of own+delegated stake to both sets (with ersatz scaling taken into account),
    s_p the total stake delegated to the primary / Tendermint validators and s_e x network.ersatzvalidators.reward.factor the total stake delegated to
    the ersatz validators (scaled appropriately), then the primary / Tendermint pool has a fraction of s_p/s_t of the total reward, while the ersatz
    pool has network.ersatzvalidators.reward.factor x s_e / s_t (both rounded down appropriately).

    The following formulas then apply to both primary and ersatz validators, where 'total available reward' and 'total delegation', total_stake and
    'number_of_validators' or s_total refer to the corresponding reward pool and the total own+delegated corresponding
    set of validators (i.e., s_p or s_e, respectively).
    """
    node_details = networkMod.get_node_details()
    ersatz_rewardFactor = Decimal(
        networkMod.get_network_param("network.validators.ersatz.rewardFactor").network_parameter.value
    )
    total_delegation_tm = sum(
        [
            int(n["stakedTotal"]) if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_TENDERMINT" else 0
            for n in node_details
        ]
    )
    total_delegation_ersatz = sum(
        [
            int(n["stakedTotal"]) if n["rankingScore"]["status"] == "VALIDATOR_NODE_STATUS_ERSATZ" else 0
            for n in node_details
        ]
    )
    if total_delegation_tm > 0:
        tm_balance_share = total_delegation_tm / (total_delegation_tm + total_delegation_ersatz * ersatz_rewardFactor)
        tm_balance = reward_pool * tm_balance_share
        ersatz_balance_share = 1 - tm_balance_share
        ersatz_balance = reward_pool * ersatz_balance_share
        logging.info(
            f"Calculate reward balance split {reward_pool=} {ersatz_rewardFactor=} {total_delegation_tm=} {total_delegation_ersatz=} {tm_balance_share=} {ersatz_balance_share=} {tm_balance=} {ersatz_balance=}"
        )
    else:
        tm_balance_share = 0
        ersatz_balance = 0
    return tm_balance, ersatz_balance


def verify_market_activity_rewards(
    party_id,
    reward_type,
    reward_bal=0,
    asset_id=None,
    market_id=None,
    expected_events=True,
    max_wait=5,
    return_payout=False,
    already_scaled=True,
    epoch=None,
    orders=None,
):
    """
    Search reward events and filter for specific epoch/party/asset/type.
    amount and percentage_reward, if supplied are asserted against results
    """

    # if trades id list is supplied then we can directly access all the passive parties to find the rewards
    if orders is None:
        orders = []

    if epoch is None:
        epoch = networkMod.get_api_epoch_data()["seq"]

    if len(orders) > 0:
        # get all fees for payment and calc proportional payments for each based proportional contribution to market reward total
        trades = marketsTrading.get_trade_for_orders(orders)

        # Total market maker fees
        market_total_maker = defaultdict(int)
        for t in trades:
            market_total_maker[t["marketId"]] += (
                int(t["buyerFee"]["makerFee"]) if t["aggressor"] == "SIDE_BUY" else int(t["sellerFee"]["makerFee"])
            )

        # sum all market maker fees for all markets
        sum_all_market_fees = sum([v for v in market_total_maker.values()])

        # calc market contribution to the sum of all market maker fees
        market_contribution = defaultdict(int)
        for m in market_total_maker:
            market_contribution[m] = market_total_maker[m] / sum_all_market_fees

        # calc reward payout split by market
        reward_split_by_market = defaultdict(int)
        for m in market_contribution:
            reward_split_by_market[m] = reward_bal * market_contribution[m]

        # calc party contribution to the reward_split_by_market
        reward_check_profile = ()
        reward_set_to_assert = []
        for t in trades:
            m = t["marketId"]
            a = t["aggressor"]

            # determine fee and party receiving reward
            if a == "SIDE_BUY":
                o = t["sellOrder"]
                mf = int(t["buyerFee"]["makerFee"])
            else:
                o = t["buyOrder"]
                mf = int(t["sellerFee"]["makerFee"])

            r = int((mf / market_total_maker[m]) * reward_split_by_market[m])

            fee_receiver_party = ordersMod.get_order_by_id(orderId=o, assert_response=False)["partyId"]
            assert_params = {
                "party_id": fee_receiver_party,
                "epoch": epoch,
                "asset_id": asset_id,
                "reward_type": reward_type,
                "amount": r,
                "market_id": m,
                "max_wait": max_wait,
                "expected_events": expected_events,
            }
            reward_set_to_assert.append(assert_params)

        results = utils.submit_to_pool(settings.get_context(), assert_party_rewards, reward_set_to_assert)
        return

    if market_id is not None:
        # ACCOUNT_TYPE_REWARD_MARKET_PROPOSERS rewards
        assert_party_rewards(
            settings.get_context(),
            None,
            epoch,
            asset_id,
            reward_type,
            reward_bal,
            market_id,
        )


def assert_party_rewards(
    context,
    party_id,
    epoch,
    asset_id,
    reward_type,
    amount,
    market_id,
    max_wait,
    expected_events,
):
    if party_id is not None:
        search_list = [
            f'"party":"{party_id}',
            f'"epochSeq":"{str(epoch)}',
            f'"asset":"{asset_id}',
            f'"rewardType":"{reward_type}',
            f'"amount":"{amount}',
        ]
    else:
        search_list = [
            f'"market":"{market_id}',
            f'"epochSeq":"{str(epoch)}',
            f'"asset":"{asset_id}',
            f'"rewardType":"{reward_type}',
            f'"amount":"{amount}',
        ]
    reward_payouts = utils.scan_events(
        busEventTypeDict.get("Rewards")["Name"],
        tmout=time.time() + max_wait,
        search_list=search_list,
        rows_reqd=1,
    )
    # Assert the data
    logging.info(f"{len(reward_payouts)} reward events found for {search_list=}")
    if not expected_events:
        assert reward_payouts == [], f"Expected no events BUT received {reward_payouts}"
    else:
        assert len(reward_payouts) > 0, f"Expected at least 1 reward event for {search_list=}"
    logging.info(f"{reward_type} reward verified {search_list}")


def fund_global_reward_account(context, token_amount=None, asset_id=None, from_account=None, timeout=10):
    # Fund the global rewards account, use supplied asset and from_account if supplied
    if asset_id is None:
        treasury_asset_id = networkMod.return_VEGA_asset_details()[1]
    else:
        treasury_asset_id = asset_id

    if from_account is None:
        transfer_from_account = context["rewards_trader"][0][0]
    else:
        transfer_from_account = from_account

    transfer_to_account = GLOBAL_REWARDS_ACCOUNT_NUMBER
    wanted_amount = astsMod.scale_to_asset_decimal_places(asset=treasury_asset_id, amount=token_amount)

    # sometimes a tiny crumb of vega can be left in the rewards account from the previous epoch so we adjust
    # the transfer amount to account because most down stream asserts expect exactly total_amount was added to
    # account
    current_balance = get_api_asset_reward_pool(asset_id=treasury_asset_id)
    transfer_amount = wanted_amount - current_balance
    logging.info(f"Transferring {transfer_amount} into global account, current balance is {current_balance}")
    assert (
        transfer_amount >= 0
    ), f"cannot set global reward account to {wanted_amount}, as current balance is {current_balance} "

    # sometimes transfer_amount is 0 when current_balance == wanted_amount, no need to transfer
    balance = current_balance
    if transfer_amount > 0:
        # All set - perform the transfer
        transfers = Transfers(
            transfer_submitter=transfer_from_account,
            transfer_to_account=transfer_to_account,
            transfer_asset=treasury_asset_id,
            transfer_to_account_type="Reward",
            transfer_amount=str(transfer_amount),
        )

        transfer_response = transfers.transfer_oneoff()
        assert "txHash" in transfer_response

        # Check for Balances after Transfer
        now = time.time()
        while now + timeout > time.time():
            balance = get_api_asset_reward_pool(asset_id=treasury_asset_id)
            if balance >= wanted_amount:
                break
            time.sleep(0.2)

        if not abs(balance - wanted_amount) < 5:
            tx_error = utils.find_failed_transaction_by_hash(transfers.txHash)
            assert (
                False
            ), f"Balance mismatch in transfer to account - expected {wanted_amount} found {balance}, tx-error: {tx_error}"

    context["global_reward_account"] = balance
    logging.info(f"Global reward balance {balance}")

    return balance  # this is the current balance and will be used for calculated reward payments


def get_api_rewards(partyId=None, asset_id=None):
    asset_id = networkMod.return_VEGA_asset_id() if asset_id is None else asset_id
    try:
        request = api.trd_v2.ListRewardsRequest(party_id=partyId, asset_id=asset_id)
        response = api.grpc_stub_trd_data_v2.ListRewards(request)
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        else:
            return {}
    except Exception as e:
        raise e
    assert response is not None
    rewards = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.rewards.edges]
    return {"rewards": rewards}


def get_api_asset_treasury_account_balance(account_type, asset_id=None, expected_value=None, wait=10) -> int:
    """Returns reward account balance for specified asset.
    If asset not specified, returns the balance for ERC20 Vega governance asset"""
    assert account_type in {"Reward", "Global_Insurance", "Network_Treasury"}
    now = time.time()
    while time.time() <= now + wait:
        if asset_id is None:
            # Assume caller wants the Vega reward pool if unspecified
            asset_id = networkMod.return_VEGA_asset_details()[1]
        accounts = accountsMod.list_accounts(asset_id=asset_id, account_type=account_type)
        assert len(accounts) == 1
        reward_balance = accounts[0].balance
        logging.info(f"Asset Id: {asset_id=} account: {accounts=} balance: {reward_balance=}")
        if expected_value is None or expected_value == int(reward_balance):
            logging.info(f"return: {reward_balance}")
            return int(reward_balance)
        else:
            time.sleep(0.2)
            continue
    raise AssertionError(f"Did not find expected value for balance: {expected_value} instead found {reward_balance}")


def get_api_asset_reward_pool(asset_id=None, expected_value=None, wait=10) -> int:
    """
    Returns global reward account balance for specified asset.
    """
    return get_api_asset_treasury_account_balance("Reward", asset_id=asset_id, expected_value=expected_value, wait=wait)


def get_api_asset_global_insurance_pool(asset_id=None, expected_value=None, wait=10) -> int:
    """
    Return the global insurance account balance for specified asset.
    """
    return get_api_asset_treasury_account_balance(
        "Global_Insurance", asset_id=asset_id, expected_value=expected_value, wait=wait
    )


def get_api_asset_network_treasury(asset_id=None, expected_value=None, wait=10) -> int:
    """
    Return the network treasury account balance for specified asset.
    """
    return get_api_asset_treasury_account_balance(
        "Network_Treasury", asset_id=asset_id, expected_value=expected_value, wait=wait
    )


def wait_for_asset_reward_account(asset) -> int:
    now = time.time()
    while time.time() <= now + 10:
        accounts = accountsMod.list_accounts(asset_id=asset, account_type="Reward")
        if len(accounts) == 0:
            time.sleep(0.2)
        else:
            return True
    raise AssertionError(f"Did not find expected asset reward account: {asset}")


def get_rewards(party, asset=None):
    try:
        logging.debug(f"API request GetRewardDetails {party}")
        request = api.trd_v2.ListRewardsRequest(party_id=party)
        if asset:
            request.asset_id = asset
        response = api.grpc_stub_trd_data_v2.ListRewards(request)
    except grpc.RpcError as rpc_error:
        if rpc_error.code() == grpc.StatusCode.UNKNOWN:
            logging.info(rpc_error.args[0].details)
            return {}
        else:
            logging.info(f"grpc error reading GetRewardDetails {party}. Error {rpc_error}")
            sys.exit(1)
    rewards = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.rewards.edges]
    return rewards


def setup_reward_pool(context, wait_for_balance=False):
    """Puts tokens in the global reward pool. Optionally waits for the balance to appear."""
    pool_start = get_time()
    epoch_data = networkMod.getEpochData()
    reward_epoch_expiry_time = Decimal(epoch_data.epoch.timestamps.expiry_time) / 1000000000
    logging.info(f"Current epoch expires at: {reward_epoch_expiry_time}. Current time is {time.time()}")
    assert not (
        wait_for_balance and (reward_epoch_expiry_time - int(time.time()) < 30)
    ), "Probably not safe to call this function when epoch end is so close."
    logging.info("Deposit rewards pool- start")
    vega_pool = "0" * 64
    tokens = 100
    networkMod.deposit_vega_in_pubkey(vega_pool, tokens=tokens, wait_for_balance=False)
    logging.info("Deposit rewards pool- end %s secs" % (get_time() - pool_start))
    if wait_for_balance:
        timeout = 60
        c = 0
        start = time.time()
        balance = int(get_api_asset_reward_pool())
        expected_balance = tokens * 10**18
        while (time.time() - start < timeout) and balance != expected_balance:
            time.sleep(0.2)
            balance = int(get_api_asset_reward_pool())
            c += 1
            if c % 5 == 0:
                logging.info(f"Global reward balance is: {balance}")
        assert balance == expected_balance


def get_validator_scores():
    """
    New Logic for calculate validator score
    Refer Specs for more details - https://github.com/vegaprotocol/specs-internal/blob/master/protocol/0061-simple-POS-rewards-SweetWater.md
    """
    min_number_of_validators = int(networkMod.return_network_param("reward.staking.delegation.minValidators"))
    competition_level = Decimal(networkMod.return_network_param("reward.staking.delegation.competitionLevel"))
    optimal_stake_multiplier = Decimal(
        networkMod.return_network_param("reward.staking.delegation.optimalStakeMultiplier")
    )
    node_details = networkMod.get_node_details()
    number_of_nodes = len(node_details)
    valScore = {}
    totalStake = 0
    totalStake += [int(n["stakedTotal"]) for n in node_details]

    for n in node_details:
        n_id = n["id"]
        if int(n["stakedTotal"]) == 0:
            valScore[n_id] = 0
        else:
            a = max(min_number_of_validators, (number_of_nodes / competition_level))
            logging.debug(f"Value of a is {a}")
            optStake = totalStake / a
            penaltyFlatAmt = max(0.0, int(n["stakedTotal"]) - optStake)
            penaltyDownAmt = max(0.0, int(n["stakedTotal"]) - optimal_stake_multiplier * optStake)
            valScore[n_id] = (int(n["stakedTotal"]) - penaltyFlatAmt - penaltyDownAmt) / totalStake
            valScore[n_id] = min(1.0, max(0.0, valScore[n_id]))
        logging.info(f"Validator score {n_id} is {valScore[n_id]}")
    return valScore


def get_scores(epoch_seq):
    """
    Return rewardScores from epochData for all validators
    Sometimes rewardScore is not available for a few seconds although it seems reward payments
    are still made so we need allow for this and wait until all scores are available
    """
    cur_epoch = networkMod.getEpochData().epoch.seq
    logging.info(f"Get reward scores {cur_epoch=} target={epoch_seq=}")
    assert cur_epoch > epoch_seq, f"rewardScores only available for historic epochs"
    retry_secs = 30
    c = 0
    now = time.time()
    while now + retry_secs >= time.time():
        try:
            reward_scores = {}
            epoch_details = networkMod.getEpochData(id=epoch_seq, return_json=True)
            for validator in epoch_details["epoch"]["validators"]:
                # only interested if we API returns normalisedScore
                normalisedScore = validator["rewardScore"]["normalisedScore"]
                reward_scores[validator["pubKey"]] = validator["rewardScore"]
            logging.info(f"Validator reward scores for {epoch_seq=} {reward_scores=}")
            return reward_scores
        except KeyError:
            c += 1
            if c % 5 == 0:
                logging.info(f"Missing normalisedScore {validator}")
            time.sleep(0.5)
            continue
    # reached here? we always fails to get scores so abort run
    raise AssertionError(f"Unable to access all rewardScores from epoch data {epoch_seq=}?")


def get_reward_amount_party_epoch(epoch, party):
    node_details = networkMod.get_node_details()
    for n in node_details:
        waiting_for_epoch = True
        party_pubKey = n["pubKey"]
        if party_pubKey == party:
            while waiting_for_epoch:
                try:
                    logging.debug(f"API request GetRewardDetails {party}")
                    reward_req = trd_v2.ListRewardsRequest(party_id=party)
                    response = api.grpc_stub_trd_data_v2.ListRewards(reward_req)
                except grpc.RpcError as rpc_error:
                    if rpc_error.code() == grpc.StatusCode.UNKNOWN:
                        logging.info(rpc_error.args[0].details)
                        time.sleep(1)
                        continue
                    else:
                        logging.info(f"grpc error reading GetRewardDetails {reward_req}")
                        return False
                rd = [MessageToDict(edge.node, including_default_value_fields=True) for edge in response.rewards.edges]
                logging.debug(f"Processing GetRewardDetailsResponse to find {epoch}")
                found_epoch_object = False
                for core_reward_details in rd:
                    if int(core_reward_details["epoch"]) == int(epoch):
                        found_epoch_object = True
                        logging.debug(f"Found GetRewardDetailsResponse containing {party} reward details for {epoch}")
                        waiting_for_epoch = False
                        reward_amount = int(core_reward_details["amount"])
                        logging.info(f"***Core rewards for Epoch {epoch} pk={party} amount {reward_amount} ")
                        return reward_amount
                        break
                if not found_epoch_object:
                    logging.info(f"Cant find {int(epoch)} in GetRewardDetails response {rd}")
                    return -1


def assert_reward_received(party_id, epoch_seq, expected_amount=None):
    """
    Checks that the given party has received a reward for the given epoch through the data-node
    """
    logging.info(f"checking if {party_id} received a reward in epoch {epoch_seq}")
    rewards = get_api_rewards(partyId=party_id)["rewards"]

    rewards_in_epoch = [
        r for r in rewards if int(r.get("epoch")) == epoch_seq and r["rewardType"] == "ACCOUNT_TYPE_GLOBAL_REWARD"
    ]
    assert (
        len(rewards_in_epoch) == 1
    ), f"only expected one reward in epoch {epoch_seq} for {party_id}, got {len(rewards_in_epoch)}"

    reward = rewards_in_epoch[0].get("amount")
    if expected_amount is not None:
        assert int(reward) == int(expected_amount), f"expected reward of {expected_amount} got {reward}"

    return int(reward)


def check_reward_payouts_from_events(
    event_type=None,
    max_wait=5,
    party_id=None,
    epoch_seq=None,
    reward_type=None,
    market_id=None,
    amount=None,
    asset_id=None,
    percentage_reward=None,
    expected_events=None,
    return_events=False,
):
    search_list = [
        f'"party":"{party_id}',
        f'"epochSeq":"{str(epoch_seq)}',
        f'"asset":"{asset_id}',
        f'"rewardType":"{reward_type}',
    ]

    reward_payouts = utils.scan_events(
        busEventTypeDict.get(event_type)["Name"],
        tmout=time.time() + max_wait,
        search_list=search_list,
    )

    events = []
    # Assert the data
    if expected_events == 0:
        assert reward_payouts == [], f"Expected no events BUT received {reward_payouts}"
    else:
        assert len(reward_payouts) > 0, f"Expected at least 1 event BUT received NONE {reward_payouts}"
        for reward_payout in reward_payouts:
            logging.info(f"Reward Payout is {reward_payout}")
            reward_payout = json.loads(reward_payout)
            assert reward_payout["rewardPayout"]["party"] == party_id
            assert reward_payout["rewardPayout"]["asset"] == asset_id
            assert reward_payout["rewardPayout"]["epochSeq"] == str(epoch_seq)
            assert reward_payout["rewardPayout"]["rewardType"] == reward_type
            if amount is not None:
                assert reward_payout["rewardPayout"]["amount"] == str(
                    amount
                ), f"unexpected payout for {party_id} {amount} != {reward_payout['rewardPayout']['amount']}"
            if percentage_reward is not None:
                assert reward_payout["rewardPayout"]["percentOfTotalReward"] == str(percentage_reward)
            events.append(reward_payout)

        if return_events:
            return events


def check_reward_payouts_from_events_no_epoch(
    event_type=None,
    max_wait=15,
    party_id=None,
    amount=None,
    reward_type=None,
    market_id=None,
    asset_id=None,
    percentage_reward=None,
    expected_events=None,
):
    if amount is None and asset_id is None:
        search_list = [party_id]
    else:
        search_list = [party_id, amount, asset_id, reward_type, market_id]
    reward_payouts = utils.scan_events(
        busEventTypeDict.get(event_type)["Name"],
        tmout=time.time() + max_wait,
        search_list=search_list,
    )
    # Assert the data
    if expected_events == 0:
        assert reward_payouts == [], f"Expected no events BUT received {reward_payouts}"
    else:
        for reward_payout in reward_payouts:
            logging.info(f"Reward Payout is {reward_payout}")
            reward_payout = json.loads(reward_payout)
            assert reward_payout["rewardPayout"]["party"] == party_id
            assert reward_payout["rewardPayout"]["asset"] == asset_id
            assert reward_payout["rewardPayout"]["amount"] == amount
            assert reward_payout["rewardPayout"]["percentOfTotalReward"] == percentage_reward


def setup_treasury_data(asset_name="gov_transfer_asset", trader_type="treasury", count=1):
    destination_accounts = []
    assets = []
    base = asset_name
    source_trader = trader_type + "_source"
    dest_trader = trader_type + "_dest"
    for tr in range(count):
        suffix = f"_{tr}"
        assets.append(astsMod.create_asset(settings.context, asset_name=base + suffix))
        trader = marketsTrading.traders(
            settings.context,
            trader_type=source_trader + suffix,
            asset_to_deposit=base + suffix,
            new_trader_set=True,
            deposit=True,
            deposit_amount=100_000,
        )[0]
        fund_global_reward_account(
            context=settings.context,
            token_amount=100,
            asset_id=settings.context[base + suffix],
            from_account=trader,
        )

        destination_trader = marketsTrading.traders(
            settings.context,
            deposit=True,
            update_balance=True,
            asset_to_deposit=base + suffix,
            deposit_amount=0.00001,
            trader_type=dest_trader + suffix,
        )[0]
        destination_accounts.append(destination_trader)

    return destination_accounts, assets
