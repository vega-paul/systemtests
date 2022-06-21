

import pytest
from modules.acctsMod import accountsMod
from modules.assetsMod import astsMod
from modules.govMod import governMod
from modules import *
from modules.marketTrad import marketsTrading
from modules.orderMod import ordersMod
from settings import *
from modules.utils import utils
from managers import layer
from decorators import *
from modules.govMod.governMod import Market, UpdateMarket, wait_for_proposal_state
from modules.acctsMod.accountsMod import CheckAccBalances, get_balances
from modules.apiMod import apiMod

prep_data = layer.Prep_data()
context = {}


@timefunc
@pytest.fixture(autouse=True, scope='module')
def update_market_setup(context):
    if not governMod.CheckNetworkParam('validators.epoch.length', '5s'):
        governMod.param_change(context, 'validators.epoch.length', '5s')

    vote_token = governMod.token_threshold(type='UpdateMarket')
    stake_holder_profiles = [('valid_proposer', 2, vote_token),
                             ('less_threshold_voter', 1, vote_token - (1 * (10 ** 18)))]
    prep_data.stakeholders(context, stakeholder_type=stake_holder_profiles)
    context['valid_proposer_traders'] = [x[0] for x in context['valid_proposer']]
    context['less_threshold_voter_traders'] = [x[0] for x in context['less_threshold_voter']]
    prep_data.traders(context, 2, trader_type='mktupd_traders', deposit=True)
    prep_data.context = context


@pytest.mark.full
@pytest.mark.smoke
@pytest.mark.updatemarket
def test_update_market():
    """
    As the vega network, if a proposal is accepted and the duration required
    before change takes effect is reached, the changes are applied (0028-GOVE-033)
    here we use default offsets

    No updates to market should return same market data

    Verify that a market change proposal gets enacted if enough LPs participate and vote for. (0028-GOVE-027)
    """
    proposer = prep_data.context['valid_proposer_traders'][0]
    market = Market(prep_data.context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(prep_data.context, market.id)
    new_market = marketsTrading.get_market(market.id)
    logging.info(f"market before {new_market}")
    updated_market = UpdateMarket(prep_data.context, market.id, proposer)
    updated_market.propose(proposer)
    no_update_market = marketsTrading.get_market(market.id)
    logging.info(f"market after {no_update_market}")
    assert new_market == no_update_market


@pytest.mark.updatemarket
@pytest.mark.full
def test_upd_mkt_majority_not_reached():
    """
    Verify that a market change proposal does not get enacted if enough LPs participate and vote
    for BUT governance tokens holders participate beyond threshold and vote against (majority not reached). (0028-GOVE-032)
    """
    voter1 = prep_data.context['less_threshold_voter_traders'][0]
    proposer = prep_data.context['valid_proposer_traders'][0]
    market = Market(prep_data.context, proposer)
    market.propose(proposer)



    updated_market = UpdateMarket(prep_data.context, market.id, proposer)
    updated_market.propose(proposer, state='Declined', voter_profile=[voter1],
                                            vote_profile=['Y'])
    wait_for_proposal_state(prop_id=updated_market.id, state="STATE_DECLINED")




@pytest.mark.updatemarket
@pytest.mark.full
def test_upd_mkt_risk_models():
    """
    Verify that an enacted market change proposal that doubles the risk model
    volatility sigma leads to increased margin requirement for all parties. (0028-GOVE-035)

    sigma gets updated in market change proposal,
    some transaction in the system triggers margin update e.g. a mark price change
    risk model is asked for risk factors, floating point consensus delivers new risk factors,
    some other transaction in the system triggers margin update e.g. a mark price change
    at this point (at the latest) would you expect to see the new margin requirement.
    """
    proposer = prep_data.context['valid_proposer_traders'][0]
    market = Market(prep_data.context, proposer)
    market.propose(proposer)
    ordersMod.reset_market(prep_data.context, market.id)

    market_details = marketsTrading.get_market(marketId=market.id)
    curr_rmodp_sgm = int(market_details['tradableInstrument']['logNormalRiskModel']['params']['sigma'])
    assetId = market_details['tradableInstrument']['instrument']['future']['settlementAsset']
    tr1 = prep_data.context['valid_proposer_traders'][0]
    tr2 = prep_data.context['valid_proposer_traders'][1]
    price = 970.1
    size = 4.1
    order_profile_dict = [
        {"market": market.id, 'price': price, 'side': 'Buy', 'size': size, 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'price': price, 'side': 'Sell', 'size': size, 'trader': tr2, 'tforce': 'GTC'}]

    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])

    # get margins
    t1_margin_before = accountsMod.GetPartyAccountBal(prep_data.context,
                                                      trader=prep_data.context['valid_proposer_traders'][0],
                                                      accType='Margin',
                                                      asset=assetId)

    updated_market = UpdateMarket(prep_data.context, market.id, tr1, rmodp_sgm=curr_rmodp_sgm * 2)
    updated_market.propose(tr1)

    # trigger a mark price change
    mark_price_before = marketsTrading.get_market_data(marketId=market.id, marketData='markPrice')
    price = 950.1
    size = 4.1
    order_profile_dict = [
        {"market": market.id, 'price': price, 'side': 'Buy', 'size': size, 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'price': price, 'side': 'Sell', 'size': size, 'trader': tr2, 'tforce': 'GTC'}]

    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])
    marketsTrading.wait_for_market_data_update(market_id=market.id, param='markPrice', exp_value='95010000')
    mark_price_after = marketsTrading.get_market_data(marketId=market.id, marketData='markPrice')
    assert mark_price_after != mark_price_before, f"Mark price not updated after trade exec at new price?"
    t1_margin_after = accountsMod.wait_for_balance_not(t1_margin_before, tr1, type='ACCOUNT_TYPE_MARGIN', asset=assetId, market=market.id, wait=60)
    # risk model updated, check margins
    assert t1_margin_after > t1_margin_before, f"Margin not increased after sigma doubled {t1_margin_after}>{t1_margin_before}"


