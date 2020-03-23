import grpc
import pytest
import sys
import os
import time

ENVS = {
    "devnet": {
        "grpc_node": "geo.d.vega.xyz:3002",
        "authv1server": "https://auth.d.vega.xyz",
        "authv2server": "https://wallet.d.vega.xyz"
    },
    "local": {
        "grpc_node": "127.0.0.1:3002",
        "authv1server": "http://127.0.0.1:12345",
        "authv2server": "http://127.0.0.1:1789"
    }
}

ENV = "local"

@pytest.fixture(scope='module',autouse=True)
def vega_tendermint_start_up():
    os.system('rm -rf "$HOME/.vega/"*store')
    os.system('/home/djordje/go/bin/vega node &')
    os.system('/home/djordje/tendermint/tendermint_v.0.32.9 unsafe_reset_all')
    os.system('/home/djordje/tendermint/tendermint_v.0.32.9 node &')
    time.sleep(10)
    yield
    os.system('pkill vega')
    os.system('pkill tendermint_v.0.32.9')



@pytest.fixture(scope='module')
def grpc_channel():
    channel = grpc.insecure_channel(ENVS[ENV]["grpc_node"])
    try:
        grpc.channel_ready_future(channel).result(timeout=10)
    except grpc.FutureTimeoutError:
        sys.exit('Error connecting to server')
    yield channel


@pytest.fixture(scope='module')
def grpc_stub_trd_data(grpc_channel):
    from trading_pb2_grpc import trading_dataStub
    return trading_dataStub(grpc_channel)


@pytest.fixture(scope='module')
def grpc_stub_trd(grpc_channel):
    from trading_pb2_grpc import tradingStub
    return tradingStub(grpc_channel)


@pytest.fixture(scope='module')
def testuser1():
    return "testusernumberone"
