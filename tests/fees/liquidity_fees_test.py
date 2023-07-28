from __future__ import annotations

import logging
import time
import pytest

from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.networkMod import networkMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from decimal import Decimal


def lp_order_is_active(liq_provider_order=dict) -> bool:
    try:
        status = liq_provider_order["liquidityProvisions"]["edges"][0]["node"]["status"]
        return status == "STATUS_ACTIVE"
    except:
        return False


def wait_for_lpo_status_active(context, party_id, market_id, timeout=10):
    liq_prov = LiquidityProvider()
    now = time.time()
    while time.time() < now + timeout:
        try:
            order = liq_prov.GetLiqProvOrders(context, partyId=party_id, marketId=market_id)
            assert order["liquidityProvisions"]["edges"][0]["node"]["status"] == "STATUS_ACTIVE"
            return
        except:
            time.sleep(1)
            continue
    raise AssertionError(f"LP oder is not active: {order}")


@pytest.mark.full
def test_share_and_score_visible_on_api(context, proposer):
    """
    0042-LIQF-016
    Equity-like share of each active LP can be obtained via the API
    0042-LIQF-017
    Liquidity score of each active LP can be obtained via the API
    """
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    mdata = marketsTrading.get_market_data(market.id)
    assert mdata["liquidityProviderFeeShare"][0]["equityLikeShare"]
    assert mdata["liquidityProviderFeeShare"][0]["averageScore"]


@pytest.mark.full
def test_change_min_lp_stake_quantum_multiple(context, proposer):
    """
    0042-LIQF-021
    Change of network parameter market.liquidityProvision.minLpStakeQuantumMultiple will change the multiplier of the
    asset quantum that sets the minimum LP commitment amount. If market.liquidityProvision.minLpStakeQuantumMultiple is
    changed then no LP orders that have already been submitted are affected. However any new submissions or amendments
    must respect the new amount and those not meeting the new minimum will be rejected.
    """
    # retrieve the current quantum and multiplier and calculate the minimum LP stake
    settlement_asset_quantum = int(astsMod.get_asset_by_id(asset=context["AssetID"])["details"]["quantum"])

    min_lp_quantum_multiple = int(
        networkMod.return_network_param("market.liquidityProvision.minLpStakeQuantumMultiple")
    )
    min_lp_stake = settlement_asset_quantum * min_lp_quantum_multiple
    # create a market in auction mode with no liquidity
    market = governMod.Market(context, proposer, submit_lp=False)
    market.propose(proposer)

    # create two liquidity providers
    lps = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        new_trader_set=True,
        trader_type="liquidity_providers_batch1",
    )

    # assign and provide liquidity commitments for each: insufficient, bare minimum
    commitments = [min_lp_stake - 1, min_lp_stake]
    liq_prov = LiquidityProvider()
    # provide_liquidity and check the error message on insufficient funds
    liq_prov.ProvideLiquidity(
        context,
        market.id,
        lps[0],
        commitment=commitments[0],
        fee=0.005,
        already_scaled=True,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
        error_msg="commitment amount is too low",
    )
    liq_prov.ProvideLiquidity(
        context,
        market.id,
        lps[1],
        commitment=commitments[1],
        fee=0.005,
        already_scaled=True,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
    )

    # move the market into continuous mode and check matching liquidity provision is applied
    ordersMod.reset_market(context, market.id, state_reqd="TRADING_MODE_CONTINUOUS", cancel_lps=False)

    lp_orders_0 = liq_prov.GetLiqProvOrders(context, partyId=lps[0], marketId=market.id)
    lp_orders_1 = liq_prov.GetLiqProvOrders(context, partyId=lps[1], marketId=market.id)
    assert not lp_order_is_active(lp_orders_0)
    assert lp_order_is_active(lp_orders_1)

    # increase quantum multiple
    quantum_increase_factor = 5
    governMod.param_change(
        context,
        "market.liquidityProvision.minLpStakeQuantumMultiple",
        quantum_increase_factor * min_lp_quantum_multiple,
    )
    new_min_lp_quantum_multiple = int(
        networkMod.return_network_param("market.liquidityProvision.minLpStakeQuantumMultiple")
    )
    assert new_min_lp_quantum_multiple / min_lp_quantum_multiple == quantum_increase_factor
    new_min_lp_stake = settlement_asset_quantum * new_min_lp_quantum_multiple

    # create two new liquidity providers
    new_lps = marketsTrading.traders(
        context,
        count=2,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="liquidity_providers_batch2",
    )
    # assign and provide liquidity commitments for each: insufficient(old acceptable value) and bare minimum
    new_commitments = [min_lp_stake, new_min_lp_stake]

    liq_prov.ProvideLiquidity(
        context,
        market.id,
        new_lps[0],
        commitment=new_commitments[0],
        fee=0.005,
        already_scaled=True,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
        error_msg="commitment amount is too low",
    )
    liq_prov.ProvideLiquidity(
        context,
        market.id,
        new_lps[1],
        commitment=new_commitments[1],
        fee=0.005,
        already_scaled=True,
        buyshape=[[1, "bestBidPrice", 0]],
        sellshape=[[1, "bestOfferPrice", 0]],
    )
    wait_for_lpo_status_active(context, new_lps[1], market.id)

    # check that previous LPs remain unchanged
    lp_orders_0 = liq_prov.GetLiqProvOrders(context, partyId=lps[0], marketId=market.id)
    lp_orders_1 = liq_prov.GetLiqProvOrders(context, partyId=lps[1], marketId=market.id)
    assert not lp_order_is_active(lp_orders_0)
    assert lp_order_is_active(lp_orders_1)

    # check that new LPs adhere to the raised minimum
    lp_orders_new_0 = liq_prov.GetLiqProvOrders(context, partyId=new_lps[0], marketId=market.id)
    lp_orders_new_1 = liq_prov.GetLiqProvOrders(context, partyId=new_lps[1], marketId=market.id)
    assert not lp_order_is_active(lp_orders_new_0)
    assert lp_order_is_active(lp_orders_new_1)


