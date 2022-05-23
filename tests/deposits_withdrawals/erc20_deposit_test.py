import pytest
from modules.smartContractsMod import contractMod
from modules.utils import utils
import logging


@pytest.mark.smoke
@pytest.mark.full
def test_ERC20_DepositWithdrawal_RoundTrip(context):
    """
    ERC20 Deposit - mints ERC20 token if needed and deposits using bridge contact
    to a vega wallet
    Then withdraw token from vega wallet back through ERC20 bridge to ethereum
    """
    token_instance = contractMod.contract_info()['token'][0]
    trader, pubkey = utils.setup_quick_user(context)
    trader_eth = contractMod.get_eth_accounts()[8]
    amount_to_mint = 10
    deposit_logs = contractMod.erc20_deposits(context,
                                              trader,
                                              trader_eth,
                                              amount_to_mint)
    assert isinstance(deposit_logs['txn_hash'], str)
    assert deposit_logs['eth_token_balance'] == 0

    """
    ERC20 Withdrawal from Vega network to Ethereum
    """
    # withdrawing to a different eth account than the original deposit
    trader_eth = contractMod.get_eth_accounts()[9]
    withdrawal_logs = contractMod.erc20_withdrawals(context,
                                                    trader,
                                                    trader_eth,
                                                    amount_to_mint)
    assert isinstance(withdrawal_logs['txn_hash'], str)
    assert withdrawal_logs['amount'] == contractMod.erc20_token_formatter(token_instance, amount_to_mint)
    logging.info("ERC20 Deposit and Withdrawal via ERC20 bridge successful")
    return
