import datetime
import pytest
import requests
import time
import pytz
from CoreTesting import conftest
from graphql_client import GraphQLClient


class RestClient(object):
    def __init__(self, url: str):
        self.token = ""
        self.url = url

        self._httpsession = requests.Session()

    def submit_tnx(self, tx, signature) -> requests.Response:
        """
        Sign a transaction.
        """
        req = {"tx": {"tx": tx, "sig": signature}}

        url = "{}/transaction".format(self.url)
        return self._httpsession.post(url, json=req)


@pytest.fixture(scope="module")
def rest_sign_submit_tnx(wallet_sign_tx):
    def _rest_sign_submit_tnx(trader, blob):
        # Sign the tx
        resp = wallet_sign_tx(
            trader, conftest.good_pass, blob, context["walletsPubKeys"][trader]
        )
        rc = RestClient(conftest.envs[conftest.env]["rest_url"])
        response = rc.submit_tnx(resp["tx"], resp["sig"])
        assert response.json().get("success")

    return _rest_sign_submit_tnx


@pytest.fixture(scope="module")
def prepare_submit_new_market_proposal(rest_sign_submit_tnx):
    def _prepare_sub_new_market_prop(ref, pubKey, assetId, cmtAmnt, fee, sells, buys):
        closingTs = (
                pytz.utc.localize(datetime.datetime.utcnow()) + datetime.timedelta(0, 10)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        enactTs = (
                pytz.utc.localize(datetime.datetime.utcnow()) + datetime.timedelta(0, 20)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        mutation = """
        mutation {
          prepareProposal(
            partyId: "%s"
            reference: "%s"
            proposalTerms: {
              closingDatetime: "%s"
              enactmentDatetime: "%s"
              newMarket: {
                instrument: {
                  name: "Futures System-test Market"
                  code: "CRYPTO:Forever"
                  futureProduct: {
                    maturity: "2022-12-31T23:59:59Z"
                    settlementAsset: "%s"
                    quoteName: "QNAME"
                    oracleSpec: {
                      pubKeys: ["G6VC6AB0QIAGNRU"]
                      filters: [
                        {
                          key: { name: "price.BTC.100", type: TypeString }
                          conditions: [
                            {
                              operator: OperatorEquals, value: "100"
                            }
                          ]
                        }
                      ]
                    }
                    oracleSpecBinding: {
                      settlementPriceProperty: "price.BTC.100"
                    }
                  }
                }
                decimalPlaces: 5
                priceMonitoringParameters: { }
                commitment: {
                commitmentAmount: "%s"
                fee: "%s"
                sells: %s
                buys: %s
                reference: "%s"
                }
                riskParameters: {
                  logNormal: {
                    riskAversionParameter: 0.001
                    tau: 0.00011407711613050422
                    params: { mu: 0.1, r: 0.016, sigma: 20 }
                  }
                }
                metadata: ["asset_class:fx/crypto", "product:futures"]
                continuousTrading: { tickSize: "2592000000000000" }
              }
            }
          ) {
            blob
          }
        }
        """
        fields = """
        {
            reference : %s,
            proportion: %s,
            offset: %s
        }
              """
        B = fields % (buys.get("ref"), buys.get("prop"), buys.get("off"))

        S = fields % (sells.get("ref"), sells.get("prop"), sells.get("off"))
        send_mut = mutation % (
            pubKey,
            ref,
            closingTs,
            enactTs,
            assetId,
            cmtAmnt,
            fee,
            S,
            B,
            ref,
        )
        print(send_mut)
        r = requests.post(
            conftest.envs[conftest.env]["data_gql_node"], json={"query": send_mut}
        )
        j = r.json()
        if "errors" in j:
            raise Exception(j["errors"])

        blob = j["data"]["prepareProposal"]["blob"]
        if blob:
            rest_sign_submit_tnx(ref, blob)
        return r.json()

    return _prepare_sub_new_market_prop


@pytest.fixture(scope="module")
def get_proposal_by_ref():
    def _get_proposal_by_ref(ref):
        query = """
           query {
               proposal (reference: "%s") {
                  votes {
                     yes {
                        votes {
                           party {
                             id
                           }
                           datetime
                        }
                     }
                     no {
                        votes {
                           party {
                             id
                           }
                           datetime
                        }
                     }
                  }
                  datetime
                  state
                  id
                  rejectionReason
               }
           }
           """
        send_qry = query % ref
        r = requests.post(
            conftest.envs[conftest.env]["data_gql_node"], json={"query": send_qry}
        )
        return r

    return _get_proposal_by_ref


@pytest.fixture(scope="module")
def prepare_submit_vote(rest_sign_submit_tnx):
    def _prepare_vote(trader, voteval, pubKey, prop_id):
        mutation = """
            mutation {
              prepareVote (value: %s,
                           partyId: "%s",
                           proposalId: "%s"
              )
              { blob }
        }
            """
        send_mut = mutation % (voteval, pubKey, prop_id)
        r = requests.post(
            conftest.envs[conftest.env]["data_gql_node"], json={"query": send_mut}
        )
        rest_sign_submit_tnx(trader, r.json()["data"].get("prepareVote").get("blob"))

    return _prepare_vote


@pytest.fixture(scope="module")
def prepare_submit_lp(rest_sign_submit_tnx):
    def _prepare_lp(trader, marketId, amount, fee, buys, sells):
        payload = """ {
        "submission": {
                "market_id": "%s",
                "commitment_amount": "%s",
                "fee": "%s",
                "buys": [{"reference": "%s",
                 "proportion": "%s", "offset": "%s"}],
                "sells": [{"reference": "%s",
                 "proportion": "%s", "offset": "%s"}]
               }
        } """
        send_payload = payload % (
            marketId,
            amount,
            fee,
            buys.get("ref"),
            buys.get("prop"),
            buys.get("off"),
            sells.get("ref"),
            sells.get("prop"),
            sells.get("off"),
        )
        # print(send_payload)
        liqprov = "/liquidity-provisions/prepare/submit"
        rurl = conftest.envs[conftest.env]["rest_url"] + liqprov

        # print(rurl)
        r = requests.post(rurl, data=send_payload)
        # json.dumps(
        # print(r.json())
        rest_sign_submit_tnx(trader, r.json().get("blob"))

    return _prepare_lp


@pytest.fixture(scope="module")
def subscribe_proposals(rest_sign_submit_tnx):
    def _subscribe_proposals():
        url = "ws://" + conftest.envs[conftest.env]["data_gql_node"].replace("http://", "")
        ws = GraphQLClient(url)

        def callback(_id, data):
            # print(f"data: {data}")
            if data["payload"]["data"]["proposals"] is not None:
                assert data["payload"]["data"]["proposals"]["id"] is not None
                assert data["payload"]["data"]["proposals"]["reference"] is not None

        sub = """
        subscription {
            proposals {
                id
                reference
                party {
                    id
                }
                yesVotes {
                     value
                }
                noVotes {
                    value
                }
            }
        }
            """
        sub_id = ws.subscribe(sub, callback=callback)
        time.sleep(8)
        ws.stop_subscribe(sub_id)
        ws.close()

    return _subscribe_proposals


@pytest.fixture(scope="module")
def prepare_submit_wallet_bal(rest_sign_submit_tnx):
    def _prepare_submit_wallet_bal(trader, party_id):
        query = """
                query {
                    party (id: "%s") {
                       accounts {
                          type
                          balance
                          asset {
                             symbol
                          }
                          }
                          }
                }
                """
        send_payload = query % (
            party_id,
        )
        r = requests.post(
            conftest.envs[conftest.env]["data_gql_node"], json={"query": send_payload}
        )
        print(r.content)
        return r.content
    return _prepare_submit_wallet_bal

