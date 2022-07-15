import time
from modules.acctsMod import accountsMod
from modules.apiMod import apiMod
from modules.govMod import governMod
from modules.orderMod import ordersMod
from modules.marketTrad import marketsTrading
from modules.walletMod import walletsMod
from modules.assetsMod import astsMod
from modules.smartContractsMod import contractMod
from modules.utils import utils
from settings import *
from modules.genMod import genesis
import logging


np = genesis.Genesis()


class Prep_data:
    # Default is no additional traders to cancel orders for. ordersMod.reset_market pays attention to this variable.
    cancel_traders = None

    def traders(
            self,
            context,
            count=1,
            deposit=None,
            update_balance=False,
            asset_to_deposit="AssetID",
            deposit_amount=100000000,
            trader_type="traders",
            new_trader_set=False,
    ):
        if USE_CACHE:
            logging.warning(
                "-----------------CACHE IS ENABLED--------------- This is faster, but may break your tests. Turn off if you don't know what you're doing."
            )
        # If using the cache, take (possibly dangerous) shortcuts and don't top up balances.
        new_trader_set = new_trader_set
        deposit = deposit and not USE_CACHE
        if deposit is False:
            # Deposit = None is default, which means deposit if new, don't if old. In that case, leave the default
            # deposit amount.
            deposit_amount = 0
        if new_trader_set or trader_type not in context:
            logging.info(f"Trader processing - {count} new {trader_type} entities required")
            context[trader_type] = []

        if count <= len(context[trader_type]):
            if not update_balance:
                logging.info(
                    f"Trader processing - returning {count} found {trader_type} list"
                )
                return context[trader_type][:count]
            else:
                logging.info(f"Trader processing - attempting trader balance top up {deposit_amount} for type {trader_type}")
        else:
            logging.info("Trader processing - didn't find enough traders. Adding more and topping up all traders.")
            deposit = True if deposit is None else deposit
            for tr in range(count - len(context[trader_type])):
                user = utils.stringRand(10)
                pubKey = walletsMod.wallet_create_auth(user, good_pass)
                context["pubkeys"][user] = pubKey
                context[trader_type].append(user)
        users_to_top_up = context[trader_type][:count]
        build_list = [(u, deposit_amount) for u in users_to_top_up]
        if deposit and asset_to_deposit:
            logging.info(
                f"Trader processing - will deposit {deposit_amount} to asset {asset_to_deposit} for {users_to_top_up}"
            )
            self.deposit_assets(context, build_list, asset=asset_to_deposit)
        else:
            logging.info(f"No deposit due to args: {(deposit, asset_to_deposit)}")
        logging.info(f"Trader processing - complete {build_list}")
        return [trader[0] for trader in build_list]

    def create_asset(
        self, context, state="Enacted", asset_name="AssetID", create_new=False, **kwargs
    ):
        create_new = create_new and not USE_CACHE
        logging.info(f"Create asset - {asset_name} force create {create_new}")
        if asset_name not in context or create_new:
            logging.info("Create asset - checking for stakeholders")
            stakeholder_type_to_use = "valid_proposer"
            stakeholders = context.get(stakeholder_type_to_use, [])
            if len(stakeholders) == 0:
                stakeholder_type = (
                    stakeholder_type_to_use,
                    2,
                    int(governMod.token_threshold(type="Asset")),
                )
                stakeholders = self.stakeholders(
                    context, stakeholder_type, force_new=False, deposit=True, asset_to_deposit=asset_name
                )
            logging.info(
                f"Create asset - {stakeholder_type_to_use} stakeholders available"
            )
            proposer = stakeholders[0][0]
            if not asset_name in context:
                logging.info("Create asset - in progress")
                asset = governMod.Asset(context, **kwargs)
                asset.propose(proposer, state=state)
                try:
                    assetId = asset.id
                except AttributeError:
                    raise AssertionError(f"Asset proposal failed")
                context[asset_name] = assetId
            found_asset = context[asset_name]

        else:
            logging.info(f"Create asset - found {context[asset_name]} skip create")
            found_asset = context[asset_name]
        logging.info(f"Create asset - complete {found_asset}")
        return found_asset

    def deposit_assets(self, context, partys, asset="AssetID"):
        if not asset in context:
            logging.info(f"Deposit asset - creating {asset} asset")
            self.create_asset(context, asset_name=asset)
        asset_id = context[asset]
        if not isinstance(asset_id, str):
            asset_id = asset_id.vega_asset_id
        bals = accountsMod.get_balances([party[0] for party in partys], asset=asset_id)
        reqd_partys = []
        deposit_worker_tasks = []
        for idx, p in enumerate(partys):
            if bals[idx] < astsMod.scale_to_asset_decimal_places(asset=self.context[asset], amount=p[1]):
                reqd_partys.append(p)
            else:
                logging.info(f"Deposit asset - deposit rejected - {p[0]} already has adequate balance")
        if len(reqd_partys) > 0:
            pool_instance = utils.return_pool(workers=len(reqd_partys))
            logging.info(f"Deposit asset - in progress processsing={[tuple for tuple in reqd_partys]} asset {context[asset]}")
            deposit_worker_tasks = pool_instance.starmap(astsMod.deposit_asset,
                                                         [(context, None, tuple[0],
                                                           context["pubkeys"][tuple[0]],
                                                           context[asset],
                                                           tuple[1]) for
                                                          tuple in reqd_partys])
            pool_instance.close()
            pool_instance.join()
        logging.info(f"Deposit asset - {asset} complete {len(reqd_partys)} traders processed")
        return deposit_worker_tasks

    def stakeholders(
        self,
        context,
        stakeholder_type="valid_proposer",
        force_new=False,
        top_up_stake=False,
        asset_to_deposit="AssetID",
        deposit=None,
        deposit_amount=100000000,
    ):
        """
        When deposit is None, will deposit for new stakeholders, or as needed for existing stakeholders.
        """
        # If using the cache, take (possibly dangerous) shortcuts and don't top up balances.
        force_new = force_new and not USE_CACHE
        deposit = deposit and not USE_CACHE
        logging.info(
            f"Process stakeholders - type {stakeholder_type} top-up {top_up_stake} deposit {deposit} force new {force_new}"
        )
        if type(stakeholder_type) is not list:
            holder_list = self.get_default_stakeholder_build_list(stakeholder_type, deposit_amount)
        else:
            holder_list = stakeholder_type
        processing_list = []
        existing_stakeholders = []
        for stake_tuple in holder_list:
            stakeholder_type = stake_tuple[0]
            # if force new then empty existing array
            if force_new:
                context[stakeholder_type] = []
            number_stake_holder = int(stake_tuple[1])
            tokens_supplied = stake_tuple[2]
            if type(tokens_supplied) == float:
                tokens_normalised = tokens_supplied * (10**18)
            else:
                tokens_normalised = tokens_supplied
            tokens_str = int(tokens_normalised)

            # check if new stakeholder type or top-up existing
            # if deposit is not required then not necessary
            existing_stakeholders = context.get(stakeholder_type, [])
            if len(existing_stakeholders) < number_stake_holder and not top_up_stake:
                # Clear existing, so that we have exactly the right number stored at the end.
                context[stakeholder_type] = []
                logging.info(
                    f"Process stakeholders - Extending stakeholder set {stakeholder_type}"
                )
                # Positive or None deposit means deposit.
                if deposit or deposit is None:
                    try:
                        deposit_amount = int(stake_tuple[3])
                    except IndexError:
                        # if profile does not contain deposit amount then we use default
                        deposit_amount = deposit_amount
                else:
                    deposit_amount = None
                # type, tokens to issue/stake, eth_account, pubkey, bal deposit
                processing_list.extend(
                    [
                        (stakeholder_type, tokens_str, None, None, deposit_amount)
                        for st in range(number_stake_holder)
                    ]
                )
            else:
                if (deposit or deposit is None) and existing_stakeholders and asset_to_deposit is not None:
                    # For safety, make sure the stakeholders have some usable funds.
                    self.top_up_stakeholders_if_needed([e[0] for e in existing_stakeholders], asset_to_deposit)
                if top_up_stake:
                    logging.info(
                        f"Process stakeholders - Top-up existing stakeholder set {stakeholder_type}"
                    )
                    # type, tokens to issue/stake, pubkey, eth account, bal deposit,
                    existing = context[stakeholder_type]
                    processing_list.extend(
                        [
                            (
                                stakeholder_type,
                                tokens_str,
                                context[stakeholder_type][st][2],
                                context[stakeholder_type][st][1],
                                deposit_amount,
                            )
                            for st in range(number_stake_holder)
                        ]
                    )

        process_count = len(processing_list)
        if process_count > 0:
            logging.info(f"Process stakeholders - in progress - {processing_list}")
            pool_instance = utils.return_pool(workers=process_count)
            # context, no_tokens, eth_account, pub_wallet, idx ( unique seq to allow parallelism on eth contracts )
            stake_worker_tasks = pool_instance.starmap(
                contractMod.set_stake_holder,
                [
                    (context, sh_dets[1], sh_dets[2], sh_dets[3], idx, False, True)
                    for idx, sh_dets in enumerate(processing_list)
                ],
            )
            pool_instance.close()
            pool_instance.join()
            self._process_stake_worker_tasks(
                context, stake_worker_tasks, processing_list, asset_to_deposit
            )
            logging.info(f"Process stakeholders - completed - {processing_list}")
            return [(id[0], id[1], id[2]) for id in stake_worker_tasks]
        else:
            logging.info(f"Process stakeholders - found existing / nothing to process")
        return [existing_stakeholders] if type(existing_stakeholders) != list else existing_stakeholders # always returns a list (matches new type format)

    def get_default_stakeholder_build_list(self, stakeholder_type, deposit_amount):
        holder_list = (
            [stakeholder_type]
            if type(stakeholder_type) is tuple
            else [
                (
                    stakeholder_type,
                    1,
                    int(governMod.token_threshold()),
                    deposit_amount,
                )
            ]
        )
        return holder_list

    def _process_stake_worker_tasks(self, context, stake_worker_tasks, processing_list, asset_to_deposit):
        parties_need_balances = []
        for idx, return_tuple in enumerate(stake_worker_tasks):
            processed = processing_list[idx]
            stakeholder_type = processed[0]
            stake_holder = return_tuple[0]
            pubKey = return_tuple[1]
            context["pubkeys"][stake_holder] = pubKey

            eth_account = return_tuple[2]
            deposit_amount = processed[4]
            stakeholder_details = (stake_holder, pubKey, eth_account)
            vals = context.setdefault(stakeholder_type, [])
            if stake_holder not in vals:
                context[stakeholder_type].append(stakeholder_details)
            if deposit_amount is not None:
                parties_need_balances.append((stake_holder, deposit_amount))
            context.setdefault('pubkey:eth_address', []).append({pubKey:eth_account})
        if len(parties_need_balances) > 0:
            logging.info(
                f"Process stakeholders - deposit balances for asset - {parties_need_balances}"
            )
            deposit_balances = self.deposit_assets(context, parties_need_balances, asset=asset_to_deposit)

    def market(self, context,
               state="Enacted",
               prefix="MarketID",
               asset_to_use='AssetID',
               create_new=False,
               continuous=True,
               reset=False,
               price_monitoring=False,
               proposal_exception_expected=False):
        create_new = create_new and not USE_CACHE
        marketKey = f"{prefix}"
        logging.info(f"Create market - {marketKey} - force new {create_new}")
        if not marketKey in context or create_new:
            if not asset_to_use in context:
                logging.info(f"Create market - No existing asset {asset_to_use}")
                self.create_asset(context, asset_name=asset_to_use)
                # create proposer with threshold tokens (and reuse proposer for voting if necessary)
            stakeholder_type = ("valid_proposer", 2, int(governMod.token_threshold(type='Market')))
            available_stakeholders = self.stakeholders(context, stakeholder_type,
                                                       force_new=False, asset_to_deposit=asset_to_use)
            proposer = available_stakeholders[0][0]
            self.top_up_stakeholders_if_needed([proposer], asset_to_use)
            if price_monitoring:
                horizon = [5]
                probability = [0.95]
                auctExt = [6]
                sgm = 2.0
            else:
                horizon = probability = auctExt = None
                sgm = 1.5
            logging.info(f"Create market - {marketKey} - in progress")
            _market = governMod.Market(context, proposer=proposer, assetId=context[asset_to_use],
                            rmodp_sgm=sgm,
                            horizon=horizon, probability=probability, auctExt=auctExt)
            _market.propose(proposer=proposer, state=state, proposal_exception_expected=proposal_exception_expected)
            assert _market.success is True, f"Market proposal fails to reach state required {state} - check logs for event found"
            context[marketKey] = _market.id
            if continuous:
                logging.info(f"Create market - {marketKey} - resetting market")
                if 'traders' not in context:
                    context['traders'] = []
                ordersMod.reset_market(context, market=context[marketKey], cancel_traders=self.cancel_traders)
        else:
            logging.info(f"Create market - {marketKey} - found existing")
            found_market = context[marketKey]
            state_reqd = "TRADING_MODE_CONTINUOUS" if continuous else "TRADING_MODE_MONITORING_AUCTION"
            if reset or USE_CACHE:  # If we're using the cache, we want to reset the market instead of creating new.
                logging.info(f"Create market - {marketKey} - resetting order book and price data")
                ordersMod.reset_market(context, market=found_market, state_reqd=state_reqd, cancel_traders=self.cancel_traders)
            md = marketsTrading.get_market_data(marketId=context[marketKey])
            current_state = md['marketTradingMode']
            logging.info(md)
            if current_state != state_reqd and not reset:
                logging.info(f"Requested market {marketKey} not in expected state: {state_reqd}. Found: {current_state}. Resetting.")
                ordersMod.reset_market(context, market=found_market, state_reqd=state_reqd, cancel_traders=self.cancel_traders)
            marketsTrading.market_check(found_market, reqd_state=state_reqd)
        return context[marketKey]

    def top_up_stakeholders_if_needed(
            self,
            stakeholders,
            asset,
            min_required=None,
            top_up_amount=100000000
    ):
        if min_required is None:
            min_required = astsMod.scale_to_asset_decimal_places(asset=self.context[asset], amount=5000000)
        stakeholder_balances = accountsMod.get_balances(
            stakeholders, asset=self.context[asset]
        )
        logging.info(f"Proposer asset balance is: {stakeholder_balances}")
        top_up = [
            (s, b)
            for s, b in zip(stakeholders, stakeholder_balances)
            if b < min_required
        ]

        if top_up:
            parties = [(t[0], top_up_amount) for t in top_up]
            logging.info(
                f"Topping up stakeholders: {parties}. Balances were: {[t[1] for t in top_up]}"
            )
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

        """
        context,
        proposer,
        voter,
        closeTimeOffset=10,
        enactTimeOffset=12,
        valTimeOffset=0,
        voteVal="Y",
        state="Enacted",
        keyChange=None,
        valChange=None
        """
        props = _pool_call(
            governMod.UpdateNetworkParam,
            [
                (
                    context,
                    param[0],
                    param[1],
                    param[2],
                    param[3],
                    param[4],
                    param[5],
                    param[6],
                    param[7],
                    param[8],
                )
                for param in profile
            ],
        )
        if not a_sync:
            _pool_instance.close()
            _pool_instance.join()
        else:
            return props
        logging.info(f"Create NP Proposals - submitted - {(time.time() - _now)}s")
        return props


    def pool_delegations(self, context, profile, proposers, a_sync=False, pool=None):
        logging.info(f"Create stake delegation/nominations - submitting - {profile}")
        _now = time.time()
        if pool is not None:
            _pool_instance = pool
        else:
            _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap
        all_nodes = apiMod.get_node_details()
        # node idx/node hash ID, proposer(traderID), no_tokens
        hash = _pool_call(
            contractMod.Delegate_Submission,
            [
                (
                    context,
                    all_nodes[param[0]].get("id") if isinstance(param[0], int) else param[0],
                    proposers[param[1]],
                    str(param[2]).encode("utf-8"),
                )
                for param in profile
            ],
        )
        if not a_sync:
            _pool_instance.close()
            _pool_instance.join()
        else:
            return hash
        logging.info(
            f"Create stake delegation/nominations - submitted - {(time.time() - _now)}s"
        )
        return hash

    def pool_erc20_deposit_workflows(self, context, profile, traders, traders_eth, a_sync=False):
        logging.info(f"Depositing assets to vega - submitting - {profile}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap

        contract_logs = _pool_call(
            contractMod.map_erc20_deposits,
            [
                (context, param[0], traders[param[1]], traders_eth[param[1]], param[2])
                for param in profile
            ],
        )
        if not a_sync:
            _pool_instance.close()
            _pool_instance.join()
        else:
            return contract_logs
        logging.info(f"Depositing assets - submitted - {(time.time() - _now)}s")
        return contract_logs

    def pool_erc20Withdrawals(
        self, context, profile, traders, traders_eth, a_sync=False
    ):
        logging.info(f"Withdrawing assets from vega- submitting - {profile}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap

        # there must be enough unique eth accounts to support running the contract withdrawals
        # concurrently using the eth account - hence we use a unique index for each worker
        contract_logs = _pool_call(
            contractMod.map_erc20_withdrawals,
            [
                (context, param[0], traders[param[1]], traders_eth[param[1]], param[2])
                for param in profile
            ],
        )
        if not a_sync:
            _pool_instance.close()
            _pool_instance.join()
        else:
            return contract_logs
        logging.info(
            f"Withdrawing assets from vega - submitted - {(time.time() - _now)}s"
        )
        return contract_logs

    def submit_to_pool(self, context, func, profile_dict, a_sync=False, duplicate=1, **kwargs):
        profile_dict = profile_dict * duplicate
        logging.info(f"Start - {profile_dict}")
        _now = time.time()
        _pool_instance = utils.return_pool(workers=len(profile_dict))
        if a_sync:
            _pool_call = _pool_instance.starmap_async
        else:
            _pool_call = _pool_instance.starmap

        _worker_results = _pool_call(kwarg_map, [(func, context,
                                              dict_kwargs) for dict_kwargs in profile_dict])
        _pool_instance.close()
        _pool_instance.join()
        logging.info(f"End {(time.time() - _now)}s")
        assert len(_worker_results) == len(profile_dict), f"Not all workers completed successfully"
        return _worker_results


def kwarg_map(f, *arg):
    args, kwargs = arg
    logging.info(f"-->Submitting {f} task to pool using {kwargs}")
    return f(args, **kwargs)

def get_context():
    if hasattr(Prep_data, "context"):
        return Prep_data.context
