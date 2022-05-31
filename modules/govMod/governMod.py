import calendar
import datetime
import sys
import time
from decimal import Decimal
from types import SimpleNamespace

import grpc
import pytest
from _pytest.outcomes import Failed
from google.protobuf.json_format import MessageToJson, MessageToDict

import modules.smartContractsMod.contractMod
from modules import grpc_stub_trd, exceptionHandler, grpc_stub_trd_data, grpc_stub_trd_data_v2
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.assetsMod import astsMod
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from modules.walletMod import walletsMod
from settings import *
from vegaapiclient.generated.data_node.api.v1 import trading_data as trd
from vegaapiclient.generated.data_node.api.v2 import trading_data as trdv2
from vegaapiclient.generated.vega import (
    governance as gov,
    markets as mrkt,
    vega,
    assets,
)
from vegaapiclient.generated.vega.commands.v1 import commands as cmd
from vegaapiclient.generated.vega.commands.v1 import oracles as orcl

from managers import layer

prep_data = layer.Prep_data()


def define_price_monitoring_trigger(horizon, probability, auctExt):
    pmTrigs = []
    pmParams = None
    if horizon and probability and auctExt:
        for i, _ in enumerate(horizon):
            pmTrigs.extend(
                [
                    mrkt.PriceMonitoringTrigger(
                        horizon=horizon[i],
                        probability=probability[i],
                        auction_extension=auctExt[i],
                    )
                ]
            )
        pmParams = mrkt.PriceMonitoringParameters(triggers=pmTrigs)
    return pmParams


def define_liquidity_monitoring_params(time_window, scaling_factor, triggering_ratio, auction_extension):
    if time_window == 0 and scaling_factor == 0.0 and triggering_ratio == 0.0 and auction_extension == 0:
        return None
    ts_params = (
        mrkt.TargetStakeParameters(
            time_window=time_window,
            scaling_factor=scaling_factor
        )
    )
    lmParams = mrkt.LiquidityMonitoringParameters(
        target_stake_parameters=ts_params,
        triggering_ratio=triggering_ratio,
        auction_extension=auction_extension
    )
    return lmParams


class Genesis(object):
    def __init__(self):
        with open(pathlib.Path(f"{ROOT_DIR}/docker/zero-genesis.json")) as f:
            genesis = json.load(f)
            np = genesis["app_state"]["network_parameters"]
            for key, val in np.items():
                key = key.replace('.', '_')
                self.__setattr__(key, val)

    def __getattr__(self, attr):
        return self[attr]


class Proposal:

    def __init__(self):
        self._submission = None

    @property
    def submission(self):
        if not self._submission:
            self._submission = self.generate_submission
        return self._submission

    @property
    def generate_submission(self):
        raise NotImplementedError("Must implement this function in subclass")

    def propose(self, proposer, voter_profile=None, ref=None, vote_profile='Y', state='Enacted', confirm_vote=False, limit=False):
        assert self.submission is not None
        proposal_response = propose(self, proposer=proposer, voter_profile=voter_profile, ref=ref,
                                    vote_profile=vote_profile, state=state, confirm_vote=confirm_vote, limit=limit)
        return proposal_response

    def vote(self, propID, voter_profile, vote_profile, vote_closure_time=0, confirm_vote=False):
        vote_response = vote(self, propID, voter_profile, vote_profile, vote_closure_time, confirm_vote)
        return vote_response


class NetworkParam(Proposal):

    def __init__(self, context, closeTimeOffset=12, enactTimeOffset=14, valTimeOffset=0, keyChange=None,
                 valChange=None):
        super().__init__()
        self.context = context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.valTimeOffset = valTimeOffset
        self.keyChange = keyChange
        self.valChange = valChange

    @property
    def generate_submission(self):
        return cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            update_network_parameter=gov.UpdateNetworkParameter(
                changes=vega.NetworkParameter(key=self.keyChange, value=self.valChange)
            ),
        ),
        rationale=gov.ProposalRationale(
            description="Update network parameter"
        )
    )