def wait_from_timestep(timestep_start, interval_to_wait):
    desired_time = timestep_start + interval_to_wait
    assert (
        time.time() < desired_time
    ), "Timestamp to wait for older than current time. Perhaps some events took longer than usual?"
    while time.time() < desired_time:
        logging.info(
            f"Time zero is {int(timestep_start)}, current time {int(time.time())}, waiting timestep to be {int(desired_time)}"
        )
        time.sleep(1)


@pytest.mark.full
def test_distribution_time_step_affects_liq_fee(context, proposer):
    """
    0042-LIQF-018
    If market.liquidity.providers.fee.distributionTimeStep > 0 and an LP submits a new liquidity commitment halfway
    through the distribution step then they receive roughly 1/2 the fee income compared with the next epoch when they
    maintain their commitment (and the traded value is the same in both epochs)
    """
    # create a new market
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # create two traders and two liquidity providers
    trd1, trd2, lp1 = marketsTrading.traders(
        context,
        count=3,
        deposit=True,
        update_balance=True,
        new_trader_set=True,
        trader_type="traders_and_LPs",
    )
    balance_lp1 = accountsMod.get_balances(traders=[lp1])[0]
    # set the distribution time step
    timestep = networkMod.get_network_param("market.liquidity.providers.fee.distributionTimeStep")
    timestep_len = 60
    logging.info(f"Changing timestep from {timestep} to {timestep_len}s")
    governMod.param_change(
        context, keyChange="market.liquidity.providers.fee.distributionTimeStep", valChange=f"{timestep_len}s"
    )
    timestep_start = time.time()
    # wait about half the step time and add some liquidity
    wait_from_timestep(timestep_start, timestep_len / 2 - 1)
    # provide the same amount of liquidity at half the distribution timestep with the second new LP to compare
    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        context,
        market.id,
        lp1,
        commitment=2_000_000,
        fee=0.005,
        already_scaled=False,
        buyshape=[[2, "bestBidPrice", 1]],
        sellshape=[[13, "bestOfferPrice", 1]],
    )
    balance_lp1_upd1 = accountsMod.wait_for_balance_not(balance_lp1, lp1, wait=10)
    # now place some orders to generate trades
    order_profile_dict = [
        {"market": market.id, "size": 5, "price": 1000, "side": "Buy", "trader": trd1, "tforce": "GTC"},
        {"market": market.id, "size": 5, "price": 1000, "side": "Sell", "trader": trd2, "tforce": "GTC"},
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # wait until next timestep and check balances
    wait_from_timestep(timestep_start, timestep_len + 1)
    balance_lp1_upd2 = accountsMod.wait_for_balance_not(balance_lp1_upd1, lp1, wait=10)
    # place the same orders again to generate more LP fees
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # wait one more timestep and check balances
    wait_from_timestep(timestep_start, 2 * timestep_len + 1)
    balance_lp1_upd3 = accountsMod.wait_for_balance_not(balance_lp1_upd2, lp1, wait=10)
    # calculate differences and measure the proportion
    logging.info(
        f"BALANCE INITIAL{balance_lp1}"
        f"\nBALANCE UPDATED1   {balance_lp1_upd1}"
        f"\nBALANCE UPDATED2   {balance_lp1_upd2}"
        f"\nBALANCE UPDATED3   {balance_lp1_upd3}"
    )
    diff1 = balance_lp1_upd2 - balance_lp1_upd1
    diff2 = balance_lp1_upd3 - balance_lp1_upd2
    assert diff2 / diff1 < 2.5
    logging.info(f"LP1 trading fee after 1st trade is {diff1}")
    logging.info(f"LP1 trading fee after 2nd trade is {diff2}")


@pytest.mark.full
@pytest.mark.fees
@pytest.mark.feebalances
def test_LP_fee(context, proposer):
    """
    change of tau.scaling should change probability of trading, hence change LP score and how the LP fees are split between LPs.
    once tau.scaling is changed, with the same amount of cumulated LP fee should be split differently (0034-PROB-006)
    this scenario contains 4 steps:
    1. setup market, make LP commitment, and move the market to continuous trading mode
    2. setup tau.scaling to 1, place a trade, check LP fees which is split between lp1 and lp2 (fee_lp1_1, fee_lp2_1)
    3. setup tau.scaling to 10, place the same trade, check LP fees which is split between lp1 and lp2 (fee_lp1_2, fee_lp2_2)
    4. compare fee_lp1_1 and fee_lp1_2, they should be different
    """
    market = governMod.Market(
        context,
        proposer,
        rmod_ravp=0.000001,
        rmodp_mu=0,
        rmodp_sgm=1.0,
        rmod_tau=0.0001,
        rmodp_r=0,
        lp_price_range="1",
        price_mon_triggers={
            "horizon": 360000,
            "auctionExtension": 1,
            "probability": "0.99",
        },
    )

    market.propose(proposer)
    marketsTrading.wait_for_market_data_update(
        market_id=market.id, param="marketTradingMode", exp_value="TRADING_MODE_OPENING_AUCTION"
    )

    # create two traders and two liquidity providers
    trd1, trd2, lp1, lp2 = marketsTrading.traders(
        context,
        count=4,
        deposit=True,
        new_trader_set=True,
        trader_type="traders_and_LPs",
    )

    # set the distribution time step
    logging.info("changing timestep...")
    governMod.param_change(
        context,
        keyChange="market.liquidity.providers.fee.distributionTimeStep",
        valChange="0s",
    )

    liq_prov = LiquidityProvider()
    liq_prov.ProvideLiquidity(
        context,
        market.id,
        lp1,
        commitment=2_000_000,
        fee=0.005,
        already_scaled=False,
        buyshape=[[5, "bestBidPrice", 50]],
        sellshape=[[5, "bestOfferPrice", 50]],
    )

    liq_prov.ProvideLiquidity(
        context,
        market.id,
        lp2,
        commitment=2_000_000,
        fee=0.005,
        already_scaled=False,
        buyshape=[[5, "bestBidPrice", 3]],
        sellshape=[[5, "bestOfferPrice", 3]],
    )
    balance_lp1_upd0 = accountsMod.get_balances(traders=[lp1])[0]
    balance_lp2_upd0 = accountsMod.get_balances(traders=[lp2])[0]

    # submit some limit orders from LP
    order_profile_dict = [
        {
            "market": market.id,
            "size": 10,
            "price": 900,
            "side": "Buy",
            "trader": lp1,
            "tforce": "GTC",
            "confirm_order": False,
        },
        {
            "market": market.id,
            "size": 10,
            "price": 1200,
            "side": "Sell",
            "trader": lp1,
            "tforce": "GTC",
            "confirm_order": False,
        },
        {
            "market": market.id,
            "size": 10,
            "price": 950,
            "side": "Buy",
            "trader": lp2,
            "tforce": "GTC",
            "confirm_order": False,
        },
        {
            "market": market.id,
            "size": 10,
            "price": 1050,
            "side": "Sell",
            "trader": lp2,
            "tforce": "GTC",
            "confirm_order": False,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    # make a trade to initialise a mark price
    order_profile_dict = [
        {
            "market": market.id,
            "size": 1,
            "price": 976,
            "side": "Buy",
            "trader": trd1,
            "tforce": "GTC",
            "confirm_order": False,
        },
        {
            "market": market.id,
            "size": 1,
            "price": 976,
            "side": "Sell",
            "trader": trd2,
            "tforce": "GTC",
            "confirm_order": False,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.GetTradesForMarket(market.id, wait=10, expected_count=1)
    accountsMod.wait_for_balance_not(balance_lp1_upd0, lp1, wait=40)
    accountsMod.wait_for_balance_not(balance_lp2_upd0, lp2, wait=40)
    balance_lp1_upd1 = accountsMod.get_balances(traders=[lp1])[0]
    balance_lp2_upd1 = accountsMod.get_balances(traders=[lp2])[0]

    governMod.param_change(context, "market.liquidity.probabilityOfTrading.tau.scaling", "1")
    # place the same orders(to keep the mark price the same) again to generate more LP fees
    order_profile_dict = [
        {
            "market": market.id,
            "size": 1,
            "price": 976,
            "side": "Buy",
            "trader": trd1,
            "tforce": "GTC",
            "confirm_order": False,
        },
        {
            "market": market.id,
            "size": 1,
            "price": 976,
            "side": "Sell",
            "trader": trd2,
            "tforce": "GTC",
            "confirm_order": False,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.GetTradesForMarket(market.id, wait=10, expected_count=2)
    accountsMod.wait_for_balance_not(balance_lp1_upd1, lp1, wait=40)
    accountsMod.wait_for_balance_not(balance_lp2_upd1, lp2, wait=40)
    governMod.param_change(context, "market.liquidity.probabilityOfTrading.tau.scaling", "20")
    balance_lp1_upd2 = accountsMod.get_balances(traders=[lp1])[0]
    balance_lp2_upd2 = accountsMod.get_balances(traders=[lp2])[0]
    # place the same orders(to keep the mark price the same) again to generate more LP fees
    order_profile_dict = [
        {
            "market": market.id,
            "size": 1,
            "price": 976,
            "side": "Buy",
            "trader": trd1,
            "tforce": "GTC",
            "confirm_order": False,
        },
        {
            "market": market.id,
            "size": 1,
            "price": 976,
            "side": "Sell",
            "trader": trd2,
            "tforce": "GTC",
            "confirm_order": False,
        },
    ]
    ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    marketsTrading.GetTradesForMarket(market.id, wait=10, expected_count=3)
    # wait one more timestep and check balances
    accountsMod.wait_for_balance_not(balance_lp1_upd2, lp1, wait=40)
    accountsMod.wait_for_balance_not(balance_lp2_upd2, lp2, wait=40)
    balance_lp1_upd3 = accountsMod.get_balances(traders=[lp1])[0]
    balance_lp2_upd3 = accountsMod.get_balances(traders=[lp2])[0]

    # calculate differences and measure the how the LP fees are split

    logging.info(f"LP1 account before 0st trade is {balance_lp1_upd0}")
    logging.info(f"LP1 account before 1st trade is {balance_lp1_upd1}")
    logging.info(f"LP1 account before 2nd trade is {balance_lp1_upd2}")
    logging.info(f"LP1 account before 3rd trade is {balance_lp1_upd3}")
    logging.info(f"LP2 account before 0st trade is {balance_lp2_upd0}")
    logging.info(f"LP2 account before 1st trade is {balance_lp2_upd1}")
    logging.info(f"LP2 account before 2nd trade is {balance_lp2_upd2}")
    logging.info(f"LP2 account before 3rd trade is {balance_lp2_upd3}")

    logging.info(f"LP1 trading fee after 1st trade is {balance_lp1_upd2-balance_lp1_upd1}")
    logging.info(f"LP1 trading fee after 2nd trade is {balance_lp1_upd3-balance_lp1_upd2}")
    logging.info(f"LP2 trading fee after 1st trade is {balance_lp2_upd2-balance_lp2_upd1}")
    logging.info(f"LP2 trading fee after 2nd trade is {balance_lp2_upd3-balance_lp2_upd2}")

    logging.info(
        f"LP fee split 1st trade is {(balance_lp1_upd2-balance_lp1_upd1) / (balance_lp2_upd2-balance_lp2_upd1)}"
    )
    logging.info(
        f"LP fee split 2nd trade is {(balance_lp1_upd3-balance_lp1_upd2) / (balance_lp2_upd3-balance_lp2_upd2)}"
    )

    # now we check the way to split LP fee under the 2 Tau.Scaling parameters

    if Decimal(
        (
            (balance_lp1_upd2 - balance_lp1_upd1) / (balance_lp2_upd2 - balance_lp2_upd1)
            - (balance_lp1_upd3 - balance_lp1_upd2) / (balance_lp2_upd3 - balance_lp2_upd2)
        )
    ) < Decimal(-1e-16):
        assert Decimal(
            (
                (balance_lp1_upd2 - balance_lp1_upd1) / (balance_lp2_upd2 - balance_lp2_upd1)
                - (balance_lp1_upd3 - balance_lp1_upd2) / (balance_lp2_upd3 - balance_lp2_upd2)
            )
        ) < Decimal(-1e-16)
    else:
        assert Decimal(
            (
                (balance_lp1_upd2 - balance_lp1_upd1) / (balance_lp2_upd2 - balance_lp2_upd1)
                - (balance_lp1_upd3 - balance_lp1_upd2) / (balance_lp2_upd3 - balance_lp2_upd2)
            )
        ) > Decimal(1e-16)
