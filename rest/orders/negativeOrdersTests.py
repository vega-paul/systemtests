import requests

# TODO: Pull BASEURL from conftest.py
BASEURL = "http://127.0.0.1:3003"


def test_PrepareSubmitOrder_emptysubmission():
    # Test for vega#1544
    for info, url, func in [
        (
            "Submit",
            "{base}/orders/prepare".format(base=BASEURL),
            requests.post
        ),
        (
            "Amend",
            "{base}/orders/prepare/1234".format(base=BASEURL),
            requests.put
        ),
        (
            "Cancel",
            "{base}/orders/prepare/1234".format(base=BASEURL),
            requests.delete
        ),
    ]:
        code = 0
        try:
            response = func(url, json={})
        except requests.exceptions.ConnectionError:
            # Do not call assert from an except block. This keeps the pytest
            # stacktrace short.
            code = 1
            # If a ConnectionError is thrown, it may mean the vega node died
            # while attempting to process the request.

        assert code == 0, (
            "Received ConnectionError during Prepare{}Order").format(info)
