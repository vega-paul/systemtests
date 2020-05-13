import json
import conftest
import pytest
import grpc
import exceptionHandler
from google.protobuf.json_format import MessageToJson
from google.protobuf.empty_pb2 import Empty
import vega_pb2
import trading_pb2 as trd
import governance_pb2 as gov
import time

MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS77'


def pytest_namespace():
    return {'MarketID_Enacted': None,
            'MarketID_Declined': None,
            'MarketID_Open': None,
            'ProposalID_Enacted': None,
            'ProposalID_Declined': None,
            'ProposalID_Open': None}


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


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.fixture(scope='module', autouse=True)
def create_Test_Proposals(grpc_stub_trd_data,
                          NewMarket_Proposal_Chain_Submission,
                          Vote_Proposal_Chain_Submission,
                          GetIdAssertProposal
                          ):
    pass
    # OPEN
    # ref = conftest.stringRand(15)
    # mrktOpen = conftest.stringRand(25)
    # NewMarket_Proposal_Chain_Submission(
    #     # errMsg='abc',
    #     trader='pt_1',
    #     ref=ref,
    #     marketId=mrktOpen,
    #     stakePcnt=1,
    #     closeTimeOffSec=50000,
    #     enactTimeOffSec=2000000,
    #     validTimeOffSec=1,
    #     name='GBPUSD/AUG20',
    #     ins_id='Crypto/GBPUSD/Futures/Aug20',
    #     ins_code='CRYPTO:GBPUSD/AUG20',
    #     ins_name='Aug 2020 GBP vs USD future',
    #     ins_base='GBP',
    #     ins_quote='USD',
    #     ins_markprice=13000,
    #     f_maturity='2020-08-30T22:59:59Z',
    #     f_asset='VUSD',
    #     eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
    #     eth_evt='price_changed',
    #     eth_val=126000,
    #     sfac_slev=1.1,
    #     sfac_imrg=1.2,
    #     sfac_crel=1.4,
    #     rmod_ravp=0.01,
    #     rmod_tau=0.00011407711613050422,
    #     rmodp_r=0.016,
    #     rmodp_sgm=0.09,
    #     rmodp_mu=0.1,
    #     dec=5
    # )
    # time.sleep(2)
    # req = trd.GetProposalByReferenceRequest(Reference=ref)
    # respObj = grpc_stub_trd_data.GetProposalByReference(req)
    # prop_id = GetIdAssertProposal(resp=respObj,
    #                               ref=ref,
    #                               state='OPEN',
    #                               partyId='pt_1')
    # pytest.MarketID_Open = mrktOpen
    # pytest.ProposalID_Open = prop_id

    # ENACTED
    # ref = conftest.stringRand(15)
    # mrktId = conftest.stringRand(25)
    # print(ref)
    # NewMarket_Proposal_Chain_Submission(
    #     # errMsg='abc',
    #     trader='pt_1',
    #     ref=ref,
    #     marketId=mrktId,
    #     stakePcnt=1,
    #     closeTimeOffSec=5,
    #     enactTimeOffSec=5,
    #     validTimeOffSec=1,
    #     name='GBPUSD/AUG20',
    #     ins_id='Crypto/GBPUSD/Futures/Aug20',
    #     ins_code='CRYPTO:GBPUSD/AUG20',
    #     ins_name='Aug 2020 GBP vs USD future',
    #     ins_base='GBP',
    #     ins_quote='USD',
    #     ins_markprice=13000,
    #     f_maturity='2020-08-30T22:59:59Z',
    #     f_asset='VUSD',
    #     eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
    #     eth_evt='price_changed',
    #     eth_val=126000,
    #     sfac_slev=1.1,
    #     sfac_imrg=1.2,
    #     sfac_crel=1.4,
    #     rmod_ravp=0.01,
    #     rmod_tau=0.00011407711613050422,
    #     rmodp_r=0.016,
    #     rmodp_sgm=0.09,
    #     rmodp_mu=0.1,
    #     dec=5
    # )
    # time.sleep(2)
    # req = trd.GetProposalByReferenceRequest(Reference=ref)
    # respObj = grpc_stub_trd_data.GetProposalByReference(req)
    # prop_id = GetIdAssertProposal(resp=respObj,
    #                               ref=ref,
    #                               state='OPEN',
    #                               partyId='pt_1')
    # Vote_Proposal_Chain_Submission(trader='pt_2',
    #                                propID=prop_id,
    #                                voteYN='Y')
    # time.sleep(10)
    # req = trd.GetProposalByIDRequest(proposalID=prop_id)
    # respObj = grpc_stub_trd_data.GetProposalByID(req)
    # prop_id = GetIdAssertProposal(resp=respObj,
    #                               ref=ref,
    #                               state='ENACTED')
    # pytest.MarketID_Enacted = mrktId
    # pytest.ProposalID_Enacted = prop_id

    # DECLINED
    # ref = conftest.stringRand(15)
    # print(ref)
    # mrktId_dec = conftest.stringRand(25)
    # NewMarket_Proposal_Chain_Submission(
    #     # errMsg='abc',
    #     trader='pt_1',
    #     ref=ref,
    #     marketId=mrktId_dec,
    #     stakePcnt=1,
    #     closeTimeOffSec=5,
    #     enactTimeOffSec=5,
    #     validTimeOffSec=1,
    #     name='GBPUSD/AUG20',
    #     ins_id='Crypto/GBPUSD/Futures/Aug20',
    #     ins_code='CRYPTO:GBPUSD/AUG20',
    #     ins_name='Aug 2020 GBP vs USD future',
    #     ins_base='GBP',
    #     ins_quote='USD',
    #     ins_markprice=13000,
    #     f_maturity='2020-08-30T22:59:59Z',
    #     f_asset='VUSD',
    #     eth_contrId='0x0B484706fdAF3A4F24b2266446B1cb6d648E3cC1',
    #     eth_evt='price_changed',
    #     eth_val=126000,
    #     sfac_slev=1.1,
    #     sfac_imrg=1.2,
    #     sfac_crel=1.4,
    #     rmod_ravp=0.01,
    #     rmod_tau=0.00011407711613050422,
    #     rmodp_r=0.016,
    #     rmodp_sgm=0.09,
    #     rmodp_mu=0.1,
    #     dec=5
    # )
    # time.sleep(2)
    # req = trd.GetProposalByReferenceRequest(Reference=ref)
    # respObj = grpc_stub_trd_data.GetProposalByReference(req)
    # prop_id = GetIdAssertProposal(resp=respObj,
    #                               ref=ref,
    #                               state='OPEN',
    #                               partyId='pt_1')
    # Vote_Proposal_Chain_Submission(trader='pt_2',
    #                                propID=prop_id,
    #                                voteYN='N')
    # time.sleep(10)
    # req = trd.GetProposalByIDRequest(proposalID=prop_id)
    # respObj = grpc_stub_trd_data.GetProposalByID(req)
    # prop_id = GetIdAssertProposal(resp=respObj,
    #                               ref=ref,
    #                               state='DECLINED')
    # pytest.MarketID_Declined = mrktId_dec
    # pytest.ProposalID_Declined = prop_id


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1603")
def test_Vote_Y_Proposal_Passed(grpc_stub_trd_data,
                                NewMarket_Proposal_Chain_Submission,
                                Vote_Proposal_Chain_Submission,
                                GetIdAssertProposal
                                ):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=6,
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='OPEN',
                                  partyId='pt_1')
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=prop_id,
                                   voteYN='Y')
    time.sleep(5)
    req = trd.GetProposalByIDRequest(proposalID=prop_id)
    respObj = grpc_stub_trd_data.GetProposalByID(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='PASSED',
                        )


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_Vote_N_Decline(grpc_stub_trd_data,
                        NewMarket_Proposal_Chain_Submission,
                        Vote_Proposal_Chain_Submission,
                        GetIdAssertProposal
                        ):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='OPEN',
                                  partyId='pt_1')
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=prop_id,
                                   voteYN='N')
    time.sleep(10)
    req = trd.GetProposalByIDRequest(proposalID=prop_id)
    respObj = grpc_stub_trd_data.GetProposalByID(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='DECLINED')

    # time.sleep(30)
    # req = trd.GetProposalByIDRequest(proposalID=prop_id)
    # respObj = grpc_stub_trd_data.GetProposalByID(req)
    # GetIdAssertProposal(resp=respObj,
    #                     ref=ref,
    #                     state='DECLINED')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1604")
