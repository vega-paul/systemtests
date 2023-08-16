from decimal import Decimal
import logging
import pytest
import settings
from modules.networkMod import networkMod
from modules.govMod.governMod import Market, token_threshold
from modules.lpMod.liqProvMod import LiquidityProvider
from modules.marketMod.marketMod import FuturesMarket
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading


@pytest.fixture(scope="function", autouse=False)
def opening_auction_future_market():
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
        sla_submit=True,
    )

    _market_proposal.propose(proposer=proposer, state="Enacted", proposal_exception_expected=False)
    assert (
        _market_proposal.success is True
    ), f"Market proposal fails to reach state required Enacted - check logs for event found"

    _market = FuturesMarket(_market_proposal)
    open_auction = settings.tradingModeDict.get("OpenAuction")["Name"]
    marketsTrading.market_check(_market.id, reqd_state=open_auction)
    logging.info(f"Market in opening auction created")

    return _market


@pytest.mark.liquidityprovider
@pytest.mark.full
@pytest.mark.parametrize(
    "test_auction_market, all_traders",
    [
        ("opening_auction_future_market", "traders"),
    ],
)
def test_open_auction_liquidity_provider_Increase_commitment(test_auction_market, all_traders, request):
    """
    For a market that is in opening auction and LP has committed liquidity:
      - LP can increase their commitment and it will take affect immediately (0044-LIME-050)
    """
    _market = request.getfixturevalue(test_auction_market)
    _traders = request.getfixturevalue(all_traders)

    lp_trader = settings.context[settings.sla_party][0]
    trader1 = _traders[1]
    trader2 = _traders[2]
    logging.info(f"{lp_trader=} {trader1=} {trader2=}")
    asset_id = _market.proposal.assetId

    # lp commitment is provided in the fixture
    # we need the lp object to amend/cancel provision
    lp = LiquidityProvider(_market.id, asset_id, lp_trader, 1000, 0.3, already_scaled=True)
    lp_data = lp.get_lps_by_market_trader()

    assert len(lp_data) > 0, "pre test condition, expect lp commitment"
    default_lp_commitment = lp_data[0]["node"]["commitmentAmount"]

    # (0044-LIME-050)
    increase_commitment = default_lp_commitment + astsMod.scale_to_asset_decimal_places(asset_id, 100)
    lp.amend_provision(commit_amount=increase_commitment, fee=0.15)

    increased_commitment_lp_data = lp.get_lps_by_market_trader()
    actual_commitment_amount2 = increased_commitment_lp_data[0]["node"]["commitmentAmount"]
    assert increase_commitment == Decimal(actual_commitment_amount2)
