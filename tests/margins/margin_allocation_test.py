import json
import logging
import time

import pytest
from google.protobuf.json_format import MessageToJson, MessageToDict
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.govMod.governMod import Market
from modules.marketTrad import marketsTrading
from modules.networkMod import networkMod
from modules.networkMod.networkMod import get_network_param
from modules.orderMod import ordersMod
from modules.orderMod.ordersMod import limit_order_submit
from modules.utils import utils
from modules.utils.utils import wait_for_epoch
from modules.walletMod import walletsMod
from settings import *
from tests import conftest
from data_node.api.v2 import trading_data_pb2 as trd_v2
from modules.apiMod.apiMod import API

api = API()

"""
 If an order is partially filled and if this leads to a reduced position and reduced riskiest long / short then the margin requirements are seen to be reduced and if margin balance is above release level then the excess amount is transferred to the general account. (0011-MARA-006)

Margin is correctly calculated for all order types in auction mode:
Limit GTT (0011-MARA-013)
Limit GTC (0011-MARA-014)
Limit GFA (0011-MARA-015)
Pegged GTT (parked in auction *) (0011-MARA-016)
Pegged GTC (parked in auction * ) (0011-MARA-017)
"""


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GFN', None),
    ('GTT', 300)
])
def test_margin_changes_in_continuous_trading_for_limit_orders_activity(context,
                                                                        proposer,
                                                                        tif,
                                                                        duration
                                                                        ):
    """
    0011-MARA-005
    If an order is partially filled then the margin is requirements are recalculated reflecting the reduced order size
    and new position size.
    Margin is correctly calculated for all order types in continuous trading:
    Limit GTT (0011-MARA-007)
    Limit GTC (0011-MARA-008)
    Limit GFN (0011-MARA-009)
    """
    asset = context['AssetID']

    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market)

    traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    tr1, tr2, tr3, tr4 = traders
    start_margin_balances = accountsMod.get_balances(traders, type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market)
    assert start_margin_balances == [0, 0, 0, 0], f"Start margin balances are: {start_margin_balances}"
    logging.info(f'Margin balance for trader1 before any order is placed: {start_margin_balances[0]}')

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1000,
                                                           price=960,
                                                           side="Buy",
                                                           trader=tr1,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    balance_after_order = accountsMod.wait_for_balance_not(start_margin_balances[0], trader=tr1,
                                                           type="ACCOUNT_TYPE_MARGIN",
                                                           asset=asset, market=market, wait=10)
    logging.info(f'Margin balance for trader1 after one order is placed {balance_after_order}')
    # partially fill an order from trader1 to see margin balance going up
    ord_ref_sell, ord_id_sell = ordersMod.limit_order_submit(context,
                                                             market=market,
                                                             size=500,
                                                             # this will fill only half the order from trader 1
                                                             price=960,
                                                             side="Sell",
                                                             trader=tr2,
                                                             tforce=tif,
                                                             expireInSecs=duration
                                                             )
    ordersMod.WaitOrderFilled(ord_ref_sell)
    margin_balance_after_trade = accountsMod.wait_for_balance_not(balance_after_order, trader=tr1,
                                                                  type="ACCOUNT_TYPE_MARGIN",
                                                                  asset=asset, market=market, wait=10)
    logging.info(f'Margin balance for trader1 after partial trade {margin_balance_after_trade}')

    assert margin_balance_after_trade > start_margin_balances[0]
    assert margin_balance_after_trade < balance_after_order

    # trade again, with other traders, at a lower price, to see margin of trader1 going lower
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=10,
                                                           price=930,
                                                           side="Buy",
                                                           trader=tr3,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=10,
                                                           price=930,
                                                           side="Sell",
                                                           trader=tr4,
                                                           tforce=tif,
                                                           expireInSecs=duration
                                                           )
    margin_balance_after_second_trade = accountsMod.wait_for_balance_not(margin_balance_after_trade, trader=tr1,
                                                                         type="ACCOUNT_TYPE_MARGIN",
                                                                         asset=asset, market=market)
    logging.info(
        f'Margin balance for trader1 after other trade with different traders {margin_balance_after_second_trade}')

    assert margin_balance_after_second_trade < margin_balance_after_trade


