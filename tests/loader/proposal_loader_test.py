from settings import oracleCondOper, oraclePropKeyType, default_lp_commitment
from tests.API.rest_endpoints_test import *


asset_proposal = {
    "id": "a4a16e250a09a86061ec83c2f9466fc9dc33d332f86876ee74b6f128a5cd6710",
    "reference": "",
    "partyId": "f0ce41f07f47d9afe5a8e25ea43aeac8489100499862be337371f1eb6585a7c9",
    "state": "STATE_ENACTED",
    "timestamp": "1684023306093208000",
    "terms": {
        "closingTimestamp": "1684120433",
        "enactmentTimestamp": "1684124033",
        "validationTimestamp": "1684026833",
        "newAsset": {
            "changes": {
                "name": "USD Coin",
                "symbol": "USDC",
                "decimals": "6",
                "quantum": "1000000",
                "erc20": {
                    "contractAddress": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
                    "lifetimeLimit": "10000000000",
                    "withdrawThreshold": "1",
                },
            }
        },
    },
    "rationale": {
        "description": "## Summary\n\nProposal to add USD Coin ($USDC) as a settlement asset as discussed in: https://community.vega.xyz/t/vap-001-create-asset-usd-coin-usdc/4238.\n\n## Rationale\n\n- USDC is the second largest stablecoin in the DeFi ecosystem and is widely used across major DeFi protocols.\n- Given USDC has 6 decimals and 1 USDC = 1 USD, its conversion to quantum decimals is 1000000\n- The withdrawal delay is set to 1 to act as a buffer in case of a bridge exploit.\n- The lifetime limit is set to $10,000 USD (equivalent) which would be sufficient for alpha mainnet given the high leverage.",
        "title": "VAP-001 - Create Asset - USD Coin ($USDC)",
    },
    "requiredParticipation": "0.09",
    "requiredMajority": "0.66",
}

