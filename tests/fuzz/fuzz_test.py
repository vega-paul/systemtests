import base64
import json
import logging
import random
from google.protobuf import descriptor as D
from google.protobuf.struct_pb2 import Value

import pytest
import vega.api.v1.core_pb2 as core_proto
import vega.commands.v1.commands_pb2 as commands_protos
import vega.commands.v1.signature_pb2 as signature_proto
import vega.commands.v1.transaction_pb2 as transaction_proto
from protofuzz import protofuzz
from tests.conftest import market, traders
from modules.govMod import governMod
from modules.marketTrad import marketsTrading

from modules.apiMod.apiMod import get_api
from modules.networkMod import networkMod
from modules.utils import utils
from modules.walletMod import walletsMod as Wallet
from modules.vegacapsule.network import Network
import settings

api = get_api()

COMMAND_AND_TYPES = [
    (commands_protos.OrderSubmission, "order_submission", 200),
    (commands_protos.BatchMarketInstructions, "batch_market_instructions", 500),
    (commands_protos.CancelTransfer, "cancel_transfer", 200),
    (commands_protos.DelegateSubmission, "delegate_submission", 200),
    (commands_protos.IssueSignatures, "issue_signatures", 200),
    (commands_protos.LiquidityProvisionAmendment, "liquidity_provision_amendment", 200),
    (
        commands_protos.LiquidityProvisionCancellation,
        "liquidity_provision_cancellation",
        200,
    ),
    (
        commands_protos.LiquidityProvisionSubmission,
        "liquidity_provision_submission",
        200,
    ),
    (commands_protos.OrderAmendment, "order_amendment", 200),
    (commands_protos.OrderCancellation, "order_cancellation", 200),
    (commands_protos.ProposalSubmission, "proposal_submission", 500),
    (commands_protos.Transfer, "transfer", 200),
    (commands_protos.UndelegateSubmission, "undelegate_submission", 200),
    (commands_protos.VoteSubmission, "vote_submission", 200),
    (commands_protos.WithdrawSubmission, "withdraw_submission", 200),
]


##################################################################################################################
##                          This section largely from the protofuzz library with a tweak                        ##
##                          to handle an infinite recursion on protbuf Value members                            ##
##################################################################################################################


def descriptor_to_generator(cls_descriptor, cls, limit=0):
    """Convert protobuf descriptor to a protofuzz generator for same type."""
    generators = []
    for descriptor in cls_descriptor.fields_by_name.values():
        if descriptor.name == "args":

            def _inf_yield():
                while True:
                    yield Value(string_value="afrawawf")

            generator = protofuzz.gen.IterValueGenerator(descriptor.name, _inf_yield())
            generator.set_name(descriptor.name)
        else:
            generator = _prototype_to_generator(descriptor, cls)

        if limit != 0:
            generator.set_limit(limit)

        generators.append(generator)

    return cls(cls_descriptor.name, *generators)


def _prototype_to_generator(descriptor, cls):
    """Return map of descriptor to a protofuzz generator."""
    _fd = D.FieldDescriptor
    generator = None

    ints32 = [
        _fd.TYPE_INT32,
        _fd.TYPE_UINT32,
        _fd.TYPE_FIXED32,
        _fd.TYPE_SFIXED32,
        _fd.TYPE_SINT32,
    ]
    ints64 = [
        _fd.TYPE_INT64,
        _fd.TYPE_UINT64,
        _fd.TYPE_FIXED64,
        _fd.TYPE_SFIXED64,
        _fd.TYPE_SINT64,
    ]
    ints_signed = [
        _fd.TYPE_INT32,
        _fd.TYPE_SFIXED32,
        _fd.TYPE_SINT32,
        _fd.TYPE_INT64,
        _fd.TYPE_SFIXED64,
        _fd.TYPE_SINT64,
    ]

    if descriptor.type in ints32 + ints64:
        bitwidth = [32, 64][descriptor.type in ints64]
        unsigned = descriptor.type not in ints_signed
        generator = protofuzz._int_generator(descriptor, bitwidth, unsigned)
    elif descriptor.type == _fd.TYPE_DOUBLE:
        generator = protofuzz._float_generator(descriptor, 64)
    elif descriptor.type == _fd.TYPE_FLOAT:
        generator = protofuzz._float_generator(descriptor, 32)
    elif descriptor.type == _fd.TYPE_STRING:
        generator = protofuzz._string_generator(descriptor)
    elif descriptor.type == _fd.TYPE_BYTES:
        generator = protofuzz._bytes_generator(descriptor)
    elif descriptor.type == _fd.TYPE_BOOL:
        generator = protofuzz.gen.IterValueGenerator(descriptor.name, [True, False])
    elif descriptor.type == _fd.TYPE_ENUM:
        generator = protofuzz._enum_generator(descriptor)
    elif descriptor.type == _fd.TYPE_MESSAGE:
        generator = descriptor_to_generator(descriptor.message_type, cls)
        generator.set_name(descriptor.name)
    else:
        raise RuntimeError("type {} unsupported".format(descriptor.type))

    return generator


