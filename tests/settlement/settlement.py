import time

from managers import layer
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.orderMod import ordersMod

prep_data = layer.Prep_data()


@pytest.fixture(scope='module')
def available_stakeholders():
    stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
    available_stakeholders = prep_data.stakeholders(context, stakeholder_type,
                                                    force_new=False)
@pytest.fixture(scope='module')
def proposer(available_stakeholders):
    return available_stakeholders[0][0]

@pytest.fixture(scope='module')
def liq_prov(proposer):
    return marketsTrading.GetLiqProfile(provider=proposer)

@pytest.fixture(scope='module')
def voter(available_stakeholders):
    return available_stakeholders[1][0]

@pytest.fixture(scope='module')
def traders():
    return prep_data.traders(context, count=5, deposit=True, trader_type='traders')

def test_settlement_with_simple_oracle(
        context,
        proposer,
        liq_prov,
        voter,
        traders,
):
    """
    Open orders are settled when active market terminates
    """
    timestamp = time.time() + 20
    trader_starting_balance = apiMod.get_api_accounts(partyId=traders[0])[0].balance
    oracle = governMod.CreateSimpleOracle(timeToTerminate=timestamp)
    market = governMod.NewMarket(context,
                                 proposer=proposer,
                                 voter=voter,
                                 assetId=context[asset_to_use],
                                 liqProv=liq_prov,
                                 state=state,
                                 closeTimeOffset=closeTimeOffset,
                                 enactTimeOffset=enactTimeOffset,
                                 oracle=oracle,
                                 )
    order = Limit_Order_Submit(
        context,
        market=marketId,
        size=5,
        price=1000,
        side="Buy",
        trader=traders[0],
        tforce="GTC",
    )
    # Check the balance has been taken?
    assert apiMod.get_api_accounts(partyId=traders[0])[0].balance == trader_starting_balance - 5000
    oracle.send_message({"timestamp": timestamp})
    wait_for_trader_balance(traders[0], trader_starting_balance)