class UpdateMarket(Proposal):

    def __init__(self, context, marketId, proposer,
                 rmod_ravp=None, rmodp_r=None, rmodp_sgm=None, rmodp_mu=None, rmod_tau=None,
                 horizon=None, probability=None,
                 auctExt=None,
                 oracle_settlement_key_name=None,
                 oracle_settlement_condition=None,
                 oracle_settlement_value=None,
                 oracle_termination_key_name=None,
                 oracle_termination_condition=None,
                 oracle_termination_value=None,
                 product="Future",
                 ins_quote="USD",
                 time_window=0,
                 scaling_factor=0,
                 triggering_ratio=0,
                 auction_extension=0,
                 ins_code="CRYPTO:VEGA CORE SYS TEST",
                 closeTimeOffset=10, enactTimeOffset=12, valTimeOffset=0):
        super().__init__()
        self.marketId = marketId

        # set all fields to current market data and check for updated from params

        curr_market_details = marketsTrading.get_market(marketId)

        # params specific to the market update
        self.context = context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.valTimeOffset = valTimeOffset
        self.proposer = proposer
        self.assetId = curr_market_details['tradableInstrument']['instrument']['future']['settlementAsset']

        # The following are immutable and cannot be changed:
        # marketID
        # market decimal places
        # position decimal places
        # settlementAsset
        # name

        if rmod_ravp is not None:
            self.rmod_ravp = rmod_ravp
        else:
            self.rmod_ravp = curr_market_details['tradableInstrument']['logNormalRiskModel']['riskAversionParameter']
        if rmodp_r is not None:
            self.rmodp_r = rmodp_r
        else:
            self.rmodp_r = curr_market_details['tradableInstrument']['logNormalRiskModel']['params']['r']
        if rmodp_sgm is not None:
            self.rmodp_sgm = rmodp_sgm
        else:
            self.rmodp_sgm = curr_market_details['tradableInstrument']['logNormalRiskModel']['params']['sigma']
        if rmodp_mu is not None:
            self.rmodp_mu = rmodp_mu
        else:
            self.rmodp_mu = curr_market_details['tradableInstrument']['logNormalRiskModel']['params']['mu']
        if rmod_tau is not None:
            self.rmod_tau = rmod_tau
        else:
            self.rmod_tau = curr_market_details['tradableInstrument']['logNormalRiskModel']['tau']

        try:
            price_mon_triggers = curr_market_details['priceMonitoringSettings']['parameters']['triggers'][0]
            if horizon is not None:
                self.horizon = [int(horizon)]
            else:
                self.horizon = [int(price_mon_triggers['horizon'])] if price_mon_triggers['horizon'] != 0 else None
            if probability is not None:
                self.probability = [str(probability)]
            else:
                self.probability = [str(price_mon_triggers['probability'])] if price_mon_triggers[
                                                                                   'probability'] != 0 else None
            if auctExt is not None:
                self.auctExt = [int(auctExt)]
            else:
                self.auctExt = [int(price_mon_triggers['auctionExtension'])] if price_mon_triggers[
                                                                                    'auctionExtension'] != 0 else None
        except IndexError:
            self.horizon = None
            self.probability = None
            self.auctExt = None

        if ins_quote is not None:
            self.ins_quote = ins_quote
        else:
            self.ins_code = curr_market_details['tradableInstrument']['instrument']['future']['quoteName']

        # use existing or supplied oracle param values
        # determine existing oracle implementation used

        oracle_updated = False
        curr_oracle_settlement_key_name = \
            curr_market_details['tradableInstrument']['instrument']['future']['oracleSpecForSettlementPrice'][
                'filters'][0][
                'key']['name']
        curr_oracle_settlement_condition = \
            curr_market_details['tradableInstrument']['instrument']['future']['oracleSpecForSettlementPrice'][
                'filters'][0][
                'conditions'][0]['operator']
        curr_oracle_settlement_value = \
            curr_market_details['tradableInstrument']['instrument']['future']['oracleSpecForSettlementPrice'][
                'filters'][0][
                'conditions'][0]['value']
        curr_oracle_termination_key_name = \
            curr_market_details['tradableInstrument']['instrument']['future']['oracleSpecForTradingTermination'][
                'filters'][
                0]['key']['name']
        curr_oracle_termination_condition = \
            curr_market_details['tradableInstrument']['instrument']['future']['oracleSpecForTradingTermination'][
                'filters'][
                0]['conditions'][0]['operator']
        curr_oracle_termination_value = \
            curr_market_details['tradableInstrument']['instrument']['future']['oracleSpecForTradingTermination'][
                'filters'][
                0]['conditions'][0]['value']

        market_precision = int(curr_market_details['decimalPlaces'])

        if oracle_settlement_key_name is not None:
            self.oracle_settlement_key_name = oracle_settlement_key_name
        else:
            self.oracle_settlement_key_name = curr_oracle_settlement_key_name

        if oracle_settlement_condition is not None:
            if oracle_settlement_condition in oracleCondOper:
                self.oracle_settlement_condition = oracle_settlement_condition
            else:
                raise AssertionError(f"Supplied oracle condition is not a know condition {oracle_settlement_condition}")
        else:
            for cond_dict in oracleCondOper:
                cond_name = oracleCondOper[cond_dict]["Name"]
                if cond_name == curr_oracle_settlement_condition:
                    self.oracle_settlement_condition = cond_dict
                    break

        if oracle_settlement_value is not None:
            self.oracle_settlement_value = str(
                marketsTrading.apply_market_precision(override_market_precision=market_precision,
                                                      price=oracle_settlement_value))
        else:
            self.oracle_settlement_value = curr_oracle_settlement_value
        if oracle_termination_key_name is not None:
            self.oracle_termination_key_name = oracle_termination_key_name

        else:
            self.oracle_termination_key_name = curr_oracle_termination_key_name

        if oracle_termination_value is not None:
            self.oracle_termination_value = oracle_termination_value

        else:
            self.oracle_termination_value = curr_oracle_termination_value

        if oracle_termination_condition is not None:
            self.oracle_termination_condition = oracle_termination_condition
        else:
            self.oracle_termination_condition = curr_oracle_termination_condition

        # if internal oracle used on enacted market or we want to now use then
        # model on appropriate class object
        if self.oracle_termination_key_name == 'vegaprotocol.builtin.timestamp':
            if oracle_termination_key_name is None:
                assert oracle_termination_condition is not None, f"Internal oracle requires oracle_termination_condition"
                assert oracle_termination_value is not None, f"Internal oracle requires oracle_termination_value"
            self.oracle = OracleInternal(context=context,
                                         public_key=proposer,
                                         termination_condition=self.oracle_termination_condition,
                                         termination_value=self.oracle_termination_value
                                         )
        else:
            self.oracle = Oracle(context, proposer,
                                 settlement_key_name=self.oracle_settlement_key_name,
                                 settlement_condition=self.oracle_settlement_condition,
                                 settlement_value=self.oracle_settlement_value,
                                 termination_key_name=self.oracle_termination_key_name,
                                 termination_value=self.oracle_termination_value, )

        self.ins_code = ins_code
        self.product = product
        self.pmParams = define_price_monitoring_trigger(self.horizon, self.probability, self.auctExt)
        self.lmParams = define_liquidity_monitoring_params(time_window, scaling_factor, triggering_ratio,
                                                           auction_extension)
        self.tags = []
        self.tags.extend(["asset_class:fx/crypto", "product:futures"])
        if self.product == "Future":
            self.fut = UpdateFuture(self.context, self.ins_quote, self.proposer, self.oracle,
                               market_precision)
        else:
            self.fut = None

    @property
    def generate_submission(self):
        return cmd.ProposalSubmission(

            terms=gov.ProposalTerms(
                update_market=gov.UpdateMarket(
                    market_id=self.marketId,
                    changes=gov.UpdateMarketConfiguration(
                        instrument=gov.UpdateInstrumentConfiguration(code=self.ins_code, future=self.fut),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        metadata=self.tags,
                        liquidity_monitoring_parameters=self.lmParams,
                        price_monitoring_parameters=self.pmParams
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                description="Update market"
            )
        )


class Market(Proposal):

    def __init__(self, context, proposer, assetId=None,
                 rmod_ravp=0.001, rmodp_r=0.016, rmodp_sgm=1.5, rmodp_mu=0, horizon=None, probability=None,
                 auctExt=None, maturity=None, liqProv=None, oracle=None, product="Future", dec=5, pos_dec=5,
                 ins_code="CRYPTO:VEGA CORE SYS TEST", ins_name="Futures System-Tests Market", ins_base="GBP",
                 ins_quote="USD", rmod_tau=0.00011407711613050422, closeTimeOffset=10, enactTimeOffset=12,
                 valTimeOffset=0, time_window=0, scaling_factor=0, triggering_ratio=0, auction_extension=0):
        super().__init__()
        self.liqProv = liqProv
        self.context = context
        self.closeTimeOffset = closeTimeOffset
        self.enactTimeOffset = enactTimeOffset
        self.valTimeOffset = valTimeOffset
        self.assetId = assetId
        self.proposer = proposer
        self.rmod_ravp = rmod_ravp
        self.rmodp_r = rmodp_r
        self.rmodp_sgm = rmodp_sgm
        self.rmodp_mu = rmodp_mu
        self.horizon = horizon
        self.probability = probability
        self.auctExt = auctExt
        self.maturity = maturity
        self.oracle = oracle
        if self.oracle is None:
            self.oracle = Oracle(context,
                                 proposer,
                                 settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                                 settlement_condition="GtThanEqual",
                                 settlement_value="0",
                                 # We should pay attention to all settlement values from this oracle
                                 termination_key_name="oracle.test.termination" + utils.stringRand(5),
                                 termination_value="True",
                                 )
        self.oracle.market_precision = dec
        self.ins_code = ins_code
        self.ins_name = ins_name
        self.ins_base = ins_base
        self.ins_quote = ins_quote
        self.product = product
        self.rmod_tau = rmod_tau
        self.dec = dec
        self.pos_dec = pos_dec
        if self.assetId is None:
            self.assetId = context['AssetID']
        if self.liqProv is None:
            logging.info(f"No liquidity profile submitted (will use default)")
            self.liqProv = marketsTrading.default_liq_profile(self.assetId)

        self.cmt_amnt = self.liqProv.get("commitment")
        self.lpfee = self.liqProv.get("fee")
        self.lp_sells = self.liqProv.get("shape")
        self.lp_buys = self.liqProv.get("bshape")
        if self.maturity is None:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            t = datetime.datetime.now() + datetime.timedelta(seconds=(86400 * 90))
            self.maturity = datetime.datetime.strftime(t, fmt)
        self.pmParams = define_price_monitoring_trigger(self.horizon, self.probability, self.auctExt)
        self.lmParams = define_liquidity_monitoring_params(time_window, scaling_factor, triggering_ratio,
                                                           auction_extension)
        self.tags = []
        self.tags.extend(["asset_class:fx/crypto", "product:futures"])
        if self.product == "Future":
            self.fut = CreateFuture(self.context, self.assetId, self.ins_quote, self.proposer, self.oracle, self.dec)
        else:
            self.fut = None

    @property
    def generate_submission(self):
        return cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                new_market=gov.NewMarket(
                    changes=gov.NewMarketConfiguration(
                        instrument=gov.InstrumentConfiguration(code=self.ins_code, name=self.ins_name, future=self.fut),
                        log_normal=mrkt.LogNormalRiskModel(
                            risk_aversion_parameter=self.rmod_ravp,
                            tau=self.rmod_tau,
                            params=mrkt.LogNormalModelParams(r=self.rmodp_r, sigma=self.rmodp_sgm, mu=self.rmodp_mu),
                        ),
                        decimal_places=self.dec,
                        position_decimal_places=self.pos_dec,
                        metadata=self.tags,
                        price_monitoring_parameters=self.pmParams,
                    ),
                    liquidity_commitment=gov.NewMarketCommitment(
                        commitment_amount=str(self.cmt_amnt),
                        fee=self.lpfee,
                        sells=ordersMod.LiqProOrderShapes(self.lp_sells, prec=self.dec),
                        buys=ordersMod.LiqProOrderShapes(self.lp_buys, prec=self.dec),
                        reference=utils.stringRand(10),
                    ),
                ),
            ),
            rationale=gov.ProposalRationale(
                description="New market"
            )
        )


