import json
import requests
import time
import pytest
from CoreTesting import conftest

traders = []
for n in range(2):
    traders.append(conftest.stringRand(10))


@pytest.fixture(scope='module', autouse=True)
@pytest.mark.asyncio
async def setup_AccountsMarketAsset(
        rp_logger, grpc_stub_trd_data, Limit_Order_Submit,
        wallet_create_auth, CheckMarketData,
        NewBuiltInAsset_Proposal_Chain_Submission,
        NewMarket, GetActiveNetworkOrder,
        GetFeeFactorForMarket, DepositAsset,
        Vote_Proposal_Chain_Submission,
        NewMarket_Proposal_Chain_Submission,
        NewAsset, Vote_Registered_Proposal,
        CheckFinalProposalState, EBusCheckAuctionEnd):

    for trader in traders[:3]:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId='VOTE',
                     amount=1000)
        print(trader, "- ", pubKey)
        # ENACTED Asset
    pytest.AssetID_Enacted = await NewAsset(traders[0], traders[1])
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        DepositAsset(partyId=trader,
                     pubKey=pubKey,
                     assetId=pytest.AssetID_Enacted,
                     amount=50000000)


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


@pytest.mark.skip("no schema for oracle implemented by Valentin")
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
    assert r.json()['data']['proposal']['state'] == 'Passed'


@pytest.mark.skip("no schema for oracle implemented by Valentin")
def test_LiquidityProvisionSubmission(
        wallet_create_auth, EndOpenAuction, GetLPResponseData,
        DepositAsset, prepare_submit_new_market_proposal,
        rest_sign_submit_tnx, subscribe_proposals, prepare_submit_lp,
        prepare_submit_vote, get_proposal_by_ref, GetLiqProvOrders):
    """
    Makes LP submission to the newly created market.
    """
    ref = conftest.stringRand(15)
    pubKey = wallet_create_auth(ref, conftest.good_pass)
    conftest.walletsPubKeys[ref] = pubKey
    DepositAsset(partyId=ref,
                 pubKey=conftest.walletsPubKeys[ref],
                 assetId=pytest.AssetID_Enacted,
                 amount=2000000)
    DepositAsset(partyId=ref,
                 pubKey=conftest.walletsPubKeys[ref],
                 assetId='VOTE',
                 amount=100)
    prepare_submit_new_market_proposal(ref, pubKey, pytest.AssetID_Enacted)
    time.sleep(3)
    r = get_proposal_by_ref(ref)
    assert r.json()['data']['proposal']['state'] == 'Open'
    pid = r.json()['data']['proposal']['id']
    prepare_submit_vote(ref, "YES", pubKey, pid)
    buys = {"ref": "PEGGED_REFERENCE_BEST_BID", "prop": "2", "off": "-10"}
    sells = {"ref": "PEGGED_REFERENCE_BEST_ASK", "prop": "5", "off": "10"}
    prepare_submit_lp(ref, marketId=pid, amount="150000", fee="0.1",
                      buys=buys, sells=sells)

    print(pid)
    time.sleep(7)
    # r = get_proposal_by_ref(ref)
    # assert r.json()['data']['proposal']['state'] == 'Passed'
    EndOpenAuction(pid, traders)
    time.sleep(3)
    lp = GetLiqProvOrders(partyId=ref, marketId=pid)
    print(lp)
    lpdict = GetLPResponseData(lp)
    assert '' not in lpdict.get('sells')
    assert conftest.liqProvisionDict.get('Active')['Name'] in \
           lpdict.get('status')
    assert '' not in lpdict.get('buys')
