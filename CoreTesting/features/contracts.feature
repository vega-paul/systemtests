Feature: Smart contract tests


  Scenario: Stake ECR20 Token and confirm balances
    Given Create web3 instances for token and staking bridge
    And Create vega user wallet and pubic key
    And check eth account balance and mint an eth token if balance is 0
    And we get the eth account balance
    And we get the current staked balance
    And we use the bridge contract to approve the deposit of the new eth token balance
    And vega event bus stream is open
    When we use the bridge contract to stake the eth token balance
    Then confirm the eth account balance has been reduced and the staking balance has been increased
    And we get the stake deposited event logs and confirm content
    And we get the STATUS_FINALISED event from vega event bus


#   And we use the bridge contract to deposit 1 eth token to the vega wallet
#    Then when we check the vega wallet balance is contains 1 eth token
#    And the eth token balance has been reduced to 0
#    And we get the STATUS_OPEN event from vega event bus



