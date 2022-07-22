# from vegaapiclient.generated.data_node.api.v1 import trading_data as trd, trading_data_grpc
# from vegaapiclient.generated.data_node.api.v2 import trading_data as trd_v2, trading_data_grpc as trading_data_grpc_v2
# from vegaapiclient.generated.vega.api.v1 import core as trd_svc, core_grpc as trading_grpc, corestate_grpc as crs_grpc
# from settings import BASE_URL
# import grpc
# import sys
# import logging

#
# data_channel = None
# data_channel_v2 = None
# core_channel = None
#
#
# def open_data_channel():
#     """Opens a channel to a data node."""
#     global data_channel
#     logging.info(f"Establishing grpc connection with {BASE_URL['data_grpc_node']}")
#     data_channel = grpc.insecure_channel(BASE_URL["data_grpc_node"])
#     try:
#         grpc.channel_ready_future(data_channel).result(timeout=10)
#     except grpc.FutureTimeoutError as future_error:
#         logging.exception(
#             f"Failed to connect to data node at: {BASE_URL['data_grpc_node']}. Was this the IP/port you meant?")
#         sys.exit(1)
#
#
# def open_v2_data_channel():
#     """Opens a channel to a v2 data node"""
#     global data_channel_v2
#     data_channel_v2 = grpc.insecure_channel(BASE_URL["data_grpc_node"])
#     try:
#         grpc.channel_ready_future(data_channel_v2).result(timeout=10)
#     except grpc.FutureTimeoutError as future_error:
#         logging.exception(
#             f"Failed to connect to data node at: {BASE_URL['data_grpc_node']}. Was this the IP/port you meant?")
#         sys.exit(1)
#
# def open_core_channel():
#     """Opens a channel to a core node."""
#     global core_channel
#     core_channel = grpc.insecure_channel(BASE_URL["core_grpc_node"])
#     try:
#         grpc.channel_ready_future(core_channel).result(timeout=10)
#     except grpc.FutureTimeoutError as future_error:
#         logging.exception(
#             f"Failed to connect to core node at: {BASE_URL['core_grpc_node']}. Was this the IP/port you meant?")
#         sys.exit("Error connecting to server")
#
#
# def refresh_channels():
#     """Closes the old core and data channels, and opens new ones."""
#     logging.info("Restarting core and data channels.")
#     if data_channel:
#         data_channel.close()
#     if data_channel_v2:
#         data_channel_v2.close()
#     if core_channel:
#         core_channel.close()
#     open_data_channel()
#     open_v2_data_channel()
#     open_core_channel()
#
#
# def grpc_stub_trd_data():
#     return trading_data_grpc.TradingDataServiceStub(data_channel)
#
#
# def grpc_stub_trd_data_v2():
#     return trading_data_grpc_v2.TradingDataServiceStub(data_channel_v2)
#
#
# def grpc_stub_trd_core():
#     return trading_grpc.CoreServiceStub(core_channel)
#
#
# def grpc_stub_trd_corestate():
#     return crs_grpc.CoreStateServiceStub(core_channel)
#
#
# def grpc_stub_trd():
#     return trading_grpc.CoreServiceStub(data_channel)
