import pytest

from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules.orderMod import ordersMod


def get_new_test_asset_symbol():
    return "tUSDC"


@pytest.mark.full
@pytest.mark.erc20
@pytest.mark.smoke
def test_propose_new_erc20_token(context, proposer, traders):
    """
    As a user I can submit a new proposal asset to be used in vega (0027-ASSP-001)
    As a user I can vote for an asset proposal. (0027-ASSP-002)
    As a user, original submitter of the asset, I can call the node to get a signature of the asset, so I can send it
    to the asset bridge, and whitelist the asset. (0027-ASSP-003)
    A valid multisig bundle can be passed to the list_asset function to successfully add a token to the allowed list
    (0031-ETHB-016)
    An Ethereum Address can call the deposit function and successfully deposit any token that is listed via list_asset
    (0031-ETHB-008)
    A valid multisig bundle can be passed to the withdraw function to successfully withdraw an ERC20 asset
    (0031-ETHB-013)
    An asset of that class can Be voted into Vega (0040-ASSF-001)
    A voted-in asset can be deposited into a Vega bridge (0040-ASSF-003)
    A properly deposited asset is credited to the appropriate user (0040-ASSF-004)
    A withdrawal can be requested and verified by Vega validator nodes (0040-ASSF-005)
    multisig withdrawal order signatures from Vega validator nodes can be aggregated at the request of the user
    (0040-ASSF-006)
    A user can submit the withdrawal order and receive their asset (0040-ASSF-007)
    """
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=10000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(context,
                                       name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    # Now deposit some tokens for this asset
    erc20_asset.deposit_asset(to_vega_wallet=trader1_pubkey,
                              amount=trader_deposit)
    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey,
                               amount=1)


@pytest.mark.full
@pytest.mark.erc20
def test_trade_with_erc20_asset_in_market(context, traders, proposer):
    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    trader2_pubkey = context["pubkeys"][traders[1]]
    proposer_deposit = 10000000
    proposer_pubkey = context["pubkeys"][proposer]

    trader_deposit = 100000
    trader1_pubkey = context["pubkeys"][traders[0]]
    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=1000, override_asset_precision=18)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=100000000, override_asset_precision=18)
    erc20_asset = governMod.ERC20Asset(context,
                                       name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=as_withdraw_thresh,
                                       lifetime_limit=as_life_limit,
                                       decimals=18,
                                       )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    # Now deposit some tokens for this asset
    deposit_profile = [
        {"pubKey": trader1_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": trader2_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": trader_deposit},
        {"pubKey": proposer_pubkey, "asset_id": erc20_asset.vega_asset_id, "amount": proposer_deposit},
    ]
    astsMod.deposit_assets(deposit_profile)
    market = governMod.Market(context, proposer=proposer, assetId=erc20_asset.vega_asset_id)
    market.propose(proposer, state="Enacted")
    # Put in enough orders to cause the market to leave opening auction and produce one trader.
    from modules.acctsMod import accountsMod
    balances = accountsMod.get_balances(traders[0:2], asset=erc20_asset.vega_asset_id, market=market.id)
    order_profile_dict = [
        {"market": market.id, 'size': 1, 'price': 1000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market.id, 'size': 1, 'price': 1, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": market.id, 'size': 1, 'price': 1000, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
        {"market": market.id, 'size': 1, 'price': 10000, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'},
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # Wait for one of the orders to fill so that the balances have stabilised for the withdraw call.
    ordersMod.wait_for_order_status(order_ref=results[0][0], status="STATUS_FILLED")

    erc20_asset.withdraw_asset(from_vega_wallet=trader1_pubkey,
                               amount=1)

# Additional Cases:
# - Withdrawal threshold : Respected, large limit. > max tokens, < 0, change contract after limit hit. Two transactions in one block.
# - Lifetime limit : Respected, large limit. > max tokens, < 0, change contract after limit hit. Two transactions in one block.
# - Decimals  Min/max
# - Create market : (Trade on market)
# - Deposit/Withdrawal
# - Attempt to create market with asset that is enacted but not listed

