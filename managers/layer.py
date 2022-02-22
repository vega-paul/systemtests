import time
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.smartContractsMod import stakingMod
from modules.utils import utils
from settings import *
import logging


class Prep_data():

    def traders(self,
                context,
                count=1,
                deposit=False,
                update_balance=False,
                asset_to_deposit="AssetID_Enacted",
                deposit_amount=100000000,
                trader_type='traders',
                new_trader_set=False):
        logging.info(f"Creating traders - {count} of type {trader_type}")
        if USE_CACHE:
            logging.warning("-----------------CACHE IS ENABLED--------------- This is faster, but may break your tests. Turn off if you don't know what you're doing.")
        # If using the cache, take (possibly dangerous) shortcuts and don't top up balances.
        new_trader_set = new_trader_set and not USE_CACHE
        deposit = deposit and not USE_CACHE
        if new_trader_set:
            logging.info(f"Creating traders - new set required")
            context[trader_type] = []
        build_list = []
        if not "walletsPubKeys" in context:
            context["walletsPubKeys"] = {}
        if trader_type in context:
            if count <= len(context[trader_type]):
                if not update_balance:
                    logging.info(f'Creating traders - returning {count} found {trader_type} list')
                    return context[trader_type][:count]
        else:
            context[trader_type] = []
        for tr in range(count):
            user = utils.stringRand(10)
            pubKey = walletsMod.wallet_create_auth(user, good_pass)
            context["walletsPubKeys"][user] = pubKey
            context[trader_type].append(user)
            build_list.append(user)
        if deposit:
            logging.info(f"Creating traders - will deposit {deposit_amount} to asset {asset_to_deposit}")
            self.deposit_assets(context, build_list, asset=asset_to_deposit, amount=deposit_amount)
        logging.info(f"Creating traders - complete {build_list}")
        return build_list if len(build_list) > 1 else build_list[0]

    def create_asset(self, context, state="Enacted", prefix="AssetID", create_new=False):
        create_new = create_new and not USE_CACHE
        asset = f'{prefix}_{state}'
        logging.info(f"Create asset - {asset} force create {create_new}")
        if asset not in context or create_new:
            logging.info("Create asset - checking for stakeholders")
            stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
            available_stakeholders = self.stakeholders(context, stakeholder_type,
                                                       force_new=False)
            logging.info("Create asset - stakeholders now available")
            proposer = available_stakeholders[0][0]
            voter = available_stakeholders[1][0]
            if not asset in context:
                logging.info("Create asset - in progress")
                context[asset] = governMod.NewAsset(context,
                                                    proposer=proposer,
                                                    voter=voter,
                                                    state=state)
            found_asset = context[asset]
        else:
            found_asset = context[asset]
            logging.info(f"Create asset - found asset {found_asset}")
        return found_asset

    def deposit_assets(self, context, partys, asset="AssetID_Enacted", amount=100000000):
        logging.info(f"Deposit asset - {amount} balance to asset {asset} for partys {partys}")
        if not asset in context:
            logging.info(f"Deposit asset - creating {asset} asset")
            asset_workers = self.create_asset(context, create_new=True)
        pool_instance = utils.return_pool(workers=len(partys))
        logging.info(f"Deposit asset - in progress {partys}")
        deposit_worker_tasks = pool_instance.starmap(astsMod.DepositAsset,
                                                     [(context, None, party,
                                                       context["walletsPubKeys"][party],
                                                       context[asset],
                                                       amount) for
                                                      party in partys])
        pool_instance.close()
        logging.info(f"Deposit asset - {asset} complete")
        return deposit_worker_tasks

    def stakeholders(self, context, stakeholder_type='stake_holder', force_new=False, deposit=True):
        # If using the cache, take (possibly dangerous) shortcuts and don't top up balances.
        force_new = force_new and not USE_CACHE
        deposit = deposit and not USE_CACHE
        logging.info(f"Create stakeholders - force new {force_new}")
        holder_list = [stakeholder_type] if type(stakeholder_type) is tuple else [
            (stakeholder_type, 2, context['spam_protection_proposal_min_tokens'])]
        processing_list = []
        existing_stakeholders = []
        for stake_tuple in holder_list:
            stakeholder_type = stake_tuple[0]
            if force_new:
                context[stakeholder_type] = []
            number_stake_holder = int(stake_tuple[1])
            tokens_staked = int(stake_tuple[2])
            existing_stakeholders = context.get(stakeholder_type, {})
            len_existing_stakeholders = len(existing_stakeholders)
            if len_existing_stakeholders >= number_stake_holder and not force_new:
                logging.info(
                    f"Create stakeholders - Found entities for {stakeholder_type} stakeholders {existing_stakeholders}")
                return existing_stakeholders

            processing_list.extend(
                [(st, stakeholder_type, tokens_staked, None, None) for st in range(number_stake_holder)])
        process_count = len(processing_list)
        if process_count > 0:
            logging.info(f"Create stakeholders - in progress - {processing_list}")
            pool_instance = utils.return_pool(workers=process_count)
            stake_worker_tasks = pool_instance.starmap(stakingMod.set_stake_holder,
                                                       [(context, tuple[2], eth_index)
                                                        for eth_index, tuple in
                                                        enumerate(processing_list)])

            pool_instance.close()
            parties_need_balances = []
            for idx, return_tuple in enumerate(stake_worker_tasks):
                processed = processing_list[idx]
                stakeholder_type = processed[1]
                stake_holder = return_tuple[0]
                eth_account = return_tuple[2]
                pubKey = return_tuple[1]
                context["walletsPubKeys"][stake_holder] = pubKey
                context.setdefault(stakeholder_type, [])
                stake_eth = (stake_holder, eth_account)
                context[stakeholder_type].append(stake_eth)
                parties_need_balances.append(stake_holder)
            if deposit:
                logging.info(f"Create stakeholders - deposit balances for asset - {parties_need_balances}")
                deposit_balances = self.deposit_assets(context, parties_need_balances)
            return [(id[0], id[1], id[2]) for id in stake_worker_tasks]
        return existing_stakeholders

    def market(self, context,
               state="Enacted",
               prefix="MarketID",
               asset_to_use='AssetID_Enacted',
               closeTimeOffset=6,
               enactTimeOffset=8,
               create_new=False,
               continuous=True,
               reset=False,
               price_monitoring=False):
        create_new = create_new and not USE_CACHE
        market = f"{prefix}_{state}"
        logging.info(f"Create market - {market} - force new {create_new}")
        if not market in context or create_new:
            if not asset_to_use in context:
                logging.info(f"Create market - No existing asset {asset_to_use}")
                self.create_asset(context, create_new=True)

            stakeholder_type = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
            available_stakeholders = self.stakeholders(context, stakeholder_type,
                                                       force_new=False)
            proposer = available_stakeholders[0][0]
            self._top_up_stakeholders_if_needed([proposer], asset_to_use)
            voter = available_stakeholders[1][0]
            liqProv = marketsTrading.GetLiqProfile(provider=proposer)
            if price_monitoring:
                horizon = [5]
                probability = [0.95]
                auctExt = [6]
                sgm=2.0
            else:
                horizon = probability = auctExt = None
                sgm = 1.5
            logging.info(f"Create market - {market} - in progress")
            context[market] = governMod.NewMarket(context,
                                                  proposer=proposer,
                                                  voter=voter,
                                                  assetId=context[asset_to_use],
                                                  liqProv=liqProv,
                                                  state=state,
                                                  closeTimeOffset=closeTimeOffset,
                                                  enactTimeOffset=enactTimeOffset,
                                                  sgm=sgm,
                                                  horizon=horizon,
                                                  probability=probability,
                                                  auctExt=auctExt
                                                  )
            if continuous:
                logging.info(f"Create market - {market} - adding liquidity")
                if 'traders' not in context:
                    context['traders'] = []
                ordersMod.reset_market(context, market=context[market])

        else:
            logging.info(f"Create market - {market} - found existing")
            found_market = context[market]
            state_reqd = "TRADING_MODE_CONTINUOUS" if continuous else "TRADING_MODE_MONITORING_AUCTION"
            if reset or USE_CACHE:  # If we're using the cache, we want to reset the market instead of creating new.
                logging.info(f"Create market - {market} - resetting order book and price data")
                ordersMod.reset_market(context, market=found_market, state_reqd=state_reqd)
            md = marketsTrading.GetMarketData(marketId=context[market])
            assert md[
                       'marketTradingMode'] == state_reqd, f"Create market - {market} - not {state_reqd}!!!! Found {md['marketTradingMode']}"
            logging.info(md)
        return context[market]

    def _top_up_stakeholders_if_needed(self, stakeholders, asset, min_required=5000000):
        stakeholder_balances = accountsMod.get_balances(stakeholders, asset=self.context[asset])
        logging.info(f"Proposer asset balance is: {stakeholder_balances}")
        top_up = [(s, b) for s, b in zip(stakeholders, stakeholder_balances) if b < min_required]

        if top_up:
            parties = [t[0] for t in top_up]
            logging.info(f"Topping up stakeholders: {parties}. Balances were: {[t[1] for t in top_up]}")
            self.deposit_assets(self.context, parties, asset=asset)
        else:
            logging.info(f"Determined stakeholders do not need topping up.")


    def pool_np_proposals(self, context, profile, a_sync=False):
        logging.info(f"Create NP proposals - submitting - {profile}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap
        _props = _pool_call(governMod.UpdateNetworkParam, [(context,
                                                            param[0], param[1], param[2], param[3], param[4], param[5],
                                                            param[6], param[7], param[8])
                                                           for param in profile])
        logging.info(f"Create NP Proposals - submitted - {(time.time() - _now)}s")
        return _props

    def pool_delegations(self, context, profile, proposers, a_sync=False):
        logging.info(f"Create stake delegation/nominations - submitting - {profile}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap
        all_nodes = apiMod.get_node_details()
        _hash = _pool_call(stakingMod.Delegate_Submission, [(context,
                                                             all_nodes[param[0]].get('id'),
                                                             proposers[param[1]],
                                                             str(param[2]).encode('utf-8'))
                                                            for param in profile])
        logging.info(f"Create stake delegation/nominations - submitted - {(time.time() - _now)}s")
        return _hash

    def pool_erc20Deposits(self, context, profile, traders, traders_eth, a_sync=False):
        logging.info(f"Depositing assets to vega - submitting - {profile}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap

        _contract_logs = _pool_call(stakingMod.erc20_deposits, [(context,
                                                                 traders[param[0]],
                                                                 traders_eth[param[0]],
                                                                 param[1])
                                                                for param in profile])
        logging.info(f"Depositing assets - submitted - {(time.time() - _now)}s")
        return _contract_logs

    def pool_erc20Withdrawals(self, context, profile, traders, traders_eth, a_sync=False):
        logging.info(f"Withdrawing assets from vega- submitting - {profile}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap

        # there must be enough unique eth accounts to support running the contract withdrawals
        # concurrently using the eth account - hence we use a unique index for each worker
        _contract_logs = _pool_call(stakingMod.erc20_withdrawals, [(context,
                                                                    traders[param[0]],
                                                                    traders_eth[param[0]],
                                                                    param[1])
                                                                   for eth_index, param in enumerate(profile)])
        logging.info(f"Withdrawing assets from vega - submitted - {(time.time() - _now)}s")
        return _contract_logs
