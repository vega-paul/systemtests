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


@pytest.mark.gql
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