class BaseAsset(Proposal):
    def __init__(self, context, closeTimeOffSec=10, enactTimeOffSec=12, validTimeOffSec=9,
                 name='test_asset', sym='TAS', ref=None, totalSupply=100000000000, decimals=18, maxDeposit=100000000):
        super().__init__()
        self.context = context
        self.closeTimeOffset = closeTimeOffSec
        self.enactTimeOffset = enactTimeOffSec
        self.valTimeOffset = validTimeOffSec
        self.name = name
        self.sym = sym
        self.totalSupply = totalSupply
        self.decimals = decimals
        # max deposit/mintable tokens base value is 1000 with no asset precision
        # increase this according to required asset precision
        self.maxDeposit = ('%.{0}f'.format(self.decimals) % maxDeposit).replace('.', '')
        if ref is None:
            self.ref = utils.stringRand(10)
        else:
            self.ref = ref

    @property
    def builtin_asset(self):
        raise NotImplementedError("Must implement this function in subclass")

    @property
    def generate_submission(self):

        sub = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + self.closeTimeOffset,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + self.enactTimeOffset,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + self.valTimeOffset,
                new_asset=gov.NewAsset(
                    changes=assets.AssetDetails(
                        name=self.name,
                        symbol=self.sym,
                        total_supply=str(self.totalSupply),
                        decimals=self.decimals,
                        quantum="1",
                    )
                ),
            ),
            rationale=gov.ProposalRationale(
                description="New asset"
            )
        )
        # Subclasses will define either the builtin asset fields, or the erc20 asset fields.
        if self.builtin_asset:
            sub.terms.new_asset.changes.builtin_asset.max_faucet_amount_mint = self.maxDeposit
        else:
            sub.terms.new_asset.changes.erc20.contract_address = self.contract_address
            if self.lifetime_limit:
                sub.terms.new_asset.changes.erc20.lifetime_limit = str(self.lifetime_limit)
            if self.withdraw_threshold:
                sub.terms.new_asset.changes.erc20.withdraw_threshold = str(self.withdraw_threshold)
        sub.reference = self.ref
        return sub

    def propose(self, *args, **kwargs):
        response = super().propose(*args, **kwargs)
        if len(response) == 2:
            self.proposal_id = response[0]
        return response


class BuiltinAsset(BaseAsset):
    """
    Class which assists with the creation of a built-in asset in vega.
    """
    @property
    def builtin_asset(self):
        return True


class Asset(BuiltinAsset):
    """Default asset for testing is a built-in asset."""
    pass


class ERC20Asset(BaseAsset):
    """
    Class which assists with the creation of an ERC20 Asset in both ganache and vega network.
    """

    def __init__(self, context, closeTimeOffSec=8, enactTimeOffSec=10, validTimeOffSec=5,
                 name='test_asset', sym='TAS', ref=None, totalSupply=100000000000, decimals=18, maxDeposit=100000000,
                 faucet_amount=1000000000000000000,
                 contract_address=None,  # None if token is not yet deployed.
                 lifetime_limit=None,
                 withdraw_threshold=None,
                 vega_asset_id=None,
                 **kwargs,
                 ):
        super().__init__(context, closeTimeOffSec=closeTimeOffSec, enactTimeOffSec=enactTimeOffSec,
                       validTimeOffSec=validTimeOffSec, name=name, sym=sym, ref=ref, totalSupply=totalSupply,
                       decimals=decimals, maxDeposit=maxDeposit, **kwargs)
        self.faucet_amount = faucet_amount
        self.contract_address = contract_address
        self.lifetime_limit = lifetime_limit
        self.withdraw_threshold = withdraw_threshold
        self._vega_asset_id = vega_asset_id

    @property
    def builtin_asset(self):
        return False

    @property
    def vega_asset_id(self):
        if self._vega_asset_id is not None:
            return self._vega_asset_id
        elif self.proposal_id is not None:
            return self.proposal_id
        raise Exception("Asset ID not set. You must either set it, or propose the asset in vega if a new asset.")

    def deploy_contract(self):
        """Deploys the ERC20 contract by calling Vega Capsule with appropriate parameters."""
        assert not self.contract_address, "Contract address supplied or already made. Does deploying a new contract make sense?"
        token, tx_receipt = contractMod.register_new_token_to_ethereum(name=self.name,
                                                                       symbol=self.sym,
                                                                       decimals=self.decimals,
                                                                       total_supply=self.totalSupply,
                                                                       faucet_amount=self.faucet_amount,
                                                                       )
        self.token = contractMod.Token(erc20_token=self.name, contract_instance=token)
        self.contract_address = tx_receipt.contractAddress

    def list_asset(self, collect_api_bundle=True):
        """
        List the asset on the bridge contract, collecting the bundle from vega first.
        collect_api_bundle:     Whether to collect the bundle via the API. If false, manually collects via command line
                                from individual vega nodes.
        """
        import pdb; pdb.set_trace()
        if collect_api_bundle:
            bundle = get_list_asset_bundle(self.proposal_id)
        else:

            bridge = contractMod.ERC20Bridge()
            bridge.list_asset(
                asset_source=self.contract_address,
                vega_asset_id=self.vega_asset_id,
                lifetime_limit=self.lifetime_limit,
                withdraw_threshold=self.withdraw_threshold,
            )

    def deposit_asset(self,
                      to_vega_wallet,
                      amount,
                      from_eth_acc=None,
                      add_precision=True
                      ):
        """
        Makes an ERC20 deposit to the asset bridge, for the supplied vega wallet, from the supplied eth account (or
        the account used to deploy the contract if not specified). By default adds decimal precision to listed amount.
        """
        logging.info(f"Depositing {amount} of asset {self.vega_asset_id} to vega wallet: {to_vega_wallet}")
        if from_eth_acc is None:
            from_eth_acc = w3.eth.accounts[0]  # Account we deploy the contract with by default, which is given tokens.
        if add_precision:
            amount = astsMod.scale_to_asset_decimal_places(asset=self.vega_asset_id,
                                                           amount=amount)
        trader = utils.inverse_trader_lookup(prep_data.context,
                                             pubkey=to_vega_wallet),
        balance_before = accountsMod.GetPartyAccountBal(prep_data.context,
                                                        trader=trader,
                                                        asset=self.vega_asset_id,
                                                        )
        logging.info(f"Trader starting balance for asset {self.vega_asset_id}: {balance_before}")

        bridge = contractMod.ERC20Bridge()
        bridge.depositTokentoVegaWallet(
            asset_source=self.vega_asset_id,
            amount=amount,
            wallet_public_key=to_vega_wallet,
            eth_account=from_eth_acc,
        )
        now = time.time()
        timeout = 30
        balance_now = -1
        while now + timeout < time.time() and balance_now != balance_before:
            balance_now = accountsMod.GetPartyAccountBal(prep_data.context,
                                                         trader=trader,
                                                         asset=self.vega_asset_id,
                                                         )
            logging.info(f"Trader balance: {balance_now}")
            time.sleep(0.2)
        raise Exception(f"Funds not deposited for asset {self.vega_asset_id} to {to_vega_wallet}")


