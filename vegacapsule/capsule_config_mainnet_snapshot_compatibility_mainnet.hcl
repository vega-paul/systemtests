vega_binary_path = "vega-mainnet"

network "vega-mainnet-0011" {
  ethereum {
    chain_id   = "1"
    network_id = "1"
    endpoint   = "https://mainnet.infura.io/v3/6e1896e2276f419b829643de61feeb5b"
  }

  pre_start {}

  genesis_template_url = "https://raw.githubusercontent.com/vegaprotocol/networks/master/mainnet1/genesis.json"

  node_set "validators" {
    count = 1
    mode = "validator"
    node_wallet_pass = "n0d3w4ll3t-p4ssphr4e3"
    vega_wallet_pass = "w4ll3t-p4ssphr4e3"
    ethereum_wallet_pass = "ch41nw4ll3t-3th3r3um-p4ssphr4e3"

    config_templates {
		vega_file = "./net_configs/mainnet_snapshot/vega_validator.toml.tmpl"
		tendermint = ""
    }
  }

  smart_contracts_addresses = "{}"
}
