import settings
from modules.acctsMod import accountsMod
from modules.govMod import governMod
from settings import *


def get_new_test_asset_symbol():
    return "tUSDC"


def test_propose_new_erc20_token(context, proposer, trader):
    """
    As a user I can submit a new proposal asset to be used in vega (0027-ASSP-001)
    As a user I can vote for an asset proposal. (0027-ASSP-002)
    """
    trader_deposit = 1000000
    trader_pubkey = context["pubkeys"][trader]
    # Workaround while not using VC to generate new tokens.
    with open(settings.ERC20_CONTRACT_ADDRESS_FILE, 'r') as erc20_addr:
        addr_json = json.loads(erc20_addr.read())
    symbol = get_new_test_asset_symbol()
    contract_addr = addr_json.get(symbol).get("Ethereum")
    # erc20_asset = governMod.ERC20Asset(context,
    #                                    name="USDC (local)",
    #                                    sym=symbol,
    #                                    contract_address=contract_addr,
    #                                    withdraw_threshold=1000 * 10 ** 18,
    #                                    lifetime_limit=1000 * 10 ** 18,
    #                                    decimals=5
    #                                    )
    erc20_asset = governMod.ERC20Asset(context,
                                       name="Test Asset",
                                       sym="TEST",
                                       contract_address=None,
                                       withdraw_threshold=1000 * 10 ** 18,
                                       lifetime_limit=1000 * 10 ** 18,
                                       decimals=18
                                       )
    # Create the token in ganache
    erc20_asset.deploy_contract()

    # Create the proposal in vega. Vote.
    erc20_asset.propose(proposer)
    erc20_asset.list_asset(collect_api_bundle=True)
    # Now deposit some tokens for this asset
    balance_before = accountsMod.GetPartyAccountBal(context,
                                                    trader=trader,
                                                    asset=erc20_asset.vega_asset_id,
                                                    )
    erc20_asset.deposit_asset(to_vega_wallet=trader_pubkey,
                              amount=trader_deposit
                              )
    balance_after = accountsMod.GetPartyAccountBal(context,
                                                   trader=trader,
                                                   asset=erc20_asset.vega_asset_id,
                                                   )
    assert balance_after == trader_deposit + balance_before

    import pdb; pdb.set_trace()


def test_create_market_with_erc20_token():
    pass


# Cases:
# - Withdrawal threshold : Respected, large limit. > max tokens, < 0, change contract after limit hit. Two transactions in one block.
# - Lifetime limit : Respected, large limit. > max tokens, < 0, change contract after limit hit. Two transactions in one block.
# - Decimals  Min/max
# - Create market : (Trade on market)
# - Deposit/Withdrawal
# - Attempt to create market with asset that is enacted but not listed

