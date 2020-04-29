import json
import conftest
import pytest
import grpc
import exceptionHandler
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
import vega_pb2
import trading_pb2 as trd
import time

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS77'


@pytest.fixture(scope='module', autouse=True)
def createWallets_topUpAccounts(grpc_stub_trd,
                                wallet_create_auth,
                                traders=['pt_1',
                                         'pt_2',
                                         'pt_3',
                                         'pt_4',
                                         'pt_5']):
    for trader in traders:
        pubKey = wallet_create_auth(trader, conftest.good_pass)
        req = trd.NotifyTraderAccountRequest(
            notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                               amount=10000000)
        )
        response = grpc_stub_trd.NotifyTraderAccount(req)
        assert response.submitted
        conftest.walletsPubKeys[trader] = pubKey
        print(trader, " - ", pubKey)
    pubKey = wallet_create_auth('nfg_1', conftest.good_pass)
    req = trd.NotifyTraderAccountRequest(
        notif=vega_pb2.NotifyTraderAccount(traderID=pubKey,
                                           amount=0)
    )
    response = grpc_stub_trd.NotifyTraderAccount(req)
    assert (str(response).rstrip('\n') == "submitted: true")
    conftest.walletsPubKeys['nfg_1'] = pubKey
    print('nfg_1', " - ", pubKey)


def test_NewMarketRejectProposal(grpc_stub_trd_data,
                                 NewMarket_Proposal_Chain_Submission):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        trader='nfg_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=3,
        enactTimeOffSec=300,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=130000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    # tags = []
    # tags.extend(['asset_class:fx/crypto', 'product:futures'])
    # request = trd.PrepareProposalRequest(
    #     partyID=conftest.walletsPubKeys['pt_1'],
    #     reference=conftest.stringRand(10),
    #     proposal=gov.ProposalTerms(
    #         closingTimestamp=AddSecsToVegaTime(3),
    #         enactmentTimestamp=AddSecsToVegaTime(300),
    #         minParticipationStake=1,
    #         validationTimestamp=AddSecsToVegaTime(1),
    #         newMarket=gov.NewMarket(
    #             changes=mrkt.Market(
    #             id=MarketID,
    #             name='GBPUSD/AUG20',
    #             tradableInstrument=mrkt.TradableInstrument(
    #             instrument=mrkt.Instrument(
    #             id='Crypto/GBPUSD/Futures/Aug20',
    #             code='CRYPTO:GBPUSD/AUG20',
    #             name='Aug 2020 GBP vs USD future',
    #              baseName='GBP',
    #             quoteName='USD',
    #             metadata=mrkt.InstrumentMetadata(
    #             tags=tags),
    #             initialMarkPrice=130000,
    #             future=mrkt.Future(maturity='2020-08-30T22:59:59Z',
    #              asset='VUSD',
    #             ethereumEvent=mrkt.EthereumEvent(
    #             contractID='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
    #             event='price_changed',
    #                  value=126000))),
    #                marginCalculator=mrkt.MarginCalculator(
    #               scalingFactors=mrkt.ScalingFactors(searchLevel=1.1,
    #                initialMargin=1.2,
    #               collateralRelease=1.4)),
    #              logNormalRiskModel=mrkt.LogNormalRiskModel(riskAversionParameter=0.01,
    #               tau=0.00011407711613050422,
    #               params=mrkt.LogNormalModelParams(
    #               r=0.016,
    #               sigma=0.09,
    #               mu=0.1))),
    #              decimalPlaces=5,
    #              continuous=mrkt.ContinuousTrading(tickSize=1))
    #
    #         )))
    # # with pytest.raises(ValueError) as e_info:
    # #     try:
    # #         print(request)
    # #         print(type(request))
    # #         grpc_stub_trd.PrepareProposal(request)
    # #     except grpc.RpcError as e:
    # #         if e.code() == grpc.StatusCode.INTERNAL:
    # #             st, metadata = exceptionHandler.get_status_metadata(e)
    # #         else:
    # #             raise e
    # #     except Exception as e:
    # #         raise e
    # # assert "abc" in str(e_info.value)
    # print(request)
    # response = grpc_stub_trd.PrepareProposal(request)
    # jsons = json.loads(
    #     MessageToJson(response, including_default_value_fields=True))
    # assert jsons['blob'] != ''
    #
    # wcli = conftest.WalletClient(conftest.ENVS[conftest.ENV]["authv2server"])
    # wcli.login('pt_1', conftest.good_pass)
    # resp = wcli.signtx(base64.b64encode(response.blob).decode("ascii"),
    #                    conftest.walletsPubKeys['pt_1'])
    # if 'signedTx' in resp.json():
    #     signed_tnx = resp.json()["signedTx"]
    #     req = trd.SubmitTransactionRequest(
    #         tx=vega_pb2.SignedBundle(
    #             data=base64.b64decode(signed_tnx.get("data")),
    #             sig=base64.b64decode(signed_tnx.get("sig")),
    #             pubKey=binascii.unhexlify(
    #                 conftest.walletsPubKeys['pt_1'])
    #         ))
    #     resp = grpc_stub_trd.SubmitTransaction(req)
    #     jsons = json.loads(
    #         MessageToJson(resp, including_default_value_fields=True))
    #     print(jsons)
    #     assert jsons.get('success') == True
    time.sleep(2)
    req = trd.GetProposalByReferenceRequest(Reference=ref)
    resp = grpc_stub_trd_data.GetProposalByReference(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert jsons['proposal']['reference'] == ref
    assert jsons['proposal']['state'] == 'REJECTED'
    assert jsons['proposal']['ID'] != ''
    assert jsons['proposal']['partyID'] == conftest.walletsPubKeys['nfg_1']

    req = trd.GetProposalByIDRequest(ID=jsons['proposal']['ID'])
    resp = grpc_stub_trd_data.GetProposalByID(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert jsons['proposal']['reference'] == ref
    assert jsons['proposal']['state'] == 'REJECTED'


def test_NewMarketValidProposal(grpc_stub_trd_data,
                                # Exception_NewMarket_Proposal):
                                NewMarket_Proposal_Chain_Submission):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=500000,
        enactTimeOffSec=2000000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    time.sleep(2)
    req = trd.GetProposalByReferenceRequest(Reference=ref)
    resp = grpc_stub_trd_data.GetProposalByReference(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert jsons['proposal']['reference'] == ref
    assert jsons['proposal']['state'] == 'OPEN'
    assert jsons['proposal']['ID'] != ''
    assert jsons['proposal']['partyID'] == conftest.walletsPubKeys['pt_1']


def test_GetAllProposals(grpc_stub_trd_data):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['proposals']) > 0


def test_GetOpenProposals(grpc_stub_trd_data):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons['proposals']) > 0


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1591")
def test_NewMarketInValidStake(grpc_stub_trd_data,
                               Exception_NewMarket_Proposal):
    ref = conftest.stringRand(15)
    print(ref)
    Exception_NewMarket_Proposal(
        errMsg='invalid stake',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=110,
        closeTimeOffSec=500000,
        enactTimeOffSec=2000000,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-08-30T22:59:59Z',
        f_asset='VUSD',
        eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
        eth_evt='price_changed',
        eth_val=126000,
        sfac_slev=1.1,
        sfac_imrg=1.2,
        sfac_crel=1.4,
        rmod_ravp=0.01,
        rmod_tau=0.00011407711613050422,
        rmodp_r=0.016,
        rmodp_sgm=0.09,
        rmodp_mu=0.1,
        dec=5
    )
    time.sleep(2)
    req = trd.GetProposalByReferenceRequest(Reference=ref)
    resp = grpc_stub_trd_data.GetProposalByReference(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)


def test_Vote_Y_Own_OpenProposal(grpc_stub_trd_data,
                                 Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    openPropId = None
    for i in range(0, len(jsons['proposals'])):
        print(jsons['proposals'][i])
        if jsons['proposals'][i]['proposal']['state'] == 'OPEN':
            openPropId = jsons['proposals'][i]['proposal']['ID']
    if openPropId:
        Vote_Proposal_Chain_Submission(trader='pt_1',
                                       propID=openPropId,
                                       voteYN='Y')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(ID=openPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        voteCheck = False
        for j in range(0, len(jsons['yes'])):
            if jsons['yes'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_1'] and \
                    jsons['yes'][j]['proposalID'] == openPropId and \
                    jsons['yes'][j]['value'] == 'YES':
                voteCheck = True
        assert voteCheck


def test_Vote_Y_OpenProposal(grpc_stub_trd_data,
                             Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    openPropId = None
    for i in range(0, len(jsons['proposals'])):
        print(jsons['proposals'][i])
        if jsons['proposals'][i]['proposal']['state'] == 'OPEN':
            openPropId = jsons['proposals'][i]['proposal']['ID']
    if openPropId:
        Vote_Proposal_Chain_Submission(trader='pt_2',
                                       propID=openPropId,
                                       voteYN='Y')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(ID=openPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        voteCheck = False
        for j in range(0, len(jsons['yes'])):
            if jsons['yes'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_2'] and \
                    jsons['yes'][j]['proposalID'] == openPropId and \
                    jsons['yes'][j]['value'] == 'YES':
                voteCheck = True
        assert voteCheck


def test_Vote_N_OpenProposal(grpc_stub_trd_data,
                             Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    openPropId = None
    for i in range(0, len(jsons['proposals'])):
        if jsons['proposals'][i]['proposal']['state'] == 'OPEN':
            openPropId = jsons['proposals'][i]['proposal']['ID']
    if openPropId:
        Vote_Proposal_Chain_Submission(trader='pt_3',
                                       propID=openPropId,
                                       voteYN='N')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(ID=openPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        voteCheck = False
        for j in range(0, len(jsons['no'])):
            if jsons['no'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_3'] and \
                    jsons['no'][j]['proposalID'] == openPropId and \
                    jsons['no'][j]['value'] == 'NO':
                voteCheck = True
        assert voteCheck


def test_VoteRejectProposal(grpc_stub_trd_data,
                            Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    rejPropId = None
    for i in range(0, len(jsons['proposals'])):
        if jsons['proposals'][i]['proposal']['state'] == 'REJECTED':
            rejPropId = jsons['proposals'][i]['proposal']['ID']
    if rejPropId:
        Vote_Proposal_Chain_Submission(trader='pt_4',
                                       propID=rejPropId,
                                       voteYN='N')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(ID=rejPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        assert jsons['no'] == []


def test_VoteBoth_Y_N_Open(grpc_stub_trd_data,
                           Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    openPropId = None
    for i in range(0, len(jsons['proposals'])):
        print(jsons['proposals'][i])
        if jsons['proposals'][i]['proposal']['state'] == 'OPEN':
            openPropId = jsons['proposals'][i]['proposal']['ID']
    if openPropId:
        Vote_Proposal_Chain_Submission(trader='pt_4',
                                       propID=openPropId,
                                       voteYN='Y')
        time.sleep(2)
        Vote_Proposal_Chain_Submission(trader='pt_4',
                                       propID=openPropId,
                                       voteYN='N')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(ID=openPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        voteCheck = False
        for j in range(0, len(jsons['no'])):
            if jsons['no'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_4'] and \
                    jsons['no'][j]['proposalID'] == openPropId and \
                    jsons['no'][j]['value'] == 'NO':
                voteCheck = True
        assert voteCheck
        voteCheck = True
        for j in range(0, len(jsons['yes'])):
            if jsons['yes'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_4'] and \
                    jsons['yes'][j]['proposalID'] == openPropId and \
                    jsons['yes'][j]['value'] == 'YES':
                voteCheck = False
        assert voteCheck


def test_VoteTwice_Y_SameUser(grpc_stub_trd_data,
                              Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    openPropId = None
    for i in range(0, len(jsons['proposals'])):
        print(jsons['proposals'][i])
        if jsons['proposals'][i]['proposal']['state'] == 'OPEN':
            openPropId = jsons['proposals'][i]['proposal']['ID']
    if openPropId:
        Vote_Proposal_Chain_Submission(trader='pt_5',
                                       propID=openPropId,
                                       voteYN='Y')
        time.sleep(2)
        Vote_Proposal_Chain_Submission(trader='pt_5',
                                       propID=openPropId,
                                       voteYN='Y')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(ID=openPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        voteCnt = 0
        for j in range(0, len(jsons['yes'])):
            if jsons['yes'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_5'] and \
                    jsons['yes'][j]['proposalID'] == openPropId and \
                    jsons['yes'][j]['value'] == 'YES':
                voteCnt += 1
        assert voteCnt == 1


def test_VoteInvalidProposalID(grpc_stub_trd_data,
                               Vote_Proposal_Chain_Submission):
    invPropId = 'P9999999999-9999999999'
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=invPropId,
                                   voteYN='Y')
    time.sleep(2)
    req = trd.GetProposalByIDRequest(ID=invPropId)
    try:
        grpc_stub_trd_data.GetProposalByID(req)
        assert False, "GetProposalByID - not thrown Exception"
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        elif e.code() == grpc.StatusCode.UNKNOWN:
            assert 'proposal not found' in str(e)