def test_Vote_Y_Enacted_Fail(grpc_stub_trd_data,
                             NewMarket_Proposal_Chain_Submission,
                             Vote_Proposal_Chain_Submission,
                             GetIdAssertProposal
                             ):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
        validTimeOffSec=1,
        name='GBPUSD/AUG20',
        ins_id='Crypto/GBPUSD/Futures/Aug20',
        ins_code='CRYPTO:GBPUSD/AUG20',
        ins_name='Aug 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2019-08-30T22:59:59Z',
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='OPEN',
                                  partyId='pt_1')
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=prop_id,
                                   voteYN='Y')
    time.sleep(10)
    req = trd.GetProposalByIDRequest(proposalID=prop_id)
    respObj = grpc_stub_trd_data.GetProposalByID(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='FAILED')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1605")
def test_Vote_YN_Proposal_Draw(grpc_stub_trd_data,
                               NewMarket_Proposal_Chain_Submission,
                               GetIdAssertProposal,
                               Vote_Proposal_Chain_Submission
                               ):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='OPEN',
                                  partyId='pt_1')
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=prop_id,
                                   voteYN='Y')
    Vote_Proposal_Chain_Submission(trader='pt_3',
                                   propID=prop_id,
                                   voteYN='n')
    time.sleep(10)
    req = trd.GetProposalByIDRequest(proposalID=prop_id)
    respObj = grpc_stub_trd_data.GetProposalByID(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='DECLINED')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_Vote_YYN_Proposal_Pass(grpc_stub_trd_data,
                                NewMarket_Proposal_Chain_Submission,
                                GetIdAssertProposal,
                                Vote_Proposal_Chain_Submission
                                ):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=5,
        enactTimeOffSec=5,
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='OPEN',
                                  partyId='pt_1')
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=prop_id,
                                   voteYN='Y')
    Vote_Proposal_Chain_Submission(trader='pt_3',
                                   propID=prop_id,
                                   voteYN='N')
    Vote_Proposal_Chain_Submission(trader='pt_1',
                                   propID=prop_id,
                                   voteYN='Y')
    time.sleep(10)
    req = trd.GetProposalByIDRequest(proposalID=prop_id)
    respObj = grpc_stub_trd_data.GetProposalByID(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='ENACTED')


