import settings
from modules.acctsMod import accountsMod
from modules.orderMod import ordersMod
from modules.govMod import governMod
from settings import *


def get_new_test_asset_symbol():
    return "tUSDC"


def test_propose_new_erc20_token(context, proposer, traders):
    """
    As a user I can submit a new proposal asset to be used in vega (0027-ASSP-001)
    As a user I can vote for an asset proposal. (0027-ASSP-002)
    An Ethereum Address can call the deposit function and successfully deposit any token that is listed via list_asset (0031-ETHB-008)
    A valid multisig bundle can be passed to the withdraw function to successfully withdraw an ERC20 asset (0031-ETHB-013)
    An asset of that class can Be voted into Vega (0040-ASSF-001)
    A voted-in asset can be deposited into a Vega bridge (0040-ASSF-003)
    A properly deposited asset is credited to the appropriate user (0040-ASSF-004)
    A withdrawal can be requested and verified by Vega validator nodes (0040-ASSF-005)
    multisig withdrawal order signatures from Vega validator nodes can be aggregated at the request of the user (0040-ASSF-006)
    A user can submit the withdrawal order and receive their asset (0040-ASSF-007)
    """
    trader_deposit = 1000000
    trader1_pubkey = context["pubkeys"][traders[0]]
    trader2_pubkey = context["pubkeys"][traders[1]]
    proposer_deposit = 1000000
    proposer_pubkey = context["pubkeys"][proposer]
    # Workaround while not using VC to generate new tokens.
    with open(settings.ERC20_CONTRACT_ADDRESS_FILE, 'r') as erc20_addr:
        addr_json = json.loads(erc20_addr.read())
    symbol = get_new_test_asset_symbol()
    contract_addr = addr_json.get(symbol).get("Ethereum")
    erc20_asset = governMod.ERC20Asset(context,
                                       name="USDC (local)",
                                       sym=symbol,
                                       contract_address=contract_addr,
                                       withdraw_threshold=1000 * 10 ** 18,
                                       lifetime_limit=1000 * 10 ** 18,
                                       decimals=5
                                       )
    # TODO: Use these dynamically-defined assets, rather than piggy-backing on one of the static vegacapsule assets.
    # Blocked by: https://github.com/vegaprotocol/vega/issues/5494
    # erc20_asset = governMod.ERC20Asset(context,
    #                                    name="Test Asset",
    #                                    sym="TEST",
    #                                    contract_address=None,
    #                                    withdraw_threshold=1000 * 10 ** 18,
    #                                    lifetime_limit=1000 * 10 ** 18,
    #                                    decimals=18
    #                                    )
    # Create the token in ganache
    # erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    # erc20_asset.list_asset(collect_api_bundle=True)
    # Now deposit some tokens for this asset
    erc20_asset.deposit_asset(to_vega_wallet=trader1_pubkey,
                              amount=trader_deposit)
    erc20_asset.deposit_asset(to_vega_wallet=trader2_pubkey,
                              amount=trader_deposit)
    erc20_asset.deposit_asset(to_vega_wallet=proposer_pubkey,
                              amount=proposer_deposit)
    _market = governMod.Market(context, proposer=proposer, assetId=erc20_asset.vega_asset_id)
    marketId, end_state = _market.propose(proposer, state="Enacted")
    # Put in enough orders to cause the market to leave opening auction and produce one trader.
    order_profile_dict = [
        {"market": marketId, 'size': 1, 'price': 1000, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": marketId, 'size': 1, 'price': 951, 'side': 'Buy', 'trader': traders[0], 'tforce': 'GTC'},
        {"market": marketId, 'size': 1, 'price': 1000, 'side': 'Sell', 'trader': traders[1], 'tforce': 'GTC'}
    ]
    results = ordersMod.submit_limit_orders_to_pool(order_profile_dict)
    # TODO: Withdraw.


# Additional Cases:
# - Withdrawal threshold : Respected, large limit. > max tokens, < 0, change contract after limit hit. Two transactions in one block.
# - Lifetime limit : Respected, large limit. > max tokens, < 0, change contract after limit hit. Two transactions in one block.
# - Decimals  Min/max
# - Create market : (Trade on market)
# - Deposit/Withdrawal
# - Attempt to create market with asset that is enacted but not listed