@pytest.mark.full
@pytest.mark.mara
@pytest.mark.parametrize('tif, duration', [
    ('GTC', None),
    ('GFN', None),  # todo https://github.com/vegaprotocol/vega/issues/6679
    ('GTT', 300),
])
def test_margin_changes_in_continuous_trading_for_pegged_orders_activity(context,
                                                                         proposer,
                                                                         tif,
                                                                         duration
                                                                         ):
    """
    Margin is correctly calculated for all order types in continuous trading:
    Pegged GTT (0011-MARA-010)
    Pegged GTC (0011-MARA-011)
    Pegged GFN (0011-MARA-012)
    """

    asset = context['AssetID']

    market_setup = governMod.Market(context, proposer)
    market_setup.propose(proposer)
    market = market_setup.id
    ordersMod.reset_market(context, market)

    traders = marketsTrading.traders(context, count=4, new_trader_set=True)
    tr1, tr2, tr3, tr4 = traders
    start_margin_balance = accountsMod.get_balances(traders, type="ACCOUNT_TYPE_MARGIN", asset=asset, market=market)[0]
    assert start_margin_balance == 0, f"Start margin balances are: {start_margin_balance}"

    # place a pegged order and record margin
    peg_ref, peg_id = ordersMod.pegged_order_submit(context,
                                                    market=market,
                                                    size=1000,
                                                    side="Buy",
                                                    trader=tr1,
                                                    pegRef="bestBidPrice",
                                                    pegOffset=0,
                                                    tforce=tif,
                                                    expireInSecs=duration,
                                                    confirm_order=True,
                                                    confirm_status="Active"
                                                    )

    margin_balance_tr1_after_order = accountsMod.wait_for_balance_not(start_margin_balance, trader=tr1,
                                                                      type="ACCOUNT_TYPE_MARGIN",
                                                                      asset=asset, market=market, wait=10)
    logging.info(f'Margin after pegged order is placed {margin_balance_tr1_after_order}')

    ordersMod.amend_order(context, market, tr1, peg_id, sizeDelta=-999)

    margin_balance_tr1_after_amendment = accountsMod.wait_for_balance_not(margin_balance_tr1_after_order, trader=tr1,
                                                                          type="ACCOUNT_TYPE_MARGIN",
                                                                          asset=asset, market=market, wait=10)
    logging.info(f'Margin after pegged order is amended {margin_balance_tr1_after_amendment}')


def test_margin_calculator(context, market, traders):
    from modules.utils.margin_calculator import MarginCalculator

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=1000,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce='GTC'
                                                           )
    ord_ref_buy2, ord_id_buy2 = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=1000,
                                                           side="Sell",
                                                           trader=traders[1],
                                                           tforce='GTC')
    ordersMod.WaitOrderFilled(ord_ref_buy2)

    ord_ref_buy, ord_id_buy = ordersMod.limit_order_submit(context,
                                                           market=market,
                                                           size=1,
                                                           price=1000,
                                                           side="Buy",
                                                           trader=traders[0],
                                                           tforce='GTC'
                                                           )
    ord_ref_buy4, ord_id_buy2 = ordersMod.limit_order_submit(context,
                                                             market=market,
                                                             size=1,
                                                             price=1000,
                                                             side="Sell",
                                                             trader=traders[2],
                                                             tforce='GTC')
    ordersMod.WaitOrderFilled(ord_ref_buy4)

    trader_pubkey = context["pubkeys"][traders[0]]
    margin_calc = MarginCalculator(market, trader_pubkey)

    logging.info(f'RISKFACTORS: {marketsTrading.get_risk_factors(market)}')
    logging.info(f'RISKIEST POSITIONS: {margin_calc.get_riskiest_long_and_short_positions()}')
    logging.info(f'POSITIONS\n{marketsTrading.get_party_market_position(trader_pubkey, market)}')

    logging.info(f'{margin_calc.market_details=}')
    logging.info(f'{margin_calc.market_data=}')
    logging.info(f'{margin_calc.market_depth=}')
    logging.info(f'{margin_calc.scaling_factors=}')

    logging.info(f'{margin_calc.maintenance_margin=}')
    logging.info(f'{margin_calc.market_observable_price=}')
    logging.info(f'{margin_calc.collateral_search_level=}')
    logging.info(f'{margin_calc.collateral_release_level=}')
    logging.info(f'{margin_calc.initial_level=}')

    api_margin_levels = marketsTrading.get_margin_levels(market, trader_pubkey)
    levels = api_margin_levels["marginLevels"]["edges"][0]["node"]
    logging.info(f'MARGIN LEVELS FORM API:{levels}')

    # validate that our calculator works
    assert int(levels["maintenanceMargin"]) == margin_calc.maintenance_margin, 'you failed miserably'
    assert int(levels["collateralReleaseLevel"]) == margin_calc.collateral_release_level
    assert int(levels["initialMargin"]) == margin_calc.initial_level
    assert int(levels["searchLevel"]) == margin_calc.collateral_search_level