def propose(proposal,
            proposer,
            voter_profile=None,
            ref=None,
            vote_profile='Y',
            state='Enacted',
            confirm_vote=False,
            limit=False):
    if ref is None:
        ref = utils.stringRand(10)

    logging.info(
        f"{type(proposal).__name__} proposal submission BUILT ref={ref} proposer={proposer} reqd_state={utils.propstate(state)}")
    # if proposal is network param update then save in context for tear down reset if necessary
    if type(proposal).__name__ == 'NetworkParam':
        # determine if np or network limit
        if not limit:
            old_val = apiMod.return_network_param(proposal.keyChange)
        else:
            old_val = apiMod.return_network_limit(proposal.keyChange)
        logging.info(f"Storing old value for {proposal.keyChange}: {old_val}")
        proposal.context.setdefault('param_changes', [])
        if not any(proposal.keyChange in d for d in proposal.context.setdefault('param_changes')):
            param_dict = {proposal.keyChange: old_val}
            proposal.context['param_changes'].append(param_dict)

    proposal.submission.terms.closing_timestamp = calendar.timegm(time.gmtime()) + proposal.closeTimeOffset
    proposal.submission.terms.enactment_timestamp = calendar.timegm(time.gmtime()) + proposal.enactTimeOffset
    proposal.submission.terms.validation_timestamp = calendar.timegm(time.gmtime()) + proposal.valTimeOffset

    if ref:
        proposal.submission.reference = ref

    req = {
        'proposalSubmission': MessageToDict(proposal.submission, including_default_value_fields=True),
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(proposal.context, proposer, req)
    logging.info(
        f"***{type(proposal).__name__.upper()}*** proposal submission SENT ref={ref} proposer={proposer} wallet response={wallet_response}")
    if "txHash" not in wallet_response:
        return json.loads(wallet_response)['errors']

    now = time.time()
    vote_closure_time = now + proposal.closeTimeOffset
    enactment_time = now + proposal.enactTimeOffset
    validation_time = now + proposal.valTimeOffset

    # return the first proposal event for the reference - this return multiple events and may not be state expected
    # for asset proposals we received STATE_WAITING_FOR_NODE_VOTE event so need to ensure we search for starting state

    event_state = utils.proposalStateDict[state].get("Name")
    if state != 'Rejected':
        initial_state = utils.proposalStateDict['Open'].get("Name")
    else:
        initial_state = utils.proposalStateDict[state].get("Name")
    ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                             search_list=[],
                             ref=ref,
                             state=initial_state,
                             rows_reqd=1,
                             # Longest we should have to wait, is long enough for validators to validate things, plus
                             # some network delay.
                             tmout=validation_time + 2,
                             )
    if len(ebus) == 0:
        logging.info(
            f"***{type(proposal).__name__.upper()}*** proposal submission FAILED unable to locate ANY event (retrying")
        logging.info("!!!!!!!!!!!!Proposal attempt failed! Dumping all proposal events for ref")
        all_event = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                      search_list=[],
                                      ref=ref)
        for e in all_event:
            logging.info(f"--->{e}")
        raise AssertionError(
            f"Proposal attempt failed - event with initial state {initial_state} cannot be found")
    prop_id = json.loads(ebus[0])['proposal']['id']
    logging.info(
        f"{type(proposal).__name__} proposal event FOUND {initial_state} {prop_id}")

    # if we require a rejected market then return with id and reason
    if state == 'Rejected' and json.loads(ebus[0])['proposal']['state'] == 'STATE_REJECTED':
        return json.loads(ebus[0])['proposal']['id'], json.loads(ebus[0])['proposal']['reason'], \
               json.loads(ebus[0])['proposal']['errorDetails']
    if state == 'Declined' and json.loads(ebus[0])['proposal']['state'] == 'STATE_DECLINED':
        return json.loads(ebus[0])['proposal']['id'], json.loads(ebus[0])

    # Return proposal Id and event if we DONT find STATE_OPEN status
    # Unless rejected we now expect event state to be OPEN
    found_open = False
    json_event = prop_id = None
    for e in ebus:
        json_event = json.loads(e)
        found_event_state = json_event['proposal'].get('state')
        prop_id = json_event['proposal'].get('id')
        if found_event_state == initial_state:
            logging.info(
                f"{type(proposal).__name__} proposal event FOUND at required state {initial_state} {prop_id}")
            found_open = True
            break

    # if no open event found the return last event found for diagnosis
    if not found_open:
        if len(ebus) > 0:
            logging.info(f"{type(proposal).__name__} proposal event state NOT FOUND - last event {json_event}")
            return None
        else:
            logging.info(f"{type(proposal).__name__} proposal events NOT FOUND")
            return "No events found"
    else:
        # found open event - if we just require that then return
        if state == 'Open':
            return prop_id, json_event

    # if we found rejected proposal and reqd state is rejected then return
    if event_state == "STATUS_REJECTED" and state == "Rejected":
        return prop_id, json_event

    # Proposal at state Open and we required Passed or Enacted to submit the vote profile
    if voter_profile is None:
        voter_profile = [proposer]
    proposal.vote(prop_id, voter_profile, vote_profile, vote_closure_time, confirm_vote)

    # even if vote tx failed at wallet then we need to get the final proposal event for required state
    ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                             search_list=[],
                             ref=ref,
                             tmout=enactment_time + 10,
                             state=event_state,
                             prop=prop_id)
    assert len(ebus) == 1, f"{type(proposal).__name__} proposal final event {event_state} not found"

    # Required state is now Enacted / Passed
    end_state_prop_id = ''
    json_event = {}
    for e in ebus:
        json_event = json.loads(e)
        if json_event['proposal'].get('state') == event_state:
            end_state_prop_id = json_event['proposal'].get('id')
            logging.info(
                f"{type(proposal).__name__} proposal event FOUND at required state {event_state} {end_state_prop_id}")
            return end_state_prop_id, json_event['proposal'].get('state')

    # cant locate reqd event state so return back last found after scan
    logging.info(f"Cant locate reqd state so returning back last found {json_event['proposal'].get('state')}")
    return end_state_prop_id, event_state


def vote(proposal, propID, voter_profile, vote_profile=None, vote_closure_time=0,
         confirm_vote=False):
    context = proposal.context
    vote_response = SubmitVoteForProposal(context, voter_profile, propID, vote_profile, vote_closure_time, confirm_vote)
    return vote_response


def SubmitVoteForProposal(context, voter_profile, propID, vote_profile=None, vote_closure_time=0,
                          confirm_vote=False):
    if vote_profile is None:
        vote_profile = ['Y']
    else:
        vote_profile = [vote_profile] if type(vote_profile) != list else vote_profile
    assert len(voter_profile) > 0, f"voter_profile is empty, expecting list of context references of stakeholders"
    voter_profile = [voter_profile] if type(voter_profile) != list else voter_profile
    assert len(voter_profile) == len(vote_profile),\
        f"Supplied different length voter profile and vote profile, voters: {len(voter_profile)}, votes: {len(vote_profile)}"
    for idx, vote in enumerate(vote_profile):
        if vote.lower() == "y":
            vote_num = proposalVoteDict.get("Yes")["Val"]
        elif vote.lower() == "n":
            vote_num = proposalVoteDict.get("No")["Val"]
        else:
            vote_num = proposalVoteDict.get("Unspecified")["Val"]

        voter = voter_profile[idx]
        submission = cmd.VoteSubmission(value=vote_num, proposal_id=propID)
        req = {
            'voteSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, voter, req)
        pubkey = context['pubkeys'][voter]
        logging.info(f"Submitted vote {vote} pubkey {pubkey} prop {propID} voter {voter} {wallet_response}")
        if not 'txHash' in wallet_response:
            return wallet_response
        if not confirm_vote: continue
        vote_search = [v['Name'] for v in proposalVoteDict.values() if v['Val'] == vote_num][0]
        allow_time_for_block_to_return = 4

        # If vote closure time isn't set, assume essentially no timeout. (Still allow for network & data node update).
        if vote_closure_time == 0:
            tmout = time.time() + allow_time_for_block_to_return
        else:
            tmout = vote_closure_time + allow_time_for_block_to_return

        vstrm = utils.scan_events(busEventTypeDict.get("Vote")["Name"],
                                  search_list=[vote_search],
                                  tmout=tmout,
                                  prop=propID,
                                  rows_reqd=1)
        assert len(vstrm) > 0, f"Unable to locate vote {propID} {vote_search}"
        logging.info(f"Found proposal voter {voter} vote on event stream {propID} {vote_search}")
    return True


def NewAsset(context,
             proposer,
             voter,
             closeTimeOffset=8,
             enactTimeOffset=10,
             voteVal="Y",
             state="Enacted",
             maxDep=100000000,
             name="My New Asset",
             submit_only=False
             ):
    party = context["pubkeys"][proposer]

    prop_retry = 0
    prop_id = None
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        enactment_time = now + enactTimeOffset
        ref = utils.stringRand(15)

        logging.info(
            f"PROPOSING NEW ASSET Party {ref} {party} at state {utils.propstate(state)} submit_only={submit_only} - retry {prop_retry}")

        submission_success = NewBuiltInAsset_Proposal_Chain_Submission(
            context=context,
            trader=proposer,
            ref=ref,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=5,
            name=name,
            sym="GTK",
            totalSupply="100000000000",
            decimals=5,
            maxDeposit=maxDep,
        )

        if not submission_success:
            continue

        if submit_only:
            logging.info(f"NewAsset 'submission only' required - returning")
            return

        ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                 search_list=[],
                                 tmout=vote_closure_time,
                                 ref=ref,
                                 state='STATE_OPEN')
        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Open":
            return prop_id

        found_vote = SubmitVoteForProposal(
            voter_profile=voter,
            propID=prop_id,
            vote_profile=voteVal,
            context=context,
            vote_closure_time=vote_closure_time
        )

        if not found_vote:
            continue

        end_state = utils.proposalStateDict[state].get("Name")
        logging.info(f"Search for event containing final proposal state {end_state}")
        ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                 search_list=[],
                                 tmout=enactment_time + 10,
                                 ref=ref,
                                 state=end_state)
        if len(ebus) == 0:
            continue
        else:
            assert len(ebus) == 1, f"Unable to continue with proposal without one event"
        prop_id = json.loads(ebus[0])['proposal'].get('id')
        logging.info("Found {} Asset: {}".format(state, prop_id))
        return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


