from decimal import Decimal
import logging
import pytest
from modules.acctsMod import accountsMod
import settings
from modules.networkMod import networkMod
from modules.govMod.governMod import Market, token_threshold
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketMod.marketMod import FuturesMarket
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading


lp_trader = None


@pytest.fixture(scope="function", autouse=False)
def new_trader(
    context,
):
    return marketsTrading.traders(context, count=1, new_trader_set=True, deposit=True)


@pytest.fixture(scope="function", autouse=False)
def opening_auction_future_market(new_trader):
    global lp_trader
    lp_trader = new_trader[0]
    logging.info(f"Create new market in opening auction")

    if not "AssetID" in settings.context:
        logging.info(f"Create market - No existing asset AssetID")
        astsMod.create_asset(settings.context, asset_name="AssetID")
        # create proposer with threshold tokens (and reuse proposer for voting if necessary)

    stakeholder_type = ("valid_proposer", 1, int(token_threshold(type="Market")))
    available_stakeholders = networkMod.stakeholders(
        settings.context, stakeholder_type, force_new=False, asset_to_deposit="AssetID"
    )
    proposer = available_stakeholders[0][0]

    price_mon_triggers = {"horizon": None, "probability": None, "auctionExtension": None}
    sgm = 1.5

    logging.info(f"Create Market - in progress")
    _market_proposal = Market(
        context=settings.context,
        proposer=proposer,
        assetId=settings.context["AssetID"],
        rmodp_sgm=sgm,
        price_mon_triggers=price_mon_triggers,
        data_sources=None,
        sla_submit=False,
    )

    _market_proposal.propose(proposer=proposer, state="Enacted", proposal_exception_expected=False)
    assert (
        _market_proposal.success is True
    ), f"Market proposal fails to reach state required Enacted - check logs for event found"

    _market = FuturesMarket(_market_proposal)
    open_auction = settings.tradingModeDict.get("OpenAuction")["Name"]
    marketsTrading.market_check(_market.id, reqd_state=open_auction)
    logging.info(f"Market in opening auction created")

    LiquidityProvider(market_id=_market.id, sla_provider=lp_trader).new_provision()

    return _market


@pytest.mark.liquidityprovider
@pytest.mark.full
@pytest.mark.parametrize(
    "test_auction_market, all_traders",
    [
        ("opening_auction_future_market", "traders"),
    ],
)
def test_open_auction_liquidity_provider_increase_commitment(test_auction_market, all_traders, request):
    """
    For a market that is in opening auction and LP has committed liquidity:
      - LP can increase their commitment and it will take affect immediately (0044-LIME-050)
    """
    _market = request.getfixturevalue(test_auction_market)
    _traders = request.getfixturevalue(all_traders)
    global lp_trader

    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp_trader=} {trader1=} {trader2=}")
    asset_id = _market.proposal.assetId

    # lp commitment is provided in the fixture
    # we need the lp object to amend/cancel provision
    lp = LiquidityProvider(_market.id, asset_id, lp_trader, 1000, 0.3, already_scaled=True)
    lp_data = lp.get_lps_by_market_trader()
    lp_bond_acct_balance = accountsMod.get_balances([lp_trader], "Bond", asset=asset_id)
    lp_general_acct_balance = accountsMod.get_balances([lp_trader], "General", asset=asset_id)

    assert len(lp_data) > 0, "pre test condition, expected lp commitment"
    default_lp_commitment = lp_data[0]["node"]["commitmentAmount"]

    # (0044-LIME-050)
    delta = astsMod.scale_to_asset_decimal_places(asset_id, 100)
    increase_commitment = Decimal(default_lp_commitment) + delta
    lp.amend_provision(commit_amount=increase_commitment, fee=0.15)

    increased_commitment_lp_data = lp.get_lps_by_market_trader()
    actual_commitment_amount2 = increased_commitment_lp_data[0]["node"]["commitmentAmount"]
    assert increase_commitment == Decimal(actual_commitment_amount2)

    # bond account will match the new commitment
    accountsMod.wait_for_balances_to_equal([lp_trader], [(lp_bond_acct_balance[0] + delta)], "Bond", asset_id)
    # excess funds from bond account are transferred to general account
    # given that the general account has retained its balance after epoch we can assume no fees have been taken
    accountsMod.wait_for_balances_to_equal([lp_trader], [(lp_general_acct_balance[0] - +delta)], "General", asset_id)