def test_jiajia_example(context, proposer):
    trader_buy_1, trader_buy_2, trader_sell_1, trader_sell_2 = marketsTrading.traders(context, count=4, new_trader_set=True)
    logging.info(f'NETWORK PARAMS: {networkMod.GetNetworkParams()}')
    # governMod.param_change(context,
    #                        proposer,
    #                        keyChange="market.margin.scalingFactors",
    #                        valChange='{"search_level": 1.5, "initial_margin": 1.7, '
    #                                  '"collateral_release": 2}',
    #                        )
    governMod.param_change(context, keyChange="market.margin.scalingFactors", valChange="{\"search_level\": 1.1, \"initial_margin\": 1.2, \"collateral_release\": 1.3}")
    market = governMod.market(context, create_new=True, continuous=False, reset=True)



    logging.info(f'MARKETDETAILS: {marketsTrading.get_market(market)}')
    logging.info(f'MARKETDEPTH: {marketsTrading.get_market_depth(market)}')

    order_profile_dict = [
        {"market": market, 'size': 1, 'price': 120, 'side': 'Buy', 'trader': trader_buy_2, 'tforce': 'GTC'},
        {"market": market, 'size': 4, 'price': 110, 'side': 'Buy', 'trader': trader_buy_2, 'tforce': 'GTC'},
        {"market": market, 'size': 7, 'price': 108, 'side': 'Buy', 'trader': trader_buy_2, 'tforce': 'GTC'},

        {"market": market, 'size': 10, 'price': 144, 'side': 'Buy', 'trader': trader_buy_1, 'tforce': 'GTC'},
        {"market": market, 'size': 10, 'price': 144, 'side': 'Sell', 'trader': trader_sell_1, 'tforce': 'GTC'},

        {"market": market, 'size': 3, 'price': 258, 'side': 'Sell', 'trader': trader_sell_2, 'tforce': 'GTC'},
        {"market": market, 'size': 5, 'price': 240, 'side': 'Sell', 'trader': trader_sell_2, 'tforce': 'GTC'},
        {"market": market, 'size':3, 'price': 188, 'side': 'Sell', 'trader': trader_sell_2, 'tforce': 'GTC'}]

    order_list = utils.submit_to_pool(context, limit_order_submit, order_profile_dict)

    trader_pubkey = context["pubkeys"][trader_buy_1]

    api_margin_levels = marketsTrading.get_margin_levels(market, trader_pubkey)
    levels = api_margin_levels["marginLevels"]["edges"][0]["node"]
    logging.info(f'MARGIN LEVELS FORM API:{levels}')
    logging.info(f'RISKFACTORS: {marketsTrading.get_risk_factors(market)}')
    logging.info(f'POSITIONS\n{marketsTrading.get_party_market_position(trader_pubkey, market)}')

    # todo run again, figure Trader1_futures_position = {open_volume: 10, buys: 4,  sells: 8}
    """
    "key":"market.margin.scalingFactors",
         "value":"{\"search_level\": 1.1, \"initial_margin\": 1.2, \"collateral_release\": 1.4}"
    
    {
   "networkParameters":[
      {
         "key":"blockchains.ethereumConfig",
         "value":"{\"network_id\": \"1441\", \"chain_id\": \"1440\", \"collateral_bridge_contract\": { \"address\": \"0x9708FF7510D4A7B9541e1699d15b53Ecb1AFDc54\" }, \"confirmations\": 3, \"staking_bridge_contract\": { \"address\": \"0x9135f5afd6F055e731bca2348429482eE614CFfA\", \"deployment_block_height\": 0}, \"token_vesting_contract\": { \"address\": \"0xF41bD86d462D36b997C0bbb4D97a0a3382f205B7\", \"deployment_block_height\": 0 }, \"multisig_control_contract\": { \"address\": \"0xdEcdA30fd3449718304eA201A8f220eBdE25dd1E\", \"deployment_block_height\": 0 }}"
      },
      {
         "key":"governance.proposal.asset.maxClose",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.asset.maxEnact",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.asset.minClose",
         "value":"5s"
      },
      {
         "key":"governance.proposal.asset.minEnact",
         "value":"5s"
      },
      {
         "key":"governance.proposal.asset.minProposerBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.asset.minVoterBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.asset.requiredMajority",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.asset.requiredParticipation",
         "value":"0.00000015"
      },
      {
         "key":"governance.proposal.freeform.maxClose",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.freeform.minClose",
         "value":"5s"
      },
      {
         "key":"governance.proposal.freeform.minProposerBalance",
         "value":"1"
      },
      {
         "key":"governance.proposal.freeform.minVoterBalance",
         "value":"1"
      },
      {
         "key":"governance.proposal.freeform.requiredMajority",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.freeform.requiredParticipation",
         "value":"0.00000015"
      },
      {
         "key":"governance.proposal.market.maxClose",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.market.maxEnact",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.market.minClose",
         "value":"5s"
      },
      {
         "key":"governance.proposal.market.minEnact",
         "value":"5s"
      },
      {
         "key":"governance.proposal.market.minProposerBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.market.minVoterBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.market.requiredMajority",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.market.requiredParticipation",
         "value":"0.00000015"
      },
      {
         "key":"governance.proposal.updateAsset.maxClose",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.updateAsset.maxEnact",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.updateAsset.minClose",
         "value":"5s"
      },
      {
         "key":"governance.proposal.updateAsset.minEnact",
         "value":"5s"
      },
      {
         "key":"governance.proposal.updateAsset.minProposerBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.updateAsset.minVoterBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.updateAsset.requiredMajority",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.updateAsset.requiredParticipation",
         "value":"0.00000015"
      },
      {
         "key":"governance.proposal.updateMarket.maxClose",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.updateMarket.maxEnact",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.updateMarket.minClose",
         "value":"5s"
      },
      {
         "key":"governance.proposal.updateMarket.minEnact",
         "value":"5s"
      },
      {
         "key":"governance.proposal.updateMarket.minProposerBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.updateMarket.minProposerEquityLikeShare",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.updateMarket.minVoterBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.updateMarket.requiredMajority",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.updateMarket.requiredMajorityLP",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.updateMarket.requiredParticipation",
         "value":"0.00000015"
      },
      {
         "key":"governance.proposal.updateMarket.requiredParticipationLP",
         "value":"0.00001"
      },
      {
         "key":"governance.proposal.updateNetParam.maxClose",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.updateNetParam.maxEnact",
         "value":"8760h0m0s"
      },
      {
         "key":"governance.proposal.updateNetParam.minClose",
         "value":"5s"
      },
      {
         "key":"governance.proposal.updateNetParam.minEnact",
         "value":"5s"
      },
      {
         "key":"governance.proposal.updateNetParam.minProposerBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.updateNetParam.minVoterBalance",
         "value":"2000000000000000000"
      },
      {
         "key":"governance.proposal.updateNetParam.requiredMajority",
         "value":"0.66"
      },
      {
         "key":"governance.proposal.updateNetParam.requiredParticipation",
         "value":"0.00000015"
      },
      {
         "key":"limits.assets.proposeEnabledFrom",
         "value":"2021-12-17T14:34:26Z"
      },
      {
         "key":"limits.markets.proposeEnabledFrom",
         "value":"2021-12-17T14:34:26Z"
      },
      {
         "key":"market.auction.maximumDuration",
         "value":"168h0m0s"
      },
      {
         "key":"market.auction.minimumDuration",
         "value":"1s"
      },
      {
         "key":"market.fee.factors.infrastructureFee",
         "value":"0.001"
      },
      {
         "key":"market.fee.factors.makerFee",
         "value":"0.004"
      },
      {
         "key":"market.liquidity.bondPenaltyParameter",
         "value":"0.1"
      },
      {
         "key":"market.liquidity.maximumLiquidityFeeFactorLevel",
         "value":"0.3"
      },
      {
         "key":"market.liquidity.minimum.probabilityOfTrading.lpOrders",
         "value":"1e-8"
      },
      {
         "key":"market.liquidity.probabilityOfTrading.tau.scaling",
         "value":"1"
      },
      {
         "key":"market.liquidity.providers.fee.distributionTimeStep",
         "value":"0s"
      },
      {
         "key":"market.liquidity.stakeToCcySiskas",
         "value":"0.2"
      },
      {
         "key":"market.liquidity.targetstake.triggering.ratio",
         "value":"0"
      },
      {
         "key":"market.liquidityProvision.minLpStakeQuantumMultiple",
         "value":"1"
      },
      {
         "key":"market.liquidityProvision.shapes.maxSize",
         "value":"10"
      },
      {
         "key":"market.margin.scalingFactors",
         "value":"{\"search_level\": 1.1, \"initial_margin\": 1.2, \"collateral_release\": 1.4}"
      },
      {
         "key":"market.monitor.price.defaultParameters",
         "value":"{\"triggers\": []}"
      },
      {
         "key":"market.stake.target.scalingFactor",
         "value":"5"
      },
      {
         "key":"market.stake.target.timeWindow",
         "value":"10s"
      },
      {
         "key":"market.value.windowLength",
         "value":"60s"
      },
      {
         "key":"network.checkpoint.timeElapsedBetweenCheckpoints",
         "value":"10s"
      },
      {
         "key":"network.floatingPointUpdates.delay",
         "value":"5m"
      },
      {
         "key":"network.validators.ersatz.multipleOfTendermintValidators",
         "value":"0.5"
      },
      {
         "key":"network.validators.ersatz.rewardFactor",
         "value":"0.5"
      },
      {
         "key":"network.validators.incumbentBonus",
         "value":"1"
      },
      {
         "key":"network.validators.minimumEthereumEventsForNewValidator",
         "value":"3"
      },
      {
         "key":"network.validators.multisig.numberOfSigners",
         "value":"13"
      },
      {
         "key":"network.validators.tendermint.number",
         "value":"30"
      },
      {
         "key":"reward.asset",
         "value":"b4f2726571fbe8e33b442dc92ed2d7f0d810e21835b7371a7915a365f07ccd9b"
      },
      {
         "key":"reward.staking.delegation.competitionLevel",
         "value":"1.1"
      },
      {
         "key":"reward.staking.delegation.delegatorShare",
         "value":"0.883"
      },
      {
         "key":"reward.staking.delegation.maxPayoutPerEpoch",
         "value":"7000000000000000000000"
      },
      {
         "key":"reward.staking.delegation.maxPayoutPerParticipant",
         "value":"0"
      },
      {
         "key":"reward.staking.delegation.minValidators",
         "value":"3"
      },
      {
         "key":"reward.staking.delegation.minimumValidatorStake",
         "value":"0"
      },
      {
         "key":"reward.staking.delegation.optimalStakeMultiplier",
         "value":"3.0"
      },
      {
         "key":"reward.staking.delegation.payoutDelay",
         "value":"0s"
      },
      {
         "key":"reward.staking.delegation.payoutFraction",
         "value":".1"
      },
      {
         "key":"rewards.marketCreationQuantumMultiple",
         "value":"10000000"
      },
      {
         "key":"snapshot.interval.length",
         "value":"12"
      },
      {
         "key":"spam.pow.difficulty",
         "value":"4"
      },
      {
         "key":"spam.pow.hashFunction",
         "value":"sha3_24_rounds"
      },
      {
         "key":"spam.pow.increaseDifficulty",
         "value":"0"
      },
      {
         "key":"spam.pow.numberOfPastBlocks",
         "value":"100"
      },
      {
         "key":"spam.pow.numberOfTxPerBlock",
         "value":"100"
      },
      {
         "key":"spam.protection.delegation.min.tokens",
         "value":"1000000000000000000"
      },
      {
         "key":"spam.protection.max.batchSize",
         "value":"15"
      },
      {
         "key":"spam.protection.max.delegations",
         "value":"3"
      },
      {
         "key":"spam.protection.max.proposals",
         "value":"3"
      },
      {
         "key":"spam.protection.max.votes",
         "value":"3"
      },
      {
         "key":"spam.protection.maxUserTransfersPerEpoch",
         "value":"20"
      },
      {
         "key":"spam.protection.proposal.min.tokens",
         "value":"1000000000000000000"
      },
      {
         "key":"spam.protection.voting.min.tokens",
         "value":"1000000000000000000"
      },
      {
         "key":"transfer.fee.factor",
         "value":"0.001"
      },
      {
         "key":"transfer.minTransferQuantumMultiple",
         "value":"0.1"
      },
      {
         "key":"validators.delegation.minAmount",
         "value":"1000000000000000000"
      },
      {
         "key":"validators.epoch.length",
         "value":"5s"
      },
      {
         "key":"validators.vote.required",
         "value":"0.67"
      }
   ]
}"""