MESSAGE = {
    "timestamp": "1660832460",
    "messages": [
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000005788505200000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034254430000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000006f3c41e00000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034554480000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000001c697000000000000000000000000000000000000000000000000000000000000000067072696365730000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000358545a0000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062cedf1c00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000000f41780000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034441490000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c00000000000000000000000000000000000000000000000000000000000877f800000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035245500000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000005572c0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000035a52580000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062cf049c00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000005a7b20000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034241540000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000001a3ad70000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034b4e430000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000007c0bdc0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000044c494e4b00000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000388c518000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000004434f4d5000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c000000000000000000000000000000000000000000000000000000000007bac28000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003554e490000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000001e23a0000000000000000000000000000000000000000000000000000000000000006707269636573000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000034752540000000000000000000000000000000000000000000000000000000000",
        "0x00000000000000000000000000000000000000000000000000000000000000800000000000000000000000000000000000000000000000000000000062fe4acc00000000000000000000000000000000000000000000000000000000000000c0000000000000000000000000000000000000000000000000000000000035cd70000000000000000000000000000000000000000000000000000000000000000670726963657300000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003534e580000000000000000000000000000000000000000000000000000000000",
    ],
    "signatures": [
        "0x77a4cf03c91662f718714c5baeea91aa1e1f53c767ad057a34844bc93e8d56a33d1060d743182927afdbcad83fb1179fdbf5efbfbacf901e2c06fc1decc02fb8000000000000000000000000000000000000000000000000000000000000001c",
        "0x286fdef55afae6a3bf74e380be7dc6d9e18dced4679d0ff22b38e7ca71a799cabe301a0ae7df6ccbe56a7657e84c037e2e8c3ec05a08c0a07cc8e1873fe88fc1000000000000000000000000000000000000000000000000000000000000001b",
        "0x911a7ac54e1decd7907aad4a2f030840760a34bd4634466c6b17bac7b5867d6ece0946f194b08be9f479d6aa6a2a0c17120ad5f605b88e45a2766ca8f30a7597000000000000000000000000000000000000000000000000000000000000001b",
        "0xad99f6564beb896c16f31145b5b3f176c7ac9ac1bba315d42ef252c460b7a0a9cd75d5e25e7d05d0616d4341a1f93c46168c487addf04414d7ab1d7b44ea4887000000000000000000000000000000000000000000000000000000000000001c",
        "0x4b9858bc1430ad00bbafef428854c18b66d1eeee66b331612e9516e019017dffe635774395a2ec600d02a216539a90cc63e0ace63a3f17ba0300461acd56f4aa000000000000000000000000000000000000000000000000000000000000001c",
        "0x721a7c5a1a6a2c98a43353f4914518aab1ea87037b36fb2f690c02cea93af88aa04032743b1542cf6989661139e87c82100369b32ef265cee92a0b23a493e8da000000000000000000000000000000000000000000000000000000000000001b",
        "0x882bc7b0c91e58ca72e5689789463fad2772de1cd4b58c3e3cde43c4a3519fb3dd4e15256dffa71504048afa784bd288570aa98a7a660c54ef147256b302281e000000000000000000000000000000000000000000000000000000000000001c",
        "0xf83fa6321f6535e4c37036f791d7154acdba98a6b57d911339af90e03bfef3104ea49fb5cb20050b6ee4d1c60a2c362a11c8538728b1b311d2316ceef822ea8b000000000000000000000000000000000000000000000000000000000000001b",
        "0x894fc98bf0623bd6520df18b15cfa3e1e10569138f3b4cd516a2a53fc1185f3bdbfcff1ce1b746042e575195eb7556fb155b7b03a2ea72745fd2463d9c3e1b97000000000000000000000000000000000000000000000000000000000000001b",
        "0x22208b890dc371a4d54ba9a3a4dbff0c56f86f025bfeddf6e8ca06ce8926bc3959c751a4e54f2a325960eda48cd0149038e13d104dc294b04e605a2ad48d1bd1000000000000000000000000000000000000000000000000000000000000001c",
        "0xb716ebaf5733a272c7c7a48ab4d99caac0d691631c4b2b7c7017667e881ec7fbc467a4f5c0ca9cf85efd04a2203849c79d63555f217e7dc336db109971fd4f4d000000000000000000000000000000000000000000000000000000000000001c",
        "0xed228d05e0bed656f481143a39f469d1a3f9f1673c51065f69b99201c22f8905ec4e90b5a344589d8037c7f1ae822eee741f5dbeabfdb7aa135d36c0f32bc4e8000000000000000000000000000000000000000000000000000000000000001c",
        "0x854a3b0277e9f2f1fbc2ed57caff803bc91014d28e261d97262a723e8e608ae96ff868a38f1250185f6101c97c205b0dfabc32c8882fc71e99f4b1495eaf1866000000000000000000000000000000000000000000000000000000000000001c",
    ],
    "prices": {
        "BTC": "23496.82",
        "ETH": "1866.22",
        "XTZ": "1.862",
        "DAI": "0.9998",
        "REP": "8.88",
        "ZRX": "0.349996",
        "BAT": "0.37061",
        "KNC": "1.7189999999999999",
        "LINK": "8.1295",
        "COMP": "59.295",
        "UNI": "8.105",
        "GRT": "0.12345",
        "SNX": "3.526",
    },
}

proposal = {
    "proposalSubmission": {
        "reference": "BTC/USDT-230630",
        "terms": {
            "closingTimestamp": "1684652400",
            "enactmentTimestamp": "1684656000",
            "newMarket": {
                "changes": {
                    "instrument": {
                        "name": "BTC/USDT expiry 2023 June 30th",
                        "code": "BTC/USDT-230630",
                        "future": {
                            "settlementAsset": "a7cb2a2855b992b08fa612e3189c317ad54c3934b9e9ba3be4ba33457c1152a2",
                            "quoteName": "USDT",
                            "dataSourceSpecForSettlementData": {
                                "external": {
                                    "oracle": {
                                        "signers": [
                                            {"ethAddress": {"address": "0xfCEAdAFab14d46e20144F48824d0C09B1a03F2BC"}}
                                        ],
                                        "filters": [
                                            {
                                                "key": {
                                                    "name": "prices.BTC.value",
                                                    "type": "TYPE_INTEGER",
                                                    "numberDecimalPlaces": "6",
                                                },
                                                "conditions": [{"operator": "OPERATOR_GREATER_THAN", "value": "0"}],
                                            },
                                            {
                                                "key": {"name": "prices.BTC.timestamp", "type": "TYPE_TIMESTAMP"},
                                                "conditions": [
                                                    {
                                                        "operator": "OPERATOR_GREATER_THAN_OR_EQUAL",
                                                        "value": "1660832460",
                                                    }
                                                ],
                                            },
                                        ],
                                    }
                                }
                            },
                            "dataSourceSpecForTradingTermination": {
                                "internal": {
                                    "time": {
                                        "conditions": [
                                            {"operator": "OPERATOR_GREATER_THAN_OR_EQUAL", "value": "1688112000"}
                                        ]
                                    }
                                }
                            },
                            "dataSourceSpecBinding": {
                                "settlementDataProperty": "prices.BTC.value",
                                "tradingTerminationProperty": "vegaprotocol.builtin.timestamp",
                            },
                        },
                    },
                    "decimalPlaces": "1",
                    "metadata": [
                        "base:BTC",
                        "quote:USDT",
                        "class:fx/crypto",
                        "quarterly",
                        "sector:defi",
                        "enactment:2023-05-21T08:00:00Z",
                        "settlement:2023-06-30T08:00:00Z",
                    ],
                    "priceMonitoringParameters": {
                        "triggers": [
                            {"horizon": "60", "probability": "0.9999", "auctionExtension": "5"},
                            {"horizon": "600", "probability": "0.9999", "auctionExtension": "30"},
                            {"horizon": "3600", "probability": "0.9999", "auctionExtension": "120"},
                            {"horizon": "14400", "probability": "0.9999", "auctionExtension": "180"},
                            {"horizon": "43200", "probability": "0.9999", "auctionExtension": "300"},
                        ]
                    },
                    "liquidityMonitoringParameters": {
                        "targetStakeParameters": {"timeWindow": "3600", "scalingFactor": 1},
                        "triggeringRatio": "0.7",
                        "auctionExtension": "1",
                    },
                    "logNormal": {"riskAversionParameter": 0.000001, "tau": 0.0001140771161, "params": {"sigma": 1.5}},
                    "positionDecimalPlaces": "4",
                    "lpPriceRange": "0.8",
                    "linearSlippageFactor": "0.001",
                    "quadraticSlippageFactor": "0.0",
                }
            },
        },
        "rationale": {
            "description": "## Summary\n\nThis proposal requests to list BTC/USDT-230630 as a market with USDT as a settlement asset on the Vega Network as discussed in: https://community.vega.xyz/.\n\n## Rationale\n\n- BTC is the largest Crypto asset with the highest volume and Marketcap.\n- Given the price, 1 decimal places will be used for price due to the number of valid digits in asset price. \n- Position decimal places will be set to 4 considering the value per contract\n- USDT is chosen as settlement asset due to its stability.",
            "title": "BTC/USDT-230630",
        },
    }
}