def UpdateNetworkParam(
        context,
        proposer,
        voter,
        closeTimeOffset=10,
        enactTimeOffset=12,
        valTimeOffset=0,
        voteVal="Y",
        state="Enacted",
        keyChange=None,
        valChange=None,
):
    party = context["pubkeys"][proposer]
    voter = [voter] if not type(voter) == list else voter
    prop_retry = 0
    prop_id = None
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        enactment_time = now + enactTimeOffset
        ref = utils.stringRand(15)

        logging.info(
            f"PROPOSING NETWORK PARAM CHANGE Party {party} {ref} at state {utils.propstate(state)} - retry {prop_retry}")

        submission_success = UpdateNetworkParam_Chain_Submission(
            context=context,
            trader=proposer,
            ref=ref,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=valTimeOffset,
            key=keyChange,
            val=valChange,
        )

        if not submission_success:
            continue

        ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                 search_list=[],
                                 tmout=vote_closure_time,
                                 ref=ref,
                                 state='STATE_OPEN')

        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Rejected" or state == "Open" or voter is None:
            return prop_id

        logging.info(f"time left to find vote {vote_closure_time - time.time()}")
        found_vote = SubmitVoteForProposal(
            voter_profile=voter,
            propID=prop_id,
            vote_profile=voteVal,
            context=context,
            vote_closure_time=vote_closure_time
        )

        if found_vote:
            # wait extended as delay between passed and enacted
            ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                     search_list=[],
                                     tmout=enactment_time + 10,
                                     ref=ref,
                                     state=utils.proposalStateDict[state].get("Name"))
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info("Found {} Asset: {}".format(state, prop_id))
            return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


class Oracle:
    def __init__(self,
                 context,
                 public_key,
                 settlement_key_name="price.BTC.value",
                 settlement_condition="Equals",
                 settlement_value="100",
                 termination_key_name="trading.termination",
                 termination_value="True"
                 ):
        self.context = context
        self.public_key = public_key
        self.settlement_key_name = settlement_key_name
        self.settlement_condition = settlement_condition
        self.settlement_value = settlement_value
        self.termination_key_name = termination_key_name
        self.termination_value = termination_value
        self.market_precision = 0

    @property
    def settlement_spec(self):
        return CreateOracleSpecForSettPrice(self.context,
                                            self.public_key,
                                            self.settlement_key_name,
                                            self.settlement_condition,
                                            self.settlement_value,
                                            )

    def send_settlement_price(self, price, precision=None):
        if precision is None:
            precision = self.market_precision
        scaled_price = marketsTrading.apply_market_precision(override_market_precision=precision, price=price)
        self.send_message({self.settlement_key_name: str(scaled_price)})

    @property
    def termination_spec(self):
        return CreateOracleSpecforTradingTerm(self.context,
                                              self.public_key,
                                              self.termination_key_name,
                                              self.termination_value,
                                              )

    @property
    def spec_binding(self):
        bindings = mrkt.OracleSpecToFutureBinding()
        bindings.settlement_price_property = self.settlement_key_name
        bindings.trading_termination_property = self.termination_key_name
        return bindings

    def send_message(self, message):
        payload = bytes(json.dumps(message), 'utf-8')
        msg = orcl.OracleDataSubmission(
            source="ORACLE_SOURCE_JSON",
            payload=payload,
        )
        req = {
            'oracleDataSubmission': MessageToDict(msg, including_default_value_fields=True)
        }
        logging.info("Sending oracle data message %s" % message)
        resp = walletsMod.wallet_sign_submit_txn_v2(self.context, self.public_key, req)
        logging.info(f"Submission response: {resp}")
        return resp


def CreateOracleSpecforTradingTerm(context,
                                   trader,
                                   termination_key_name="trading.termination",
                                   termination_value="True",
                                   termination_condition="Equals",
                                   termination_fltr_key_type="Boolean"
                                   ):
    try:
        condition = oracleCondOper.get(termination_condition)["Val"]
    except TypeError:
        raise AssertionError(f"Failed to convert termination condition - is {termination_condition} valid")

    cond2 = oracles.spec.Condition(
        value=termination_value, operator=condition
    )
    fltr = oracles.spec.Filter(
        key=oracles.spec.PropertyKey(), conditions=[cond2]
    )
    fltr.key.name = termination_key_name
    fltr.key.type = oraclePropKeyType.get(termination_fltr_key_type)["Val"]
    fltrs = [fltr]
    pubkeys = []
    if isinstance(trader, list):
        for each in trader:
            pubkeys.append(context["pubkeys"][each])
    else:
        pubkeys.append(context["pubkeys"][trader])
    orclSpecForTradingTermination = oracles.spec.OracleSpecConfiguration(
        pub_keys=pubkeys, filters=fltrs
    )
    return orclSpecForTradingTermination


def CreateOracleSpecForSettPrice(context,
                                 trader,
                                 settlement_key_name="price.BTC.value",
                                 settlement_condition="Equals",
                                 settlement_value="100",
                                 settlement_fltr_key_type="Integer"
                                 ):
    cond = oracles.spec.Condition(
        value=settlement_value, operator=oracleCondOper.get(settlement_condition)["Val"]
    )
    fltr = oracles.spec.Filter(
        key=oracles.spec.PropertyKey(), conditions=[cond]
    )
    fltr.key.name = settlement_key_name
    fltr.key.type = oraclePropKeyType.get(settlement_fltr_key_type)["Val"]
    fltrs = [fltr]
    pubkeys = []
    if isinstance(trader, list):
        for each in trader:
            pubkeys.append(context["pubkeys"][each])
    else:
        pubkeys.append(context["pubkeys"][trader])
    orclSpecForSettlementPrice = oracles.spec.OracleSpecConfiguration(
        pub_keys=pubkeys, filters=fltrs
    )
    return orclSpecForSettlementPrice


class OracleInternal(Oracle):
    """Internal oracle allows customisations on trading and settlement key and value types"""

    def __init__(self, context,
                 public_key,
                 termination_key_name="vegaprotocol.builtin.timestamp",
                 termination_value=None,  # timestamp with time.time() format
                 termination_condition="GtThanEqual",
                 termination_fltr_key_type="Timestamp",
                 settlement_key_name="oracle.test.settlement",
                 settlement_condition="GtThanEqual",
                 settlement_value="0",
                 settlement_fltr_key_type="Integer"
                 ):
        super().__init__(context,
                         public_key,
                         settlement_key_name,
                         settlement_condition,
                         settlement_value,
                         termination_key_name,
                         termination_value)
        self.termination_condition = termination_condition
        self.termination_fltr_key_type = termination_fltr_key_type
        self.settlement_fltr_key_type = settlement_fltr_key_type

    @property
    def settlement_spec(self):
        return CreateOracleSpecForSettPrice(self.context,
                                            self.public_key,
                                            self.settlement_key_name,
                                            self.settlement_condition,
                                            self.settlement_value,
                                            self.settlement_fltr_key_type
                                            )

    @property
    def termination_spec(self):
        return CreateOracleSpecforTradingTerm(self.context,
                                              self.public_key,
                                              self.termination_key_name,
                                              self.termination_value,
                                              self.termination_condition,
                                              self.termination_fltr_key_type
                                              )