@pytest.mark.full
@pytest.mark.updatemarket
@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5488')
def test_upd_mkt_oracle():
    """
    Verify that an enacted market change proposal that changes trading terminated oracle
    and price settlement oracle can be settled using transactions from the new oracle keys. (0028-GOVE-012)
    """

    # enact a market with specific oracle condition for negative test
    proposer = prep_data.context['valid_proposer_traders'][0]
    traders = prep_data.context['mktupd_traders'][:2]
    assetId = prep_data.context['AssetID']
    starting_balances = get_balances(traders, asset=assetId)
    logging.info(f"Starting balances {starting_balances}")
    oracle = governMod.Oracle(prep_data.context,
                              proposer,
                              settlement_key_name="oracle.test.settlement" + utils.stringRand(5),
                              settlement_condition="GtThanEqual",
                              settlement_value='1000',
                              # We should pay attention to all settlement values from this oracle
                              termination_key_name="oracle.test.termination" + utils.stringRand(5),
                              termination_value="False",
                              )

    market = Market(prep_data.context, proposer, oracle=oracle, assetId=assetId, dec=0, pos_dec=0)
    market.propose(proposer)
    insurance_pool_post_market_propose = accountsMod.GetMarketAcctBal(market.id, "Insurance", assetId)
    initial_rewards_account_balance = apiMod.get_api_asset_reward_pool()
    market_details = marketsTrading.get_market(marketId=market.id)
    assetId = market_details['tradableInstrument']['instrument']['future']['settlementAsset']

    CheckAccBalances(traders, starting_balances, [0, 0], wait=5, asset=assetId) # commitment removed from balance
    ordersMod.reset_market(prep_data.context, market.id)

    # send termination trx from oracle - it should fail
    # wait full timeout length to ensure doesnt terminate
    oracle.send_message({oracle.termination_key_name: "True"})
    marketsTrading.wait_for_market_state(market.id, 'STATE_ACTIVE', timeout=10, wait_timeout=True)

    # submit some orders to cross to create position
    tr1 = prep_data.context['mktupd_traders'][0]
    tr2 = prep_data.context['mktupd_traders'][1]
    # price = 970.1
    # size = 4.1
    price = 970
    size = 4
    tradeval = marketsTrading.apply_market_precision(market=market.id, price=price) * \
               marketsTrading.apply_position_precision(market=market.id, size=size)

    order_profile_dict = [
        {"market": market.id, 'price': price, 'side': 'Buy', 'size': size, 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'price': price, 'side': 'Sell', 'size': size, 'trader': tr2, 'tforce': 'GTC'}]

    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(orders[1][0])

    insurance_pool_post_trade = accountsMod.GetMarketAcctBal(market.id, "Insurance", assetId)

    # proposer changes oracle spec condition
    updated_market = UpdateMarket(prep_data.context, market.id, proposer,
                                  oracle_settlement_condition="Equals",
                                  oracle_settlement_value='1',
                                  # We should pay attention to all settlement values from this oracle which equal 500
                                  oracle_termination_value='True')
    updated_market.propose(proposer)

    oracle.send_message({oracle.termination_key_name: "True"})
    marketsTrading.wait_for_market_terminated(market.id)

    # proposer attempts settlement with price exceeding updated settlement condition
    oracle.send_settlement_price(1)
    insurance_pool_post_settle = accountsMod.GetMarketAcctBal(market.id, "Insurance", assetId)
    initial_rewards_account_balance_post_settle = get_api_asset_reward_pool(assetId)

    trade = json.loads(utils.scan_events(busEventTypeDict.get("Trade")["Name"],
                              search_list=[orders[0][1], orders[1][1]],
                              rows_reqd=1)[0])['trade']
    seller_infrastructure_fee = marketsTrading.apply_market_precision(market=market.id, price=int(trade['sellerFee']['infrastructureFee']))
    seller_makerFee_fee = marketsTrading.apply_market_precision(market=market.id, price=int(trade['sellerFee']['makerFee']))
    seller_liquidityFee_fee = marketsTrading.apply_market_precision(market=market.id, price=int(trade['sellerFee']['liquidityFee']))

    # get liquidity commitment provider balance
    proposer_balance = accountsMod.GetPartyAccountBal(prep_data.context, trader=proposer, accType='General',
                                           asset=prep_data.context['AssetID'])

    buyer_gen = accountsMod.GetPartyAccountBal(prep_data.context, trader=tr1, accType='General',
                                           asset=prep_data.context['AssetID'])
    buyer_mar = accountsMod.GetPartyAccountBal(prep_data.context, trader=tr1, accType='Margin',
                                           asset=prep_data.context['AssetID'])
    buyer_bond = accountsMod.GetPartyAccountBal(prep_data.context, trader=tr1, accType='Bond',
                                           asset=prep_data.context['AssetID'])

    seller_gen = accountsMod.GetPartyAccountBal(prep_data.context, trader=tr2, accType='General',
                                           asset=prep_data.context['AssetID'])
    seller_mar = accountsMod.GetPartyAccountBal(prep_data.context, trader=tr2, accType='Margin',
                                           asset=prep_data.context['AssetID'])
    seller_bond = accountsMod.GetPartyAccountBal(prep_data.context, trader=tr2, accType='Bond',
                                           asset=prep_data.context['AssetID'])

    insurance_pool = accountsMod.GetMarketAcctBal(market.id, "Insurance", prep_data.context['AssetID'])


    scaled_tradeval = astsMod.scale_to_asset_decimal_places(asset=assetId, amount=tradeval)
    buyer_diff = (scaled_tradeval - seller_makerFee_fee - seller_infrastructure_fee) * -1
    seller_diff = scaled_tradeval - seller_liquidityFee_fee - seller_makerFee_fee - seller_infrastructure_fee
    # Market settles and balances/fees transferred - confirms settlement was successfull


    CheckAccBalances(traders, starting_balances, [buyer_diff, seller_diff], wait=5,
                     asset=assetId)


