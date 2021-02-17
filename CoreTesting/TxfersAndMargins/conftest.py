import pytest
import csv
from CoreTesting import conftest as coreConftest
from proto import (
    vega as vega_pb2,
)

txferTypeDict = {
    'Unspecified': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_UNSPECIFIED,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_UNSPECIFIED)},
    'Low_Margin_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_LOW,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MARGIN_LOW)},
    'High_Margin_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_HIGH,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MARGIN_HIGH)},
    'PayMakerFee_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_PAY,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MAKER_FEE_PAY)},
    'RecMakerFee_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MAKER_FEE_RECEIVE,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MAKER_FEE_RECEIVE)},
    'InfraFee_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_PAY)},
    'InfraDistribute_Txfer': {
        'Val':
            vega_pb2.TransferType.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_INFRASTRUCTURE_FEE_DISTRIBUTE)},
    'LiqFee_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_LIQUIDITY_FEE_PAY,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_LIQUIDITY_FEE_PAY)},
    'MTM_Loss_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MTM_LOSS,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MTM_LOSS)},
    'MTM_Win_Txfer': {
        'Val': vega_pb2.TransferType.TRANSFER_TYPE_MTM_WIN,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MTM_WIN)},
    'Confiscated': {
        'Val':
            vega_pb2.TransferType.TRANSFER_TYPE_MARGIN_CONFISCATED,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_MARGIN_CONFISCATED)},
    'Win': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_WIN,
            'Name': vega_pb2.TransferType.Name(
                vega_pb2.TRANSFER_TYPE_WIN)},
    'Loss': {'Val': vega_pb2.TransferType.TRANSFER_TYPE_LOSS,
             'Name': vega_pb2.TransferType.Name(
                 vega_pb2.TRANSFER_TYPE_LOSS)},
    'BondLow': {
        'Val': vega_pb2.TRANSFER_TYPE_BOND_LOW,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_BOND_LOW)},
    'BondHigh': {
        'Val': vega_pb2.TRANSFER_TYPE_BOND_HIGH,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_BOND_HIGH)},
    'BondSlashing': {
        'Val': vega_pb2.TRANSFER_TYPE_BOND_SLASHING,
        'Name': vega_pb2.TransferType.Name(
            vega_pb2.TRANSFER_TYPE_BOND_SLASHING)},
}


@pytest.fixture(scope='module')
def ReadTestCSVFile():
    def _ReadCSV(csvf):
        with open(csvf, 'r') as csv_file:
            csv_reader = csv.DictReader(csv_file, lineterminator="\n")
            return list(csv_reader)

    return _ReadCSV


@pytest.fixture(scope='module')
def OrderPlacement(Limit_Order_Submit, CheckOrderOnStream, Amend_Order):
    def _OrderPlacement(side, szPrc, trader,
                        market, ordId=None, slippage=False):
        szPr = szPrc.split('@')
        size = int(szPr[0])
        price = int(szPr[1])
        if slippage:
            if not ordId:
                oref = Limit_Order_Submit(market=market,
                                          size=size,
                                          price=price, side=side,
                                          trader=trader,
                                          tforce='GTC')
                ord_id = CheckOrderOnStream(market=market,
                                            trader=trader,
                                            ordRef=oref, size=size,
                                            status='Active',
                                            tforce='GTC',
                                            ordtype='Limit'
                                            )
                return ord_id
            Amend_Order(market=market,
                        trader=trader,
                        orderId=ordId,
                        price=price)
        else:
            Limit_Order_Submit(market=market,
                               size=size,
                               price=price, side=side,
                               trader=trader,
                               tforce='GTC')
        return None

    return _OrderPlacement


@pytest.fixture(scope='module')
def StartEventBusMonitor(grpc_stub_trd_data, GetTxfrBalListFromEBus,
                         EBusGetAllEvents, GetAccBalListFromEBus):
    @pytest.mark.asyncio
    async def _EventBusMonitor():
        evtBusTypeList = \
            [coreConftest.busEventTypeDict.get('Txfer')['Val'],
             coreConftest.busEventTypeDict.get('PositionSettle')['Val'],
             coreConftest.busEventTypeDict.get('Trade')['Val'],
             coreConftest.busEventTypeDict.get('Account')['Val'],
             coreConftest.busEventTypeDict.get('MarginLevs')['Val']]
        ebus = await coreConftest.events_bus_sub(
            grpc_stub_trd_data, evtBusTypeList, tmout=15)
        return ebus

    return _EventBusMonitor


@pytest.fixture(scope='module')
def ValidateAccsTxfersViaEbus(grpc_stub_trd_data, GetTxfrBalListFromEBus,
                              EBusGetAllEvents, GetAccBalListFromEBus):
    def _EventBusMonitor(ebus, trader='MonitoredTrader',
                         marketId=None, assetId=None, expected=None):
        allEvents = EBusGetAllEvents(ebus)
        print(allEvents)

        # General
        if expected is None:
            return
        gbalList = GetAccBalListFromEBus(
            allEvents, asset=assetId,
            accType='General',
            owner=coreConftest.walletsPubKeys[trader])
        genAccBalsToCheck = [{k: v} for k, v in expected.items()
                             if 'Gen' in k and expected[k] != '']
        if genAccBalsToCheck and not gbalList:
            assert False, "Expected but not found Gen. Acc. Bal of: {}".format(
                genAccBalsToCheck
            )
        if len(genAccBalsToCheck) > 0:
            for i in range(len(genAccBalsToCheck)):
                for hdr, val in genAccBalsToCheck[i].items():
                    if val:
                        assert int(val) in gbalList, \
                            "Gen. Acc bal. not found: {}".format(val)
        # Margin
        mbalList = GetAccBalListFromEBus(
            allEvents, marketId=marketId,
            asset=assetId,
            accType='Margin',
            owner=coreConftest.walletsPubKeys[trader])
        mrgAccBalsToCheck = [{k: v} for k, v in expected.items()
                             if 'MarginAcc' in k and expected[k] != '']
        if mrgAccBalsToCheck and not mbalList:
            assert False, \
                "Expected but not found Margin Acc. Bal of: {}".format(
                    mrgAccBalsToCheck)
        if len(mrgAccBalsToCheck) > 0:
            for i in range(len(mrgAccBalsToCheck)):
                for hdr, val in mrgAccBalsToCheck[i].items():
                    if val:
                        assert int(val) in mbalList, \
                            "Margin Acc bal. not found: {}".format(
                                val
                            )
        # Txfers

        txfrList = GetTxfrBalListFromEBus(
            allEvents,
            fromAcct=coreConftest.walletsPubKeys[trader],
            toAcct=coreConftest.walletsPubKeys[trader])
        txfrsToCheck = [{k: v} for k, v in expected.items()
                        if 'Txfer' in k and expected[k] != '']
        if txfrsToCheck and not txfrList:
            assert False, "Expected but not found transfers of: {}".format(
                txfrsToCheck
            )
        if len(txfrsToCheck) > 0:
            for i in range(len(txfrsToCheck)):
                for hdr, val in txfrsToCheck[i].items():
                    if val:
                        assert (
                                   txferTypeDict.get(hdr)['Name'], int(val)) in \
                               txfrList, "Txfer: {} for {} not found".format(
                            hdr, val
                        )

    return _EventBusMonitor
