Feature: Smart contract tests


  Background:
    Given Create web3 token and staking bridge instances for token and staking bridge
    And Create vega user wallet and pubic key
    And establish eth accounts for test
#    And we get the current staked balance
#    And we unstake the staked balance to begin the tests


  Scenario: Stake ERC20 Token and confirm balances and events

    Given mint a random number of tokens and confirm balance
    And we get the current staked balance
    And we use the bridge contract to approve the deposit of the new eth token balance
    And vega event bus stream is open for staking events
    When we use the bridge contract to stake the eth token balance
    Then confirm the eth account balance has been reduced and the staking balance has been increased
    And we get the stake deposited event logs and confirm content
    And we get the STATUS_PENDING & STATUS_ACCEPTED stake event from vega event bus


  Scenario: Transfer Stake Token and confirm balances and events

      Given mint a random number of tokens and confirm balance
     And Approve and Stake some tokens to staking bridge and confirm staked balance is correct
    When we transfer the stake to another ethereum account
    Then we see the balance transferred between the accounts

  Scenario: Unstake Tokens and confirm balances and events

    Given mint a random number of tokens and confirm balance
    And Approve and Stake some tokens to staking bridge and confirm staked balance is correct
    And vega event bus stream is open for staking events
    When we unstake the tokens
    And confirm the current staked balance after unstaking has been reduced
    And we get the stake withdrawal event logs and confirm content
    Then we get the STATUS_ACCEPTED unstake event from vega event bus

  Scenario: Delegate and Undelegate stake to a valid party on valid node

    Given mint a random number of tokens and confirm balance
    And Approve and Stake some tokens to staking bridge and confirm staked balance is correct
    And we get the list of available nodes
    And we get the stake balances for the target node
    And we check the epoch length to 5s and sleep 5s
    And we check the core has seen the staking balance
    And we pause for a new epoch
    And vega event bus stream is open for delegations

    When we submit a delegation command to a party and node in the network

    And we apply the competitionLevel param to the delegated
    Then we get the vega delegation_balance event and confirm ok
    And the delegation rest endpoint holds the correct details including balance
    And we confirm the stake for the target node contains the correct total stake
    And we confirm the delegation balance for the party for the given node has updated
    And we submit a undelegate command to a party and node in the network
    And we confirm the node staking balance (after the undelegation) for the party has updated
    And we get the vega undelegation events and confirm ok


#  Scenario:Rewards withdrawal
#    Given The staking rewards (vega tokens) are deposited into the reward pool
#    And A user delegates stake to a validator in the network
#    And We allow an epoch to pass so that the rewards are distributed to users
#    When We allow the delay for the distibution of the reward after epoch to pass too
#    Then User have now a balance in the reward asset available (can see throiugh the REST endpoint GET /parties/PARTY_ID/accounts on the data node)
#    And User can withdraw their rewards successfully



