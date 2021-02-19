import json
import requests
import time
import pytest
from CoreTesting import conftest


def test_Assets():
    """
    Checks that assets graphQl schema
    has the correct structure.
    """
    query = """{
        assets
        {
        id
        name
        symbol
        source
        {
          ... on BuiltinAsset {
            name
        symbol
            totalSupply
        decimals
          }
          ... on ERC20 {
            contractAddress
          }
        }
        totalSupply
        decimals
        }
    }
    """
    r = requests.post(
        conftest.ENVS[conftest.ENV]['gql_node'], json={'query': query})
    json_data = json.loads(r.text)
    # print(json_data)
    for asset in json_data['data'].get('assets'):
        if asset:
            assert 'id' in asset, asset
            assert 'name' in asset, asset
            assert 'symbol' in asset, asset
            assert 'totalSupply' in asset, asset
            assert 'decimals' in asset, asset
            if 'contractAddress' not in asset['source']:
                assert 'name' in asset['source'], asset
                assert 'symbol' in asset['source'], asset
                assert 'totalSupply' in asset['source'], asset
                assert 'decimals' in asset['source'], asset
        else:
            assert False, 'No assets from GraphQL query'


def test_Markets_Accounts():
    """
    Checks that markets graphQl schema
    has all of the accounts.
    """
    query = """
    {
    markets
    {
    accounts {
    type
    asset {
    id
        infrastructureFeeAccount{
          balance
        }
      }
      balance
    }
    id
    name
  }
    }
    """

    r = requests.post(
        conftest.ENVS[conftest.ENV]['gql_node'], json={'query': query})
    json_data = json.loads(r.text)
    # print(json_data)
    for market in json_data['data'].get('markets'):
        if market:
            assert 'id' in market
            assert 'name' in market
            for account in market['accounts']:
                assert 'type' in account
                assert 'asset' in account
                assert 'id' in account['asset']
                assert 'infrastructureFeeAccount' in account['asset']
                assert 'balance' in account
                assert 'FeeLiquidity' in account['type'] or \
                       'Insurance' in account['type']
        else:
            assert False, 'No assets from GraphQL query'


def test_NewMarketProposal(
        wallet_create_auth, GetRandomBuiltInAssetId,
        DepositAsset, prepare_submit_new_market_proposal,
        rest_sign_submit_tnx, subscribe_proposals,
        prepare_submit_vote, get_proposal_by_ref):
    """
    Submits, votes and enacts new market proposal via Rest/GraphQL
    """
    assetId = GetRandomBuiltInAssetId()
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=conftest.walletsPubKeys[ref],
                 assetId='VOTE',
                 amount=200)
    prepare_submit_new_market_proposal(ref, pubKey, assetId)
    time.sleep(3)
    r = get_proposal_by_ref(ref)
    assert r.json()['data']['proposal']['state'] == 'Open'
    pid = r.json()['data']['proposal']['id']
    prepare_submit_vote(ref, "YES", pubKey, pid)
    subscribe_proposals()
    time.sleep(2)
    r = get_proposal_by_ref(ref)
    assert r.json()['data']['proposal']['state'] == 'Enacted'


@pytest.mark.lp
def test_LiquidityProvisionSubmission(
        wallet_create_auth, GetRandomBuiltInAssetId,
        DepositAsset, prepare_submit_new_market_proposal,
        rest_sign_submit_tnx, subscribe_proposals, prepare_submit_lp,
        prepare_submit_vote, get_proposal_by_ref, GetLiqProvOrders):
    """
    Submits, votes and enacts new market proposal via Rest/GraphQL
    """
    # assetId = GetRandomBuiltInAssetId()
    # print(assetId)
    # ref = conftest.stringRand(15)
    # pubKey = wallet_create_auth(ref, conftest.good_pass)
    # print(pubKey)
    # conftest.walletsPubKeys[ref] = pubKey
    # DepositAsset(partyId=ref,
    #              pubKey=conftest.walletsPubKeys[ref],
    #              assetId="f4ccc942cda2487fd9e04accb2c2dd149bca589b2f06804d084fd51da4c5eda7",
    #              amount=20000000)
    # DepositAsset(partyId=ref,
    #              pubKey=conftest.walletsPubKeys[ref],
    #              assetId='VOTE',
    #              amount=200)
    # prepare_submit_new_market_proposal(ref, pubKey, assetId)
    # time.sleep(3)
    # r = get_proposal_by_ref(ref)
    # assert r.json()['data']['proposal']['state'] == 'Open'
    # pid = r.json()['data']['proposal']['id']
    # prepare_submit_lp(ref, None, None, None)
    rurl = conftest.ENVS[conftest.ENV]['rest_url'] + '/liquidity-provisions/party/9d6a6ae24caa2ccf90b12ae5fdeb7cd5825e95b66a61f927ac617b754573b643/market/9d6a6ae24caa2ccf90b12ae5fdeb7cd5825e95b66a61f927ac617b754573b643'
    r = requests.post(
        rurl)
    print(r.json())
    # lp = GetLiqProvOrders(partyId=ref, marketId="34783f0a621b617b1dfb1b8fd22eebf1c7d86c8124bbaf0fe6f50b39aaa29405")
    # print(lp)
    # prepare_submit_vote(ref, "YES", pubKey, pid)
    # subscribe_proposals()
    # time.sleep(2)
    # r = get_proposal_by_ref(ref)
    # assert r.json()['data']['proposal']['state'] == 'Enacted'