@pytest.mark.skip(reason="Broken  - works in develop branch")
def test_NewMarketRejectProposal(grpc_stub_trd_data,
                                 GetIdAssertProposal,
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    prop_id = GetIdAssertProposal(resp=respObj,
                                  ref=ref,
                                  state='REJECTED',
                                  partyId='nfg_1')

    req = trd.GetProposalByIDRequest(proposalID=prop_id)
    respObj = grpc_stub_trd_data.GetProposalByID(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='REJECTED')


@pytest.mark.skip(reason="Broken  - works in develop branch")
def test_NewMarketValidProposal(grpc_stub_trd_data,
                                GetIdAssertProposal,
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
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='OPEN',
                        partyId='pt_1')


@pytest.mark.skip(reason="Broken  - works in develop branch")
def test_GetAllProposals(grpc_stub_trd_data):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1604")
@pytest.mark.parametrize("param_req", [gov.Proposal.State.ENACTED,
                                       gov.Proposal.State.OPEN,
                                       gov.Proposal.State.DECLINED,
                                       gov.Proposal.State.REJECTED,
                                       gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetProposalsByState(grpc_stub_trd_data, param_req):
    req = trd.GetProposalsByStateRequest(
    )
    req.state.value = param_req
    resp = grpc_stub_trd_data.GetProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.xfail(reason="https://github.com/vegaprotocol/vega/issues/1604")
@pytest.mark.parametrize("param_req", [gov.Proposal.State.ENACTED,
                                       gov.Proposal.State.OPEN,
                                       gov.Proposal.State.DECLINED,
                                       gov.Proposal.State.REJECTED,
                                       gov.Proposal.State.FAILED],
                         indirect=True)
def test_GetNewMarketProposals(grpc_stub_trd_data, param_req):
    req = trd.GetProposalsByStateRequest(
    )
    req.state.value = param_req
    resp = grpc_stub_trd_data.GetNewMarketProposals(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.skip(reason="Not yet implemented")
def test_GetProposalsByParty(grpc_stub_trd_data):
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_1']
    )
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.skip(reason="Not yet implemented")
def test_GetRejectedProposalsByParty(grpc_stub_trd_data):
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['nfg_1']
    )
    req.state.value = gov.Proposal.State.REJECTED
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.skip(reason="Not yet implemented")
def test_GetOpenProposalsByParty(grpc_stub_trd_data):
    req = trd.GetProposalsByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_1']
    )
    req.state.value = gov.Proposal.State.OPEN
    resp = grpc_stub_trd_data.GetProposalsByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['data']) > 0


