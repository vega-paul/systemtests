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

    def assets(self, context, state="Enacted", prefix="AssetID", create_new=False):
        asset = f'{prefix}_{state}'
        if asset not in context or create_new:
            get_stakeholder = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
            available_stakeholders = self._map_stakeholders(context, get_stakeholder,
                                                           force_new=False)

            proposer = available_stakeholders[0][0]
            voter = available_stakeholders[1][0]

            context[asset] = governMod.NewAsset(context,
                                                proposer=proposer,
                                                voter=voter,
                                                state=state)
            update_asset_balances = self._map_deposit_assets(context, [proposer, voter], asset)
            logging.info(f"DepositAsset map response {update_asset_balances}")
            return update_asset_balances
        else:
            found_asset = context[asset]
            logging.info(f"Reuse entity {asset} assetId {found_asset}")
            return found_asset

    def _map_deposit_assets(self, context, partys, asset="AssetID_Enacted", amount=100000000):
        if not asset in context:
            asset_workers = self.assets(context, create_new=True)
        pool_instance = utils.return_pool(workers=len(partys))
        logging.info(f"Pool starmap DepositAsset {partys} {asset} {amount}")
        deposit_worker_tasks = pool_instance.starmap(astsMod.DepositAsset,
                                                     [(context, None, party,
                                                       context["walletsPubKeys"][party],
                                                       context[asset],
                                                       amount) for
                                                      party in partys])
        pool_instance.close()
        return deposit_worker_tasks

    def _map_stakeholders(self, context, get_stakeholder, force_new, deposit=True):
        holder_list = [get_stakeholder] if type(get_stakeholder) is tuple else get_stakeholder
        processing_list = []
        existing_stakeholders = []
        for stake_tuple in holder_list:
            stakeholder_type = stake_tuple[0]
            number_stake_holder = int(stake_tuple[1])
            tokens_staked = int(stake_tuple[2])
            existing_stakeholders = context.get(stakeholder_type, {})
            len_existing_stakeholders = len(existing_stakeholders)
            if len_existing_stakeholders >= number_stake_holder and not force_new:
                logging.info(f"Reuse entity {stakeholder_type} stakeholders {existing_stakeholders}")
                return existing_stakeholders

            processing_list.extend(
                [(st, stakeholder_type, tokens_staked, None, None) for st in range(number_stake_holder)])
        process_count = len(processing_list)
        if process_count > 0:
            logging.info(f"Pool starmap stakeholders {processing_list}")
            pool_instance = utils.return_pool(workers=process_count)
            stake_worker_tasks = pool_instance.starmap(stakingMod.set_stake_holder,
                                                       [(context, tuple[2], eth_index, None, None, tuple[4], tuple[3])
                                                        for eth_index, tuple in
                                                        enumerate(processing_list)])

            pool_instance.close()
            logging.info(f"set_stake_holder map response {stake_worker_tasks}")
            partys_need_balances = []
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
                partys_need_balances.append(stake_holder)
            if deposit:
                deposit_balances = self._map_deposit_assets(context, partys_need_balances)
            return [(id[0], id[1]) for id in stake_worker_tasks]
        return existing_stakeholders

    def market(self, context,
               state="Enacted",
               prefix="MarketID",
               asset_to_use='AssetID_Enacted',
               closeTimeOffset=10,
               enactTimeOffset=12,
               create_new=False,
               continuous=True):

        market = f"{prefix}_{state}"
        if not market in context or create_new:
            get_stakeholder = ("valid_proposer", 2, context["spam_protection_proposal_min_tokens"])
            available_stakeholders = self._map_stakeholders(context, get_stakeholder,
                                                           force_new=False)
            proposer = available_stakeholders[0][0]
            voter = available_stakeholders[1][0]

            liqProv = marketsTrading.GetLiqProfile(provider=proposer)

            if not asset_to_use in context:
                asset_response = self.assets(context, create_new=True)

            context[market] = governMod.NewMarket(context,
                                                  proposer=proposer,
                                                  voter=voter,
                                                  assetId=context[asset_to_use],
                                                  liqProv=liqProv,
                                                  state=state,
                                                  closeTimeOffset=closeTimeOffset,
                                                  enactTimeOffset=enactTimeOffset)
            if continuous:
                ordersMod.EndOpenAuction(context, context[market], context["traders"], openBook=True)
                ordersMod.EndAuction(context, context[market], context["traders"])
        else:
            found_market = context[market]
            state = marketsTrading.GetMarketData(marketId=context[market], marketData='marketTradMode')
            if state != 'TRADING_MODE_CONTINUOUS':
                ordersMod.CancelOrdersResetMarket(context, context[market])
            marketsTrading.market_check(context, marketId=context[market])
            logging.info(f"Reuse entity {market} market {found_market}")
        return context[market]

    def traders(self, context, count=1, deposit=None):
        logging.info(f"Creating trader {count} set")
        build_list = []
        if not "walletsPubKeys" in context:
            context["walletsPubKeys"] = {}
            context["traders"] = []
        for tr in range(count):
            user = utils.stringRand(10)
            pubKey = walletsMod.wallet_create_auth(user, good_pass)
            # context["walletsPubKeys"].update({user: pubKey})
            context["walletsPubKeys"][user] = pubKey
            context["traders"].append(user)
            build_list.append(user)
        if deposit:
            deposit_tasks = self._map_deposit_assets(context, build_list, asset="AssetID_Enacted", amount=100000000)

        logging.info(f"{count} trader(s) setup")

        return build_list
