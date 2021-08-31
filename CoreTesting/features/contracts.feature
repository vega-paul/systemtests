Feature: Smart contract tests


  Scenario: Stake then Withdraw ERC20 Token and confirm balances and events
    Given Create web3 token and staking bridge instances for token and staking bridge
    And Create vega user wallet and pubic key
    And check eth account balance and mint an eth token if balance is 0
    And we get the eth account balance
    And we get the current staked balance
    And we use the bridge contract to approve the deposit of the new eth token balance
    And vega event bus stream is open
    When we use the bridge contract to stake the eth token balance
    Then confirm the eth account balance has been reduced and the staking balance has been increased
    And we get the stake deposited event logs and confirm content
#    And we get the STATUS_FINALISED stake event from vega event bus

    Then we remove stake from bridge for the account
    And confirm the current staked balance after withdrawal has been reduced
    And we get the stake withdrawal event logs and confirm content
#    And we get the STATUS_FINALISED unstake event from vega event bus