def CreateFuture(context,
                 f_asset,
                 ins_quote,
                 trader=None,
                 oracle=None,
                 precision=0
                 ):
    if not oracle:
        oracle = Oracle(context, trader)
    fut = gov.FutureProduct(
        settlement_asset=f_asset,
        quote_name=ins_quote,
        oracle_spec_binding=oracle.spec_binding,
        oracle_spec_for_settlement_price=oracle.settlement_spec,
        oracle_spec_for_trading_termination=oracle.termination_spec,
        settlement_price_decimals=precision
    )
    return fut


def UpdateFuture(context,
                 ins_quote,
                 trader=None,
                 oracle=None,
                 precision=0
                 ):
    if not oracle:
        oracle = Oracle(context, trader)
    try:
        fut = gov.UpdateFutureProduct(
            quote_name=ins_quote,
            oracle_spec_binding=oracle.spec_binding,
            oracle_spec_for_settlement_price=oracle.settlement_spec,
            oracle_spec_for_trading_termination=oracle.termination_spec,
            settlement_price_decimals=precision
        )
    except Exception as future_build_err:
        logging.info(future_build_err)
        raise
    return fut


def UpdateNetworkParam_Chain_Submission(
        context, trader, ref, closeTimeOffSec, enactTimeOffSec, validTimeOffSec, key, val
):
    if validTimeOffSec >= closeTimeOffSec:
        sys.exit("validTimeOffSec >= closeTimeOffSec")
    submission = cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
            enactment_timestamp=calendar.timegm(time.gmtime())
                                + enactTimeOffSec,
            validation_timestamp=calendar.timegm(time.gmtime())
                                 + validTimeOffSec,
            update_network_parameter=gov.UpdateNetworkParameter(
                changes=vega.NetworkParameter(key=key, value=val)
            ),
        ),
        rationale=gov.ProposalRationale(
            description="Update network parameter"
        )
    )

    if ref:
        submission.reference = ref
    try:
        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(f"proposalSubmission signed and submitted {err}")
        if "txHash" not in err:
            return False
        else:
            return True
    except grpc.RpcError as e:
        if (
                e.code() == grpc.StatusCode.INTERNAL
                or e.code() == grpc.StatusCode.INVALID_ARGUMENT
        ):
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        raise e


def Exception_Vote_Proposal(context, errMsg, trader, propID, voteYN):
    # voteVal = None
    if voteYN.lower() == "y":
        voteVal = proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Val"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Val"]
    request = trd.PrepareVoteRequest(
        vote=gov.Vote(
            value=voteVal,
            party_id=context["pubkeys"][trader],
            proposal_id=propID,
        )
    )
    try:
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd.PrepareVote(request)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert errMsg in str(e_info.value)
    except Failed as exc:
        pass


def CheckVoteForProposalId(context, trader, propId, vote):
    req = trd.GetProposalByIDRequest(proposal_id=propId)
    now = time.time()
    voteCheck = False
    while now + 10 > time.time():
        resp = grpc_stub_trd_data().GetProposalByID(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        vl = jsons["data"][vote]
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                if (
                        jsons["data"][vote][j]["partyId"] == context["pubkeys"][trader]
                        and jsons["data"][vote][j]["proposalId"] == propId
                        and jsons["data"][vote][j]["value"]
                        == proposalVoteDict.get(vote.upper())["Name"]
                ):
                    logging.info(f"Found {vote} vote for prop/party on data-node")
                    voteCheck = True
            break
    return voteCheck


def GetVoteCountForProposalId(context, propId, vote, partyId=None):
    req = trd.GetProposalByIDRequest(proposal_id=propId)
    now = time.time()
    voteCount = 0
    while now + 10 > time.time():
        resp = grpc_stub_trd_data().GetProposalByID(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
        vl = jsons["data"][vote]
        if vl:
            for j in range(0, len(jsons["data"][vote])):
                if partyId:
                    if (
                            jsons["data"][vote][j]["partyId"]
                            == context["pubkeys"][partyId]
                            and jsons["data"][vote][j]["value"]
                            == proposalVoteDict.get(vote.upper())["Name"]
                    ):
                        voteCount += 1
                else:
                    voteCount += 1
            break
    return voteCount


def GetVoteCountForParty(propId, party, vote):
    req = trd.GetProposalByIDRequest(proposal_id=propId)
    resp = grpc_stub_trd_data().GetProposalByID(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    # logging.info("json is: ", jsons)
    voteCount = 0
    vl = jsons["data"][vote]
    # logging.info(vl)
    if vl:
        for j in range(0, len(jsons["data"][vote])):
            voteCount += 1
        return voteCount


def GetNewMarketIdFromPropStream(context, ref=None, state=None, tmout=None, prop=None):
    search_state = utils.proposalStateDict.get(state)["Name"]
    ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                             search_list=[],
                             ref=ref,
                             state=utils.proposalStateDict[state].get("Name"),
                             tmout=tmout + 10)
    assert len(ebus) > 0, f"Unable to find proposal for {ref} {state}"
    prop_id = json.loads(ebus[0])['proposal'].get('id')
    for event_str in ebus:
        event = json.loads(event_str, object_hook=lambda d: SimpleNamespace(**d))
        logging.info(f"Event state found {event.proposal.state} search state required {search_state}")
        # if event.proposal.state == 5 and search_state != 5:
        #     assert False, f"Proposal {event.proposal.reference} unexpectedly Declined"
        if search_state is not None and event.proposal.state != search_state:
            continue
        if ref is not None and event.proposal.reference != ref:
            continue
        logging.info(f'Found proposal {event.proposal.id} {event.proposal.state}')
        return event.proposal.id

    return None


def GetBusErrStream(estream=None):
    logging.info("Reading for Err Stream...")
    start = time.time()
    while time.time() - start < max_wait:
        try:
            for eprop in estream:
                eevts = eprop.events
                for eevent in eevts:
                    logging.info('error event %s' % eevent)

        except grpc.RpcError as e:
            logging.info("End of Error Stream")


def GetProposalByRef(context, ref=None, state=None, partyId=None):
    req = trd.GetProposalByReferenceRequest(reference=ref)
    try:
        resp = grpc_stub_trd_data().GetProposalByReference(req)
        jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    except grpc.RpcError as e:
        logging.info(str(e))
        assert False, str(e)
    if ref:
        assert jsons["data"]["proposal"]["reference"] == ref
    if state:
        assert (
                jsons["data"]["proposal"]["state"]
                == utils.proposalStateDict.get(state)["Name"]
        )
    assert jsons["data"]["proposal"]["ID"] != ""
    if partyId and partyId in context["pubkeys"]:
        assert (
                jsons["data"]["proposal"]["party_id"]
                == context["pubkeys"][partyId]
        )
        return jsons["data"]["proposal"]["id"]
    return None


def CheckFinalProposalState(context, ref, state, propId=None, partyId=None, rejectReason=None,
                            max_wait=max_wait):
    start = time.time()
    logging.info(f"Checking final proposal state is {state} propID {propId} or for ref {ref} waiting {max_wait}s")
    while time.time() - start < max_wait:
        try:
            if propId:
                req = trd.GetProposalByIDRequest(proposal_id=propId)
                resp = grpc_stub_trd_data().GetProposalByID(req)
                jsons = json.loads(
                    MessageToJson(resp, including_default_value_fields=True)
                )
                if rejectReason:
                    if not jsons["data"]["proposal"]["reason"] == proposalErrDict.get(rejectReason)["Name"]:
                        continue
                if not jsons["data"]["proposal"]["state"] == utils.proposalStateDict.get(state)["Name"]:
                    continue
                logging.info(f"Matched proposal with required state at {state}")
                return True
            else:
                req = trd.GetProposalByReferenceRequest(reference=ref)
                resp = grpc_stub_trd_data().GetProposalByReference(req)
                jsons = json.loads(
                    MessageToJson(resp, including_default_value_fields=True)
                )
                assert jsons["data"]["proposal"]["id"] != ""
                if partyId and partyId in context["pubkeys"]:
                    if not jsons["data"]["proposal"]["partyId"] == context["pubkeys"][partyId]:
                        continue
                if rejectReason:
                    if not jsons["data"]["proposal"]["reason"] == proposalErrDict.get(rejectReason)["Name"]:
                        continue
                if not jsons["data"]["proposal"]["state"] == utils.proposalStateDict.get(state)["Name"]:
                    continue
                logging.info(f"Matched proposal with required state at {state} (returning propID)")
                return jsons["data"]["proposal"]["id"]
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.INTERNAL:
                logging.info("Core - Internal error...Retry")
    return False


def NewBuiltInAsset_Proposal_Chain_Submission(
        context,
        trader,
        ref,
        closeTimeOffSec,
        enactTimeOffSec,
        validTimeOffSec,
        name,
        sym,
        totalSupply,
        decimals,
        maxDeposit,
):
    submission = cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
            enactment_timestamp=calendar.timegm(time.gmtime())
                                + enactTimeOffSec,
            validation_timestamp=calendar.timegm(time.gmtime())
                                 + validTimeOffSec,
            new_asset=gov.NewAsset(
                changes=assets.AssetDetails(
                    name=name,
                    symbol=sym,
                    total_supply=totalSupply,
                    decimals=decimals,
                    quantum="1",
                    builtin_asset=assets.BuiltinAsset(
                        max_faucet_amount_mint=str(maxDeposit),
                    )
                )
            ),
        ),
        rationale=gov.ProposalRationale(
            description="New asset"
        )
    )

    if ref:
        submission.reference = ref

    req = {
        'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"New asset proposal {ref} submitted {req} with {err}")
    if "txHash" not in err:
        return False
    else:
        return True


def NewERC20Asset_Proposal_Chain_Submission(
        context,
        trader,
        ref,
        closeTimeOffSec,
        enactTimeOffSec,
        validTimeOffSec,
        name,
        sym,
        totalSupply,
        decimals,
        maxDeposit,

    ):
    submission = cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
            enactment_timestamp=calendar.timegm(time.gmtime())
                                + enactTimeOffSec,
            validation_timestamp=calendar.timegm(time.gmtime())
                                 + validTimeOffSec,
            new_asset=gov.NewAsset(
                changes=assets.AssetSource(erc20=assets.ERC20(contract=""))
            ),
        ),
        rationale=gov.ProposalRationale(
            description="New asset"
        )
    )

    if ref:
        submission.reference = ref

    req = {
        'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
    }

    walletsMod.wallet_sign_submit_txn_v2(trader, req)
    logging.info("New ERC20 asset proposal signed and submitted")

