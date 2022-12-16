import pytest
from modules.govMod import governMod
from modules.orderMod import ordersMod


@pytest.mark.full
@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/7144')
@pytest.mark.insurance_fund
def test_update_market_generate_insurance_balanace(context,
                                            proposer,
                                            asset
                                            ):
    """
    Execute the closeout scenario on an market with the risk param set updated via a trx to consume enough margin to closeout party
    """
    market = governMod.Market(context, proposer=proposer)
    market.propose(proposer)
    ordersMod.reset_market(context, market.id)

    # pass existing market into ins generator to force market update with correct risk profile
    ordersMod.fund_insurance_bal_by_closeout(context, proposer, asset, market=market)



@pytest.mark.insurance_fund
@pytest.mark.full
def test_create_market_generate_insurance_balanace(context,
                                            proposer,
                                            asset
                                            ):
    """
    Execute the closeout scenario on an market with the risk param set to consume enough margin to closeout party
    """

    # do not pass existing market into ins generator to force market creation with correct risk profile
    ordersMod.fund_insurance_bal_by_closeout(context, proposer, asset)



