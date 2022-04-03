const fs = require('fs');
const util = require("util");
const abi = require("ethereumjs-abi");
const crypto = require("crypto");
const ethUtil = require("ethereumjs-util");
const HDWalletProvider = require("@truffle/hdwallet-provider");
const Web3 = require("web3");


// Copied from migrations/2_contracts.js
function multisign(
  param_types,
  params,
  function_name,
  sender,
  validator_privkeys
) {
  let nonce = new ethUtil.BN(crypto.randomBytes(32));
  params.push(nonce);
  param_types.push("uint256");
  params.push(function_name);
  param_types.push("string");
  let encoded = abi.rawEncode(
    ["bytes", "address"],
    [abi.rawEncode(param_types, params), sender]
  );
  let msg_hash = ethUtil.keccak256(encoded);
  let sigs = "0x";
  for (let privkey of validator_privkeys) {
    let sig = ethUtil.ecsign(msg_hash, privkey);
    sigs += sig.r.toString("hex");
    sigs += sig.s.toString("hex");
    sigs += sig.v.toString(16);
  }

  return {
    nonce: nonce,
    sigs: sigs,
  };
}

async function set_threshold(
  multisigcontrol_instance,
  new_threshold,
  sender_address,
  validator_privkeys,
  gas,
  gasPrice
) {
  let ms = multisign(
    ["uint16"],
    [new_threshold],
    "set_threshold",
    sender_address,
    validator_privkeys
  );
  await multisigcontrol_instance.methods
    .set_threshold(new_threshold, ms.nonce, ms.sigs)
    .send({
      gas: gas,
      gasPrice: gasPrice,
      from: sender_address,
    });
}

async function add_signer(
  multisigcontrol_instance,
  new_signer,
  sender_address,
  validator_privkeys,
  gas,
  gasPrice
) {
  let ms = multisign(
    ["address"],
    [new_signer],
    "add_signer",
    sender_address,
    validator_privkeys
  );
  await multisigcontrol_instance.methods
    .add_signer(new_signer, ms.nonce, ms.sigs)
    .send({
      gas: gas,
      gasPrice: gasPrice,
      from: sender_address,
    });
}

async function remove_signer(
  multisigcontrol_instance,
  old_signer,
  sender_address,
  validator_privkeys,
  gas,
  gasPrice
) {
  let ms = multisign(
    ["address"],
    [old_signer],
    "remove_signer",
    sender_address,
    validator_privkeys
  );
  await multisigcontrol_instance.methods
    .remove_signer(old_signer, ms.nonce, ms.sigs)
    .send({
      gas: gas,
      gasPrice: gasPrice,
      from: sender_address,
    });
}

// Main function
async function add_signers(addresses, wallets) {
  // ASSUMPTION: The contract creator is a signer.
  try {
    let abi = require("./MultisigControl_ABI.json");
    let w3 = new Web3(new HDWalletProvider({
        "mnemonic": {
			"phrase": "cherry manage trip absorb logic half number test shed logic purpose rifle"
		},
		"providerOrUrl": "http://localhost:8545"
    }));
    let multisigcontrol_instance = new w3.eth.Contract(
      abi,
      addresses.MultisigControl.Ethereum
    );
    
    console.log(abi);
    console.log(addresses);
    console.log(wallets);
    

    console.log("Set threshold to 1");
    // Set the threshold to 1/1000 so we only need one signature for later operations.
    await set_threshold(
      multisigcontrol_instance,
      1, // 0 < threshold <= 1000
      addresses.addr0.pub,
      [Buffer.from(addresses.addr0.priv, "hex")],
      3000000,
      150000000000
    );

    console.log("Add signer '" +  wallets[0]['NodeWalletInfo']['EthereumAddress'] + "' - validator node 1");
    await add_signer(
        multisigcontrol_instance,
        wallets[0]['NodeWalletInfo']['EthereumAddress'],
        addresses.addr0.pub,
        [Buffer.from(addresses.addr0.priv, "hex")],
        3000000,
        150000000000
    );

    console.log("Add signer '" +  wallets[1]['NodeWalletInfo']['EthereumAddress'] + "' - validator node 2");
    await add_signer(
        multisigcontrol_instance,
        wallets[1]['NodeWalletInfo']['EthereumAddress'],
        addresses.addr0.pub,
        [Buffer.from(addresses.addr0.priv, "hex")],
        3000000,
        150000000000
    );

    console.log("Remove signer '" + addresses.addr0.pub + "' - contract owner");
    await remove_signer(
        multisigcontrol_instance,
        addresses.addr0.pub,
        addresses.addr0.pub,
        [Buffer.from(addresses.addr0.priv, "hex")],
        3000000,
        150000000000
    );

    console.log("Set threshold to 500");
    await set_threshold(
        multisigcontrol_instance,
        500, // 0 < threshold <= 1000
        addresses.addr0.pub,
        [Buffer.from(wallets[1]['NodeWalletInfo']['EthereumPrivateKey'], "hex")],
        3000000,
        150000000000
    );

    process.exit(0);
  } catch (e) {
    console.error("Caught an exception: " + e + JSON.stringify(e));
    process.exit(1);
  }
}

let run = true;

process.on("SIGTERM", () => {
  console.info("Caught SIGTERM");
  run = false;
  process.exit(0);
});

process.on("SIGINT", function () {
  console.log("Caught SIGINT");
  run = false;
  process.exit(0);
});


passedArgs = process.argv.slice(2);

if (passedArgs.length < 2) {
  console.log("Error!");
  console.log(util.format("Usage %s %s addresses_json_path vega", "node", process.argv[1]))
  process.exit(1);
}

let addressesRawData = fs.readFileSync(passedArgs[0]);
let addresses = JSON.parse(addressesRawData);

let walletsRawData = fs.readFileSync(passedArgs[1]);
let wallets = JSON.parse(walletsRawData);

add_signers(addresses, wallets);