def Exception_NewBuiltInAsset_Proposal(
        context, trader=None,
        ref=None,
        errMsg=None,
        closeTimeOffSec=None,
        enactTimeOffSec=None,
        validTimeOffSec=None,
        name=None,
        sym=None,
        totalSupply=None,
        decimals=None,
        maxDeposit=None,
):
    submission = cmd.ProposalSubmission(
        terms=gov.ProposalTerms(
            closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
            enactment_timestamp=calendar.timegm(time.gmtime())
                                + enactTimeOffSec,
            validation_timestamp=calendar.timegm(time.gmtime())
                                 + validTimeOffSec,
            new_asset=gov.NewAsset(
                changes=assets.AssetDetails(builtin_asset=assets.BuiltinAsset())
            ),
        ),
        rationale=gov.ProposalRationale(
            description="New asset"
        )
    )

    if name:
        submission.terms.new_asset.changes.name = name
    if sym:
        submission.terms.new_asset.changes.symbol = sym
    if totalSupply:
        submission.terms.new_asset.changes.total_supply = (
            totalSupply
        )
    if decimals:
        try:
            submission.terms.new_asset.changes.decimals = (
                decimals
            )
        except ValueError:
            pass
    if maxDeposit:
        submission.terms.new_asset.changes.builtin_asset.max_faucet_amount_mint = str(
            maxDeposit
        )
    if ref:
        submission.reference = ref

    req = {
        'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    logging.info(f"New asset proposal {ref} submitted {req} with {err}")


def CheckNetworkParam(key, val, wait=0):
    logging.info(f"Checking network param {key} = {val}")
    resp = apiMod.GetNetworkParams()
    paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    now = time.time()
    while time.time() < now + wait:
        if len(paramVal) > 0:
            break
        time.sleep(0.2)
        resp = apiMod.GetNetworkParams()
        paramVal = [x["value"] for x in resp["networkParameters"] if x["key"] == key]
    assert len(paramVal) > 0, f"Network param not found: {key}"
    logging.info(f"Found network param set to: {paramVal[0]}")
    return val == paramVal[0]


def check_network_limits(key, val, wait=0):
    logging.info(f"Checking network limits {key} = {val}")
    resp = apiMod.get_network_limits()
    try:
        paramVal = resp['networkLimits'][key]
    except KeyError:
        logging.info(f"{key} does not exist in the network limits response")
        return False
    now = time.time()
    while time.time() < now + wait:
        if len(paramVal) > 0:
            break
        time.sleep(0.2)
        resp = apiMod.get_network_limits()
        paramVal = resp['networkLimits'][key]
    logging.info(f"Found network limit set to: {paramVal}")
    return val == paramVal


def NoProposalByRef(ref):
    logging.info("Checking no proposal created for ref %s" % ref)
    time.sleep(4)
    req = trd.GetProposalByReferenceRequest(reference=ref)
    try:
        with pytest.raises(ValueError) as e_info:
            try:
                grpc_stub_trd_data().GetProposalByReference(req)
            except grpc.RpcError as e:
                if e.code() == grpc.StatusCode.INTERNAL:
                    exceptionHandler.get_status_metadata(e)
                else:
                    raise e
            except Exception as e:
                raise e
        assert "proposal not found" in str(e_info.value)
        logging.info("%s" % str(e_info.value))
    except Failed as exc:
        pass


def Vote_Proposal_Chain_Submission(context, vstrm, trader, propID, voteYN):
    if voteYN.lower() == "y":
        voteVal = proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Val"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Val"]

    submission = cmd.VoteSubmission(value=voteVal, proposal_id=propID)
    req = {
        'voteSubmission': MessageToDict(submission, including_default_value_fields=True)
    }
    wallet_response = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
    if vstrm is None:
        return True
    return Vote_Registered_Proposal(context, vstrm, trader, propID, voteYN)


def Vote_Registered_Proposal(context, vstrm, trader, propID, voteYN):
    if voteYN.lower() == "y":
        voteVal = proposalVoteDict.get("Yes")["Val"]
    elif voteYN.lower() == "n":
        voteVal = proposalVoteDict.get("No")["Val"]
    else:
        voteVal = proposalVoteDict.get("Unspecified")["Val"]
    # start = time.time()
    # while time.time() - start < conftest.max_wait:
    for vote in vstrm:
        evts = vote.events
        # print('Vote Events are: ', evts)
        for event in evts:
            # print("Found vote: ", event)
            if event.vote.party_id == context["pubkeys"][trader]:
                if (
                        event.vote.proposal_id == propID
                        and event.vote.value == voteVal
                ):
                    assert event.vote.timestamp != ""
                    return True
    return False


