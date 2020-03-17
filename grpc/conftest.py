import os
import pytest
import grpc
import sys

#def pytest_generate_tests(metafunc):
#    os.environ['TEST_ENV'] = '127.0.0.1'
tenv = '127.0.0.1'
#tenv = 'n04.d.vega.xyz'
grpc_env = tenv + ':3002'
wallet_serv_env = tenv + ':1789'
if tenv == '127.0.0.1':
   token_fetch_url = 'http://' + wallet_serv_env + '/api/v1/auth/token'
   pub_key_fetch_url = 'http://' + wallet_serv_env + 'api/v1/keys'
else:
    token_fetch_url = 'https://wallet.d.vega.xyz/api/v1/auth/token'
    pub_key_fetch_url = 'https://wallet.d.vega.xyz/api/v1/wallets'


#curl -s -XPOST -d '{ "wallet": "george_wallet","passphrase":"Password1$"}' https://wallet.d.vega.xyz/api/v1/auth/token
#curl -s -XPOST -d '{ "wallet": "tt1_wallet","passphrase":"Password1$"}' https://wallet.d.vega.xyz/api/v1/wallets
#https://gitlab.com/vega-protocol/devops-infra/-/blob/master/doc/vega_environments.md

@pytest.fixture(scope='module')
def grpc_channel():

    channel = grpc.insecure_channel(grpc_env)
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        sys.exit('Error connecting to server')
    yield channel

@pytest.fixture(scope='module')
def grpc_stub_trd_data( grpc_channel):
    from trading_pb2_grpc import trading_dataStub
    return trading_dataStub(grpc_channel)


@pytest.fixture(scope='module')
def grpc_stub_trd(grpc_channel):
    from trading_pb2_grpc import tradingStub
    return tradingStub(grpc_channel)
