import grpc
from google.rpc import status_pb2, error_details_pb2


def is_status_detail(x):
    """
    Return True if a metadata is a grpc-status-details
    """
    if (
        hasattr(x, "key")
        and (hasattr(x, "value"))
        and x.key.startswith("grpc-status-details")
    ):
        return True
    return False


def get_status_metadata(err):
    """
    Extracts error details from a grpc.RpcError.
    Returns a status object and a list of details.
    """
    if not isinstance(err, grpc.RpcError):
        raise ValueError(type(err))
    metadata = err.trailing_metadata()

    # get only metadata relevant to status details
    status_md = [x for x in metadata if is_status_detail(x)]
    st = None
    if status_md:
        for md in status_md:
            st = status_pb2.Status()
            # there should be exactly one status for every RpcError
            # so MergeFromString should at worst append more details
            # but never override st.message and st.code in every loop
            st.MergeFromString(md.value)

    # no details
    if st is not None:
        if hasattr(st, "details"):
            if len(st.details) == 0:
                return (st, None)
    else:
        return (st, None)
    # st.details contains a protobuf 'any' type so it is packed
    # In order to access it from Python we have to unpack it
    unpacked = []
    for det in st.details:
        val = unpack_details(det)
        unpacked.append(val)
    st.ClearField(str("details"))
    return (st, unpacked)


def unpack_details(grpc_detail):
    """Unpack a grpc status detail field (which is a protobuf 'any' type).
    """
    if grpc_detail.Is(error_details_pb2.BadRequest.DESCRIPTOR):
        val = error_details_pb2.BadRequest()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.PreconditionFailure.DESCRIPTOR):
        val = error_details_pb2.PreconditionFailure()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.RetryInfo.DESCRIPTOR):
        val = error_details_pb2.RetryInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.DebugInfo.DESCRIPTOR):
        val = error_details_pb2.DebugInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.QuotaFailure.DESCRIPTOR):
        val = error_details_pb2.QuotaFailure()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.RequestInfo.DESCRIPTOR):
        val = error_details_pb2.RequestInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.ResourceInfo.DESCRIPTOR):
        val = error_details_pb2.ResourceInfo()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.Help.DESCRIPTOR):
        val = error_details_pb2.Help()
        grpc_detail.Unpack(val)
        return val
    elif grpc_detail.Is(error_details_pb2.LocalizedMessage.DESCRIPTOR):
        val = error_details_pb2.LocalizedMessage()
        grpc_detail.Unpack(val)
        return val
    else:
        # raise ValueError(grpc_detail.type_url)
        raise ValueError(grpc_detail.value)