@pytest.mark.skip(reason='https://github.com/vegaprotocol/vega/issues/5305')
@pytest.mark.full
@pytest.mark.updatemarket
def test_upd_mkt_price_mon_bounds():
    """
    Verify that an enacted market change proposal that changes price monitoring bounds enters a
    price monitoring auction upon the new bound being breached (0028-GOVE-034)
    """
    # enact a market with active price monitoring
    proposer = prep_data.context['valid_proposer_traders'][0]
    market = Market(prep_data.context, proposer,
                    assetId=prep_data.context['AssetID'],
                    horizon=[5],
                    auctExt=[10],
                    probability=['0.95'])

    market.propose(proposer)
    ordersMod.reset_market(prep_data.context, market.id)
    assert marketsTrading.market_check(marketId=market.id) is None

    # proposer changes price mon spec
    updated_market = UpdateMarket(prep_data.context, market.id, proposer, probability='0.8', auctExt=10)
    updated_market.propose(proposer)

    # get price bounds
    minValidPrice = marketsTrading.return_price_bounds(market.id)[0]
    assert marketsTrading.market_check(marketId=market.id) is None

    # now attempt trade inside price bounds -> continuous
    tr1 = prep_data.context['valid_proposer_traders'][0]
    tr2 = prep_data.context['valid_proposer_traders'][1]
    size = marketsTrading.apply_position_precision(market=market.id, size=4.1)
    order_profile_dict = [
        {"market": market.id, 'price': minValidPrice, 'side': 'Buy', 'size': size, 'trader': tr1, 'tforce': 'GTC',
         'already_scaled': True},
        {"market": market.id, 'price': minValidPrice, 'side': 'Sell', 'size': size, 'trader': tr2, 'tforce': 'GTC',
         'already_scaled': True},
    ]
    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])

    # ensure market state still continuous
    assert marketsTrading.market_check(marketId=market.id) is None

    # get price bounds again as previous trade may adjust boundaries
    maxValidPrice = marketsTrading.return_price_bounds(market.id)[1]
    order_profile_dict = [
        {"market": market.id, 'price': maxValidPrice, 'side': 'Buy', 'size': size, 'trader': tr1, 'tforce': 'GTC',
         'already_scaled': True},
        {"market": market.id, 'price': maxValidPrice, 'side': 'Sell', 'size': size, 'trader': tr2, 'tforce': 'GTC',
         'already_scaled': True},
    ]
    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    marketsTrading.wait_for_trade(market.id, orders[0][1], orders[1][1])

    # ensure market state still continuous
    assert marketsTrading.market_check(marketId=market.id) is None

    time.sleep(5)
    # now attempt trade outside price bounds -> auction
    adj = marketsTrading.apply_market_precision(market=market.id, price=1)
    min_valid_price_outside = int(marketsTrading.return_price_bounds(market.id)[0]) - adj
    order_profile_dict = [
        {"market": market.id, 'price': min_valid_price_outside, 'side': 'Buy', 'size': size, 'trader': tr1,
         'tforce': 'GTC',
         'already_scaled': True},
        {"market": market.id, 'price': min_valid_price_outside, 'side': 'Sell', 'size': size, 'trader': tr2,
         'tforce': 'GTC',
         'already_scaled': True},
    ]
    prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    assert marketsTrading.market_check(marketId=market.id, reqd_state='TRADING_MODE_MONITORING_AUCTION') is None

    # submit orders to cross inside boundries to move back leave price monitoring
    ordersMod.leave_price_mon_auction(prep_data.context, market.id)
    assert marketsTrading.market_check(marketId=market.id) is None
    # now attempt trade outside price bounds -> auction
    time.sleep(5)
    max_valid_price_outside = int(marketsTrading.return_price_bounds(market.id)[1]) + adj
    order_profile_dict = [
        {"market": market.id, 'price': max_valid_price_outside, 'side': 'Buy', 'size': size, 'trader': tr1,
         'tforce': 'GTC',
         'already_scaled': True},
        {"market": market.id, 'price': max_valid_price_outside, 'side': 'Sell', 'size': size, 'trader': tr2,
         'tforce': 'GTC',
         'already_scaled': True},
    ]
    prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    assert marketsTrading.market_check(marketId=market.id, reqd_state='TRADING_MODE_MONITORING_AUCTION') is None


