# import grpc
# import json
# import pytest
# import asyncio
# import time
#
# from google.protobuf.empty_pb2 import Empty
# from google.protobuf.json_format import MessageToJson
# from grpcTesting.modules.walletMod import walletsMod as Wallet
# from concurrent.futures import ThreadPoolExecutor
#
# from grpcTesting import conftest, exceptionHandler
# from proto import (
#     vega
# )
# from proto.api import trading as trd
#
# MarketID = 'VHSRA2G5MDFKREFJ5TOAGHZBBDGCYS77'
#
#
# @pytest.fixture(scope='module', autouse=True)
# @pytest.mark.asyncio
# async def create_Test_Assets(grpc_stub_trd_data,
#                                 NewMarket_Proposal_Chain_Submission,
#                                 Vote_Proposal_Chain_Submission,
#                                 GetIdAssertProposal,
#                                 Vote_Registered_Proposal
#                                 ):
#     pass
#     # OPEN
#     ref = conftest.stringRand(15)
#     print(ref)
#
#     # pprops = await asyncio.get_event_loop(). \
#     #     run_in_executor(_executor,
#     #                     party_proposals_sub,
#     #                     conftest.walletsPubKeys['pt_1'],
#     #                     grpc_stub_trd_data)
#
#     NewMarket_Proposal_Chain_Submission(
#         # errMsg='abc',
#         trader='pt_1',
#         ref=ref,
#         tickSize=1,
#         closeTimeOffSec=500000,
#         enactTimeOffSec=860000,
#         validTimeOffSec=1,
#         ins_code='CRYPTO:GBPUSD/AUG20',
#         ins_name='Aug 2020 GBP vs USD future',
#         ins_base='GBP',
#         ins_quote='USD',
#         f_maturity='2020-08-30T22:59:59Z',
#         f_asset='VUSD',
#         rmod_ravp=0.01,
#         rmod_tau=0.00011407711613050422,
#         rmodp_r=0.016,
#         rmodp_sgm=0.09,
#         rmodp_mu=0.1,
#         dec=5
#     )
#
#
#     # prop_id = GetIdAssertProposal(
#     #     stream=pprops,
#     #     ref=ref,
#     #     state='Open',
#     #     partyId='pt_1')
#     # # print(prop_id)
#     # # print(dir(prop_id))
#     # pytest.MarketID_Open = prop_id
#     # pytest.ProposalID_Open = prop_id
