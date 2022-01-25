import json
import requests
from settings import *



def test_Assets():
    """
    Checks that assets graphQl schema
    has the correct structure.
    """
    query = """{
        assets {
          id
          name
          symbol
          minLpStake
          source {
            ... on BuiltinAsset {
              maxFaucetAmountMint
            }
            ... on ERC20 {
              contractAddress
            }
          }
          totalSupply
          decimals
        }
    }
    """

    r = requests.post(BASE_URL["data_gql_node"], json={"query": query})
    json_data = json.loads(r.text)
    # print(json_data)
    for asset in json_data["data"].get("assets"):
        if asset:
            assert "id" in asset, asset
            assert "name" in asset, asset
            assert "symbol" in asset, asset
            assert "totalSupply" in asset, asset
            assert "decimals" in asset, asset
            assert "minLpStake" in asset, asset
            if "contractAddress" not in asset["source"]:
                assert "maxFaucetAmountMint" in asset["source"], asset
        else:
            assert False, "No assets from GraphQL query"