@pytest.mark.skip(reason="Depricated")
def test_GetOpenProposals(grpc_stub_trd_data):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetOpenProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    assert len(jsons['data']['proposal']) > 0


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
def test_GetVotesByParty(grpc_stub_trd_data):
    req = trd.GetVotesByPartyRequest(
        partyID=conftest.walletsPubKeys['pt_1']
    )
    resp = grpc_stub_trd_data.GetVotesByParty(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    print(jsons)
    assert len(jsons['votes']) > 0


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


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_Vote_Y_Own_OpenProposal(Vote_Proposal_Chain_Submission,
                                 CheckVoteForProposalId):
    Vote_Proposal_Chain_Submission(trader='pt_1',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_1',
                                  pytest.ProposalID_Open,
                                  'yes')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_Vote_Y_OpenProposal(CheckVoteForProposalId,
                             Vote_Proposal_Chain_Submission):
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='Y')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_2',
                                  pytest.ProposalID_Open,
                                  'yes')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_Vote_N_OpenProposal(CheckVoteForProposalId,
                             Vote_Proposal_Chain_Submission):
    Vote_Proposal_Chain_Submission(trader='pt_3',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='N')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_3',
                                  pytest.ProposalID_Open,
                                  'no')


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_VoteRejectProposal(grpc_stub_trd_data,
                            Vote_Proposal_Chain_Submission):
    gpe = Empty()
    resp = grpc_stub_trd_data.GetProposals(gpe)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    rejPropId = None
    for i in range(0, len(jsons['data'])):
        if jsons['data'][i]['proposal']['state'] == 'REJECTED':
            rejPropId = jsons['data'][i]['proposal']['ID']
    if rejPropId:
        Vote_Proposal_Chain_Submission(trader='pt_4',
                                       propID=rejPropId,
                                       voteYN='N')
        time.sleep(2)
        req = trd.GetProposalByIDRequest(proposalID=rejPropId)
        resp = grpc_stub_trd_data.GetProposalByID(req)
        jsons = json.loads(
            MessageToJson(resp, including_default_value_fields=True))
        if 'no' in jsons:
            assert jsons['no'] == []
        else:
            assert False, "There is no 'No' vote for proposal"


@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_VoteBoth_Y_N_Open(CheckVoteForProposalId,
                           Vote_Proposal_Chain_Submission):
    Vote_Proposal_Chain_Submission(trader='pt_4',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='Y')
    time.sleep(2)
    Vote_Proposal_Chain_Submission(trader='pt_4',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='N')
    time.sleep(2)
    assert CheckVoteForProposalId('pt_4',
                                  pytest.ProposalID_Open,
                                  'no')
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Open,
                                      'yes')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.skip(reason="https://github.com/vegaprotocol/vega/issues/1635")