@pytest.mark.mainnet
@pytest.mark.full
def test_load_proposal(context, proposer):
    lifetime_limit = int(asset_proposal["terms"]["newAsset"]["changes"]["erc20"]["lifetimeLimit"])
    threshold = int(asset_proposal["terms"]["newAsset"]["changes"]["erc20"]["withdrawThreshold"])
    quantum = int(asset_proposal["terms"]["newAsset"]["changes"]["quantum"])
    decimals = int(asset_proposal["terms"]["newAsset"]["changes"]["decimals"])
    symbol = asset_proposal["terms"]["newAsset"]["changes"]["symbol"]
    name = asset_proposal["terms"]["newAsset"]["changes"]["name"]
    ref = asset_proposal["reference"]

    as_withdraw_thresh = astsMod.scale_to_asset_decimal_places(amount=threshold, override_asset_precision=decimals)
    as_life_limit = astsMod.scale_to_asset_decimal_places(amount=lifetime_limit, override_asset_precision=decimals)

    erc20_asset = governMod.ERC20Asset(
        name=name,
        sym=symbol,
        contract_address=None,
        withdraw_threshold=as_withdraw_thresh,
        lifetime_limit=as_life_limit,
        decimals=decimals,
        quantum=quantum,
    )
    erc20_asset.deploy_contract()
    erc20_asset.propose(proposer)
    erc20_asset.list_asset()
    context["loaded_asset"] = erc20_asset.vega_asset_id
    # astsMod.create_asset(context, asset_name="loaded_asset")
    new_market_changes = proposal["proposalSubmission"]["terms"]["newMarket"]["changes"]

    liq_mon = new_market_changes["liquidityMonitoringParameters"]
    liq_mon_formatted = {
        "triggering_ratio": liq_mon["triggeringRatio"],
        "scaling_factor": liq_mon["targetStakeParameters"]["scalingFactor"],
        "time_window": liq_mon["targetStakeParameters"]["timeWindow"],
        "auction_extension": liq_mon["auctionExtension"],
    }

    future = new_market_changes["instrument"]["future"]
    COINBASE_KEY = future["dataSourceSpecForSettlementData"]["external"]["oracle"]["signers"][0]["ethAddress"][
        "address"
    ]
    context["pubkeys"]["coinbase"] = COINBASE_KEY

    settle = new_market_changes["instrument"]["future"]["dataSourceSpecForSettlementData"]
    settle_filters = settle["external"]["oracle"]["filters"]

    term = new_market_changes["instrument"]["future"]["dataSourceSpecForTradingTermination"]
    bind = new_market_changes["instrument"]["future"]["dataSourceSpecBinding"]

    sttl_spec_filters = []
    dps = None
    for condition in settle_filters:
        if "numberDecimalPlaces" in condition["key"]:
            dps = condition["key"]["numberDecimalPlaces"]
        op = [
            operator[0]
            for operator in oracleCondOper.items()
            if operator[1]["Name"] == condition["conditions"][0]["operator"]
        ][0]
        cond_type = [type[0] for type in oraclePropKeyType.items() if type[1]["Name"] == condition["key"]["type"]][0]

        key = condition["key"]["name"]
        value = condition["conditions"][0]["value"]
        sttl_spec_filters.append((key, cond_type, op, str(value)))

    assert dps is not None, "NO dps supplied"
    timestamp_termination = str(int(time.time()) + 60)
    s = time.time()
    logging.info(f"start={s}")
    oracle = governMod.OpenOracle(
        context,
        public_key=["coinbase", proposer],
        termination_value=timestamp_termination,
        settlement_filters=sttl_spec_filters,
        settlement_number_decimal_places=dps,
    )

    liqmon = new_market_changes["liquidityMonitoringParameters"]

    _market = governMod.Market(
        context,
        proposer,
        assetId=context["loaded_asset"],
        rmod_ravp=new_market_changes["logNormal"]["riskAversionParameter"],
        rmodp_r=0,
        rmodp_sgm=new_market_changes["logNormal"]["params"]["sigma"],
        rmodp_mu=0,
        price_mon_triggers=new_market_changes["priceMonitoringParameters"]["triggers"],
        liq_mon_triggers=liq_mon_formatted,
        maturity=None,
        liqProv={},
        oracle=oracle,
        product="Future",
        dec=new_market_changes["decimalPlaces"],
        pos_dec=new_market_changes["positionDecimalPlaces"],
        ins_code=new_market_changes["metadata"][0],
        ins_name=new_market_changes["instrument"]["name"],
        ins_base=new_market_changes["metadata"][0],
        ins_quote=new_market_changes["instrument"]["future"]["quoteName"],
        rmod_tau=new_market_changes["logNormal"]["tau"],
        lp_price_range=new_market_changes["lpPriceRange"],
        lp_provider=None,
        quadratic_slippage_factor=new_market_changes["quadraticSlippageFactor"],
        linear_slippage_factor=new_market_changes["linearSlippageFactor"],
        submit_lp=False,
        rationale_title=proposal["proposalSubmission"]["rationale"]["title"],
        rationale_description=proposal["proposalSubmission"]["rationale"]["description"],
    )

    _market.propose(proposer, ref=proposal["proposalSubmission"]["reference"])

    # create liquidity providers
    lps = marketsTrading.traders(
        context,
        count=1,
        deposit=True,
        asset_to_deposit="loaded_asset",
        trader_type="liquidity_providers_batch1",
    )

    result = ordersMod.ProvideLiquidity(
        context,
        _market.id,
        lps[0],
        commitment=default_lp_commitment,
        fee=0.005,
        already_scaled=False,
        buyshape=[[2, "bestBidPrice", 1]],
        sellshape=[[13, "bestOfferPrice", 1]],
    )
    assert result.get("txHash") != ""

    ordersMod.submit_price_orders_volume(context, _market.id, asset_to_use="loaded_asset")

    marketsTrading.market_check(_market.id)
    # Run market/proposal APIs

    test_market_data_latest_endpoint(context, _market.id)
    test_market_endpoint(context, _market.id)
    test_market_depth_endpoint(context, _market.id)
    test_governance_endpoint(context, _market.id)

    e = time.time()
    logging.info(f"Proposal tests took {e-s} seconds")

    marketsTrading.wait_for_market_terminated(_market.id, timeout=30)

    oracle.send_message(pubkey=proposer, message=MESSAGE)

    logging.info(f"ORACLE SPEC TERMINATION:{oracle.termination_spec}")
    logging.info(f"ORACLE SPEC SETTLEMENT:{oracle.settlement_spec}")
    marketsTrading.wait_for_market_settled(_market.id)

    return
