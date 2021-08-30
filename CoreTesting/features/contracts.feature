Feature: Smart contract tests

  Background:
    Given Create web3 token instance using 'tVOTE' and 'Base_Faucet_Token_ABI'
    And Created web3 bridge instance using staking_bridge and Vega_Staking_Bridge_ABI

  Scenario: stake token to bridge


#    And eth account wallets are established
#
#  Scenario: Deposit then Withdraw ECR20 Token and confirm balances
#    Given Create vega users wallet and pubic key
#    And vega event bus stream is open
#    And we get the eth token balance of eth account 0
#    And mint an eth token if the eth account 0 balance is 0
#    And we get the new eth token balance
#    When we use the bridge contract to approve the deposit of the new eth token balance
#    And we use the bridge contract to deposit 1 eth token to the vega wallet
#    Then when we check the vega wallet balance is contains 1 eth token
#    And the eth token balance has been reduced to 0
#    And we get the STATUS_OPEN event from vega event bus
#    And we get the STATUS_FINALISED event from vega event bus


