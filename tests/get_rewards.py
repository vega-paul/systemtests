
import requests
import json

baseurl = 'https://n10.testnet.vega.xyz/datanode/rest'


parties = requests.get(baseurl + '/parties')


party_list = json.loads(parties.content.decode())

pl = party_list['parties']
for row in pl:

    partyId = row["id"]
    withdrawal_api = requests.get(baseurl + '/withdrawals/party/' + partyId)
    withdrawal = json.loads(withdrawal_api.content.decode())
    with_data = withdrawal["withdrawals"]
    if with_data:
        print(with_data)



print('end')