def NewFreeFormProposal(
        context,
        proposer,
        voter,
        closeTimeOffset=6,
        enactTimeOffset=None,
        valTimeOffset=0,
        voteVal="Y",
        state="Enacted",
        url=None,
        description=None,
        hash=None
):
    party = context["pubkeys"][proposer]

    prop_retry = 0
    prop_id = None
    while prop_retry <= max_prop_retry:

        prop_retry += 1

        now = time.time()
        vote_closure_time = now + closeTimeOffset
        if enactTimeOffset:
            enactment_time = now + enactTimeOffset
        else:
            enactment_time = now
        ref = utils.stringRand(15)

        logging.info(
            f"PROPOSING NEW FREEFORM GOVERNANCE Proposal Party {party} {ref} at state {utils.propstate(state)} - retry {prop_retry}")

        submission_success = NewFreeFormProposal_Chain_Submission(
            context=context,
            trader=proposer,
            ref=ref,
            closeTimeOffSec=closeTimeOffset,
            enactTimeOffSec=enactTimeOffset,
            validTimeOffSec=valTimeOffset,
            url=url,
            description=description,
            hash=hash
        )
        if submission_success == True:
            logging.info(f"Proposal submission status is {submission_success}")
        else:
            return submission_success

        ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                 search_list=[],
                                 tmout=vote_closure_time,
                                 ref=ref,
                                 state='STATE_OPEN')

        if len(ebus) == 0:
            continue
        else:
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info(f"Proposal Id = {prop_id}")

        if prop_id is None:
            return None

        if state == "Rejected" or state == "Open" or voter is None:
            return prop_id

        logging.info(f"time left to find vote {vote_closure_time - time.time()}")
        found_vote = SubmitVoteForProposal(
            context,
            voter_profile=voter,
            propID=prop_id,
            vote_profile=voteVal,
            vote_closure_time=int(vote_closure_time)
        )

        if found_vote:
            # wait extended as delay between passed and enacted
            ebus = utils.scan_events(busEventTypeDict.get("Proposal")["Name"],
                                     search_list=[],
                                     tmout=enactment_time + 10,
                                     ref=ref,
                                     state=utils.proposalStateDict[state].get("Name"))
            if len(ebus) == 0:
                continue
            else:
                assert len(ebus) == 1, f"Unable to continue with proposal without one event"
            prop_id = json.loads(ebus[0])['proposal'].get('id')
            logging.info("Found {} Asset: {}".format(state, prop_id))
            return prop_id
    assert False, f"Unable to process proposal trx after {max_prop_retry} retries"


def NewFreeFormProposal_Chain_Submission(
        context, trader, ref, closeTimeOffSec, enactTimeOffSec, validTimeOffSec, url, description, hash
):
    if validTimeOffSec >= closeTimeOffSec:
        sys.exit("validTimeOffSec >= closeTimeOffSec")

    if enactTimeOffSec == None:
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                new_freeform=gov.NewFreeform(),
            ),
            rationale=gov.ProposalRationale(
                description=description,
                url=url,
                hash=hash
            )
        )
    else:
        submission = cmd.ProposalSubmission(
            terms=gov.ProposalTerms(
                closing_timestamp=calendar.timegm(time.gmtime()) + closeTimeOffSec,
                validation_timestamp=calendar.timegm(time.gmtime())
                                     + validTimeOffSec,
                enactment_timestamp=calendar.timegm(time.gmtime())
                                    + enactTimeOffSec,
                new_freeform=gov.NewFreeform(),
            ),
            rationale=gov.ProposalRationale(
                description=description,
                url=url,
                hash=hash
            )
        )

    if ref:
        submission.reference = ref
    try:
        req = {
            'proposalSubmission': MessageToDict(submission, including_default_value_fields=True)
        }
        err = walletsMod.wallet_sign_submit_txn_v2(context, trader, req)
        logging.info(f"proposalSubmission signed and submitted {err}")
        if "txHash" not in err:
            return err
        else:
            return True
    except grpc.RpcError as e:
        if (
                e.code() == grpc.StatusCode.INTERNAL
                or e.code() == grpc.StatusCode.INVALID_ARGUMENT
        ):
            exceptionHandler.get_status_metadata(e)
        else:
            raise e
    except Exception as e:
        return str(e)


def GetProposalByID(propID=None, extra_wait=0, expect_err=None):
    req = trd.GetProposalByIDRequest(proposal_id=propID)
    now = time.time()
    while time.time() < now + (extra_wait + 10):
        try:
            resp = grpc_stub_trd_data().GetProposalByID(req)
            jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
            if expect_err is None:
                return jsons
            else:
                raise AssertionError(f"Did not receive expected error: {expect_err}")
        except grpc.RpcError as e:
            if expect_err:
                assert expect_err in str(e)
                logging.info(f"Found expected error when querying proposal ID: {expect_err}")
                return
            logging.info(str(e))
    logging.info(f"Failed to return a response from GetProposalByID {propID}")


def wait_for_proposal_votes(prop_id, no=0, yes=0, wait=5):
    now = time.time()
    prop = GetProposalByID(prop_id)
    while time.time() < now + wait:
        if len(prop['data']['no']) == no and len(prop['data']['yes']) == yes:
            break
        logging.info(f"Did not find expected number of proposal votes.")
        time.sleep(0.2)
        prop = GetProposalByID()
    logging.info(f"Found {len(prop['data']['no'])} no and {len(prop['data']['no'])} no votes.")
    assert len(prop['data']['no']) == no and len(prop['data']['yes']) == yes


def wait_for_proposal_state(prop_id, state="STATE_OPEN", wait=5):
    now = time.time()
    prop = GetProposalByID(prop_id)
    while time.time() < now + wait:
        if prop['data']['proposal']['state'] == state:
            break
        logging.info(f"Did not find expected proposal state.")
        time.sleep(0.2)
        prop = GetProposalByID(prop_id)
    logging.info(f"Found proposal state: {prop['data']['proposal']['state']}")
    assert prop['data']['proposal']['state'] == state


def minimum_proposer_stake(type='np'):
    genesis = Genesis()
    rp = 0
    if type == 'np':
        rp = Decimal(genesis.governance_proposal_updateNetParam_minProposerBalance)
    if type == 'market':
        rp = Decimal(genesis.governance_proposal_market_minProposerBalance)
    if type == 'update_market':
        rp = Decimal(genesis.governance_proposal_updateMarket_minProposerBalance)
    if type == 'asset':
        rp = Decimal(genesis.governance_proposal_asset_minProposerBalance)
    return int(rp)


def token_threshold(type='np'):
    token = modules.smartContractsMod.contractMod.Token()
    total_supply = token.totalSupply()
    genesis = Genesis()
    rp = 0
    if type == 'np':
        rp = Decimal(genesis.governance_proposal_updateNetParam_requiredParticipation)
    if type == 'market':
        rp = Decimal(genesis.governance_proposal_market_requiredParticipation)
    if type == 'update_market':
        rp = Decimal(genesis.governance_proposal_updateMarket_requiredParticipation)
    if type == 'asset':
        rp = Decimal(genesis.governance_proposal_asset_requiredParticipation)
    threshold = total_supply * rp
    return int(threshold)


def param_change(context, keyChange, valChange, proposer=None, voter=None, limit=False, **kwargs):
    if proposer is None:
        prep_data.stakeholders(context)
        proposer = context['valid_proposer'][0][0]
        voter_profile = proposer
    else:
        voter_profile = voter
    proposal = NetworkParam(context, keyChange=keyChange, valChange=str(valChange), **kwargs)
    response = proposal.propose(proposer, voter_profile=voter_profile, state='Enacted', limit=limit)
    CheckNetworkParam(keyChange, valChange)
    return response


def reset_network_params(context):
    if "param_changes" in context:
        l = len(context['param_changes'])
        logging.info(f"Resetting {l} network param changes if required....")
        for dict_list_item in context['param_changes']:
            for key, val in dict_list_item.items():
                if apiMod.return_network_param(key) != val:
                    logging.info(f"Resetting param {key} to {val}")
                    param_change(context, key, val)


def get_list_asset_bundle(proposal_id):
    """Returns the bundle for the given (enacted) proposal id for an ERC20 asset."""
    req = trdv2.GetERC20ListAssetBundleRequest(asset_id=proposal_id)
    resp = grpc_stub_trd_data_v2().GetERC20ListAssetBundle(req)
    jsons = json.loads(MessageToJson(resp, including_default_value_fields=True))
    return jsons