@pytest.mark.full
@pytest.mark.updatemarket
def test_upd_mkt_targetstake_timewindow():
    """
    Verify that an enacted market change proposal that reduces market.stake.target.timeWindow
    leads to a reduction in target stake if recent open interest is less than historical open interest (0028-GOVE-031)
    """
    traders = prep_data.traders(prep_data.context, count=2, trader_type='tm_traders', deposit=True, new_trader_set=True)
    prep_data.context['tm_traders'] = traders
    proposer = prep_data.context['valid_proposer_traders'][0]
    time_window_default = 20
    market = Market(prep_data.context, proposer, time_window=time_window_default, scaling_factor=1, triggering_ratio=1,
                    auction_extension=1)
    market.propose(proposer)
    ordersMod.reset_market(prep_data.context, market.id)

    # capture start time of 60s time window for max_io calc
    start_time = time.time()
    tr1 = prep_data.context['tm_traders'][0]
    tr2 = prep_data.context['tm_traders'][1]
    order_profile_dict = [
        {"market": market.id, 'price': 990, 'side': 'Buy', 'size': 10, 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'price': 990, 'side': 'Sell', 'size': 10, 'trader': tr2, 'tforce': 'GTC'}]
    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(orders[0][0])

    now_first_period = time.time()
    time_left = time_window_default - (now_first_period-start_time)
    logging.info(f"In time period after market enactment - remaining time {time_left}s")
    time.sleep(time_window_default-(now_first_period-start_time))  # leaves timewindow time_window_default
    start_second_period = time.time()

    # measure openInterest over previous time period
    first_oi = marketsTrading.get_market_data(market.id, "openInterest") # for previous time window
    assert first_oi == '1500000' # includes orders during reset market
    order_profile_dict = [
        {"market": market.id, 'price': 990, 'side': 'Sell', 'size': 5, 'trader': tr1, 'tforce': 'GTC'},
        {"market": market.id, 'price': 990, 'side': 'Buy', 'size': 5, 'trader': tr2, 'tforce': 'GTC'}]
    orders = prep_data.submit_to_pool(prep_data.context, ordersMod.limit_order_submit, order_profile_dict)
    ordersMod.WaitOrderFilled(orders[0][0])

    now_second_period = time.time()
    time_left = time_window_default - (now_second_period - start_second_period)
    logging.info(f"In time period once 1st time window elapsed - remaining time {time_left}s")
    time.sleep(time_left) # leaves timewindow time_window_default

    # max_OI is taking the largest openinterest across the 60s time_window
    second_oi = marketsTrading.get_market_data(market.id, "openInterest")
    assert second_oi == '1000000'

    # reduce time window by 50%
    updated_market = UpdateMarket(prep_data.context, market.id, proposer, time_window=5, scaling_factor=1.0)
    updated_market.propose(proposer)

    post_update_oi = marketsTrading.get_market_data(market.id, "openInterest")
    # because reduced time_window we should only pick up max_oi over new time window rather than the default time window
    # should now ignore orders during reset market
    assert second_oi == '1000000'