class JSONHandlingProtobufGenerator(protofuzz.ProtobufGenerator):
    """A "fuzzing strategy" class that is associated with a Protobuf class.

    Currently, two strategies are supported:

     - permute()
        Generate permutations of fuzzed values for the fields.

     - linear()
        Generate fuzzed instances in lock-step (this is equivalent to running zip(*fields).

    """

    def _iteration_helper(self, iter_class, limit):
        generator = descriptor_to_generator(self._descriptor, iter_class, limit)

        if limit:
            generator.set_limit(limit)

        # Create dependencies before beginning generation
        for args in self._dependencies:
            generator.make_dependent(*args)

        for fields in generator:
            yield protofuzz._fields_to_object(self._descriptor, fields)


##################################################################################################################
##################################################################################################################


@pytest.mark.fuzz
@pytest.mark.full
@pytest.mark.parametrize("command, command_type, num_combos", COMMAND_AND_TYPES)
def test_fuzz_command(context, command, command_type, num_combos, market, traders):
    """ """
    _fuzz_command(
        context=context,
        protobuf_cls=command,
        submission_type=command_type,
        num_combos=num_combos,
    )


def _fuzz_command(context, protobuf_cls, submission_type, num_combos):
    """ """
    fuzzer = JSONHandlingProtobufGenerator(protobuf_cls.DESCRIPTOR)
    for fuzz_proto in fuzzer.linear(num_combos):
        _send_tx(context=context, input_data=fuzz_proto, submission_type=submission_type)
        Network.wait_for_network_ready()


def _send_tx(context, input_data, submission_type):
    # Retrieve and store key data that's required for the proof of work calculation
    block_height, block_hash, chain_id = networkMod.get_key_node_details()

    # Create a random transaction ID
    tx_id = utils.get_new_transaction_identifier()
    pow_difficulty = int(networkMod.return_network_param("spam.pow.difficulty"))
    # Perform proof of work calculations to get the nonce value
    nonce, hash_data = Wallet.proof_of_work(
        blockHash=block_hash,
        txID=tx_id,
        difficulty=pow_difficulty,
        hashFunction="sha3_24_rounds",
    )

    transaction_info = {submission_type: input_data}
    input_data = transaction_proto.InputData(nonce=450, block_height=block_height, **transaction_info)

    chain_id_bytes = bytes(chain_id, "utf-8") + b"\0"
    input_data_serialised = chain_id_bytes + input_data.SerializeToString()

    # Generate a valid Signature from one of the wallets available
    wallet_name = context["valid_proposer"][0][0]
    pub_key = context["valid_proposer"][0][1]

    # Generate the signature for the input data
    base64_input_data = base64.b64encode(input_data_serialised).decode("ASCII")
    wcli = Wallet.get_wallet_client(settings.get_base_url()["walletserver"])
    wcli.login(wallet_name, settings.good_wallet_pass()).raise_for_status()

    r = wcli.signtx(base64_input_data, pub_key)
    logging.info(f"Signature is {r.text}")
    hex_signature = json.loads(r.text)["hexSignature"]

    # Use the hex signature
    trans = transaction_proto.Transaction(
        input_data=input_data.SerializeToString(),
        signature=signature_proto.Signature(
            value=hex_signature,
            algo="vega/ed25519",
            version=1,
        ),
        pub_key=pub_key,
        version=3,
        pow=transaction_proto.ProofOfWork(tid=tx_id.decode(), nonce=nonce),
    )

    # Create the SubmitTransaction request
    request = core_proto.SubmitTransactionRequest(tx=trans, type=core_proto.SubmitTransactionRequest.Type.TYPE_SYNC)

    return api.grpc_stub_trd_core.SubmitTransaction(request)
