import hashlib


def deterministic_id(wallet_response):
    """
    Return the ID that core deterministically creates from the transaction signature
    """
    m = hashlib.sha3_256()

    sig = wallet_response["tx"]["signature"]["value"]
    m.update(bytes.fromhex(sig))
    return m.digest().hex()
