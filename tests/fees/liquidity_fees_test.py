from __future__ import annotations

import logging
import time
import pytest

from modules.utils import utils
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.networkMod import networkMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from decimal import Decimal

import settings


def lp_provision_is_active(liq_provider_order=dict) -> bool:
    try:
        status = liq_provider_order[0]["node"]["status"]
        return status == "STATUS_ACTIVE"
    except:
        return False


def wait_for_lpo_status_active(liq_prov, timeout=10):
    now = time.time()
    while time.time() < now + timeout:
        try:
            order = liq_prov.get_lp_orders_by_market()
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
    -- MD must be verified for liquidityProviderFeeShare --
    """
    market = governMod.Market(context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)
    mdata = marketsTrading.get_market_data(market.id)
    assert mdata["liquidityProviderFeeShare"][0]["equityLikeShare"]
    assert mdata["liquidityProviderFeeShare"][0]["averageScore"]


@pytest.mark.full
def test_change_min_lp_stake_quantum_multiple(context, market, traders):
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

    # lp1_trader = settings.context[settings.sla_party][0]
    lp1_trader = traders[0]
    lp2_trader = traders[1]
    lp3_trader = traders[2]
    lp4_trader = traders[3]

    # assign and provide liquidity commitments for each: insufficient, bare minimum
    commitments = [min_lp_stake - 1, min_lp_stake]
    # lp1 trader is already used in the market fixture
    # create instance for amend later in the test
    # lp1 = LiquidityProvider(
    #     market_id=market,
    #     sla_provider=lp1_trader,
    #     commit_amount=100,
    #     fee=0.005,
    #     already_scaled=True,
    # )

    liq_prov1 = LiquidityProvider(
        market_id=market.id, sla_provider=lp1_trader, commit_amount=commitments[0], fee=0.005, already_scaled=True
    )
    # expect provision to be rejected
    liq_prov1.new_provision(error_msg="commitment amount is too low")

    liq_prov2 = LiquidityProvider(
        market_id=market.id, sla_provider=lp2_trader, commit_amount=commitments[1], fee=0.005, already_scaled=True
    )
    liq_prov2.new_provision()

    # expect provision to be rejected
    liq_prov2.amend_provision(commit_amount=commitments[0], error_msg="commitment amount is too low")

    # increase quantum multiple
    new_min_lp_quantum_multiple = min_lp_quantum_multiple + 1
    governMod.param_change(
        context,
        "market.liquidityProvision.minLpStakeQuantumMultiple",
        new_min_lp_quantum_multiple,
    )

    new_min_lp_stake = settlement_asset_quantum * new_min_lp_quantum_multiple

    liq_prov1.wait_for_lp_status()
    liq_prov2.wait_for_lp_status()

    # assign and provide liquidity commitments for each: insufficient(old acceptable value) and bare minimum
    new_commitments = [new_min_lp_stake - 1, new_min_lp_stake]

    liq_prov1.amend_provision(commit_amount=new_commitments[0], error_msg="commitment amount is too low")
    liq_prov1.wait_for_lp_status()

    liq_prov2.amend_provision(commit_amount=new_commitments[1])
    liq_prov2.wait_for_lp_status()

    liq_prov3 = LiquidityProvider(
        market_id=market.id,
        sla_provider=lp3_trader,
        commit_amount=new_commitments[0],
        fee=0.005,
        already_scaled=True,
    )
    liq_prov3.new_provision(error_msg="commitment amount is too low")
    liq_prov3.wait_for_lp_status(status="STATUS_CANCELLED")

    liq_prov4 = LiquidityProvider(
        market_id=market.id, sla_provider=lp4_trader, commit_amount=new_commitments[1], fee=0.005, already_scaled=True
    )
    liq_prov4.new_provision()
    liq_prov4.wait_for_lp_status()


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
def test_distribution_time_step_affects_liq_feetest_distribution_time_step_affects_liq_fee(context, proposer):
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
    liq_prov = LiquidityProvider(
        market_id=market.id,
        sla_provider=lp1,
        commit_amount=2_000_000,
        fee=0.005,
        already_scaled=False,
    )
    liq_prov.new_provision()

    order_profile_dict = [
        {
            "market": market.id,
            "size": 13,
            "price": 2,
            "side": "Sell",
            "trader": lp1,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
        {
            "market": market.id,
            "size": 2,
            "price": 1,
            "side": "Buy",
            "trader": lp1,
            "tforce": "GTC",
            "confirm_status": "Active",
        },
    ]

    ordersMod.submit_limit_orders_to_pool(order_profile_dict)

    balance_lp1_upd1 = accountsMod.wait_for_balance_not(balance_lp1, lp1, wait=10)
    # now place some orders to generate trades
    order_profile_dict = [
        {"market": market.id, "size": 5, "price": 1000, "side": "Buy", "trader": trd1, "tforce": "GTC"},
        {"market": market.id, "size": 5, "price": 1010, "side": "Sell", "trader": trd2, "tforce": "GTC"},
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
