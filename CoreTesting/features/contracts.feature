Feature: Smart contract tests


  Background:
    Given Create web3 token and staking bridge instances for token and staking bridge
    And Create vega user wallet and pubic key
    And establish eth accounts for test


  Scenario: Stake ECR20 Token and confirm balances and events

    Given check eth account balance and mint an eth token if balance is 0
    And we get the eth account balance
    And we get the current staked balance
    And we use the bridge contract to approve the deposit of the new eth token balance
    And vega event bus stream is open
    When we use the bridge contract to stake the eth token balance
    Then confirm the eth account balance has been reduced and the staking balance has been increased
    And we get the stake deposited event logs and confirm content
    And we get the STATUS_PENDING & STATUS_ACCEPTED stake event from vega event bus

   Scenario: Transfer Stake Token and confirm balances and events

     Given Stake balance exists on staking contract
    And vega event bus stream is open for transfer
    When we transfer the stake to another ethereum account
    And we see the balance transferred between the accounts

  Scenario: Unstake Tokens and confirm balances and events

    Given we unstake the tokens
    And confirm the current staked balance after withdrawal has been reduced
    And we get the stake withdrawal event logs and confirm content
    Then we get the STATUS_ACCEPTED unstake event from vega event bus

  Scenario: Nominate stake to a valid party on valid node

    Given A party with existing stake amount
    When we submit a delegation command to a party and node in the network
    Then we confirm the stake for the target node contains the correct total stake
    And we confirm the deglation balance for the party for the given node has updated








