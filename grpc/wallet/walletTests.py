import conftest
import pytest
import vega_pb2
import trading_pb2 as trd

vt_req = trd.VegaTimeResponse()


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['wt_1']):
    for trader in traders:
        token = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=token,
                                               amount=1)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert str(response).rstrip('\n') == "submitted: true"
        conftest.tradersTokenDict[trader] = token


def test_Wallet_Login_Fail(wallet_create_auth):
    wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    r = wcli.login('wt_1', conftest.bad_pass)
    assert r.status_code == 403