def test_VoteTwice_Y_SameUser(grpc_stub_trd_data,
                              Vote_Proposal_Chain_Submission):
    Vote_Proposal_Chain_Submission(trader='pt_5',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='Y')
    time.sleep(2)
    Vote_Proposal_Chain_Submission(trader='pt_5',
                                   propID=pytest.ProposalID_Open,
                                   voteYN='Y')
    time.sleep(2)
    req = trd.GetProposalByIDRequest(proposalID=pytest.ProposalID_Open)
    resp = grpc_stub_trd_data.GetProposalByID(req)
    jsons = json.loads(
        MessageToJson(resp, including_default_value_fields=True))
    voteCnt = 0
    print(jsons)
    vl = [x for x in jsons if jsons[x] == 'yes']
    if vl:
        for j in range(0, len(jsons['yes'])):
            if jsons['yes'][j]['partyID'] == \
                    conftest.walletsPubKeys['pt_5'] and \
                    jsons['yes'][j]['proposalID'] \
                    == pytest.ProposalID_Open and \
                    jsons['yes'][j]['value'] == 'YES':
                voteCnt += 1
    assert voteCnt == 1, "Double votes should count as 1"


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_VoteInvalidProposalID(grpc_stub_trd_data,
                               Vote_Proposal_Chain_Submission):
    invPropId = 'P9999999999-9999999999'
    Vote_Proposal_Chain_Submission(trader='pt_2',
                                   propID=invPropId,
                                   voteYN='Y')
    time.sleep(2)
    req = trd.GetProposalByIDRequest(proposalID=invPropId)
    try:
        grpc_stub_trd_data.GetProposalByID(req)
        assert False, "GetProposalByID - not thrown Exception"
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.INTERNAL:
            exceptionHandler.get_status_metadata(e)
        elif e.code() == grpc.StatusCode.UNKNOWN:
            assert 'proposal not found' in str(e)


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_VoteEnactedMarket(CheckVoteForProposalId,
                           Vote_Proposal_Chain_Submission):
    Vote_Proposal_Chain_Submission(trader='pt_4',
                                   propID=pytest.ProposalID_Enacted,
                                   voteYN='Y')
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_4',
                                      pytest.ProposalID_Enacted,
                                      'yes')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_VoteDeclinedMarket(CheckVoteForProposalId,
                            Vote_Proposal_Chain_Submission):
    Vote_Proposal_Chain_Submission(trader='pt_5',
                                   propID=pytest.ProposalID_Declined,
                                   voteYN='Y')
    time.sleep(2)
    assert not CheckVoteForProposalId('pt_5',
                                      pytest.ProposalID_Declined,
                                      'yes')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_NewMarketClosedProposal(grpc_stub_trd_data,
                                 GetIdAssertProposal,
                                 NewMarket_Proposal_Chain_Submission):
    ref = conftest.stringRand(15)
    print(ref)
    NewMarket_Proposal_Chain_Submission(
        # errMsg='abc',
        trader='pt_1',
        ref=ref,
        marketId=conftest.stringRand(25),
        stakePcnt=1,
        closeTimeOffSec=5,
        enactTimeOffSec=2000000,
        validTimeOffSec=1,
        name='GBPUSD/NOV20',
        ins_id='Crypto/GBPUSD/Futures/NOV20',
        ins_code='CRYPTO:GBPUSD/NOV20',
        ins_name='NOV 2020 GBP vs USD future',
        ins_base='GBP',
        ins_quote='USD',
        ins_markprice=13000,
        f_maturity='2020-11-30T22:59:59Z',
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
    time.sleep(6)
    req = trd.GetProposalByReferenceRequest(Reference=ref)
    respObj = grpc_stub_trd_data.GetProposalByReference(req)
    GetIdAssertProposal(resp=respObj,
                        ref=ref,
                        state='DECLINED',
                        partyId='pt_1')


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
@pytest.mark.xfail(reason='https://github.com/vegaprotocol/vega/issues/1606')
def test_SubmitEnactedGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Enacted,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=pytest.MarketID_Enacted,
                              trader='pt_2',
                              size=21,
                              price=22, status=vega_pb2.Order.Status.Active,
                              ordRef=ord_ref_1,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_SubmitDeclMrktGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Declined,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=pytest.MarketID_Declined,
                              trader='pt_2',
                              size=21,
                              price=22, status=vega_pb2.Order.Status.Rejected,
                              ordRef=ord_ref_1,
                              reason=vega_pb2.OrderError.INVALID_MARKET_ID,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None


@pytest.mark.skip(reason="Configure governance/config.go minClose = 5")
def test_SubmitMrktOpenGTCOrder(CheckOrderOnStream, Limit_Order_Submit):
    ord_ref_1 = Limit_Order_Submit(market=pytest.MarketID_Open,
                                   size=21,
                                   price=22,
                                   side='Buy',
                                   trader='pt_2',
                                   tforce=vega_pb2.Order.TimeInForce.GTC)
    assert CheckOrderOnStream(market=pytest.MarketID_Open,
                              trader='pt_2',
                              size=21,
                              price=22, status=vega_pb2.Order.Status.Rejected,
                              ordRef=ord_ref_1,
                              reason=vega_pb2.OrderError.INVALID_MARKET_ID,
                              tforce=vega_pb2.Order.TimeInForce.GTC,
                              ordtype=vega_pb2.Order.Type.LIMIT) is not None
