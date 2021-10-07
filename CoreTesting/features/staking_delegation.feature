Feature: Staking and Delegation Scenarios


  Background:
    Given Create web3 token and staking bridge instances for token and staking bridge
    And Create vega user wallet and pubic key
    And establish eth accounts for test and clear erc20 bridge eth balances
    And we deposit the rewards pool to ERC20 bridge


  Scenario Outline: Stake ERC20 Token and confirm balances and events

    Given mint <tokens> and confirm balance
    And we get the current staked balance
    And we use the bridge contract to approve the deposit of the new eth token balance
    And vega event bus stream is open for staking events
    When User <stakes_tokens> from the eth token balance to the bridge contract
    Then confirm the <new_eth_account_bal> and the <staked_balance>
    And we get the stake deposited event logs and confirm content
    And we get the STATUS_PENDING & STATUS_ACCEPTED stake event from vega event bus
    Examples:
      |tokens  | stakes_tokens|new_eth_account_bal|staked_balance|
      |10       | 5           |5                  |5           |


  Scenario Outline: Transfer Stake Token and confirm balances and events

    Given mint <tokens> and confirm balance
    And Stake <stakes_tokens> to staking bridge and confirm staked balance is correct
    When we <transfer_stake> to another ethereum account
    Then we confirm the <from_balance> and <to_balance> on the eth_accounts
    Examples:
      | tokens | stakes_tokens|transfer_stake|from_balance|to_balance|
      | 50     | 40           |30            |10          |30        |


  Scenario Outline: Unstake tokens and confirm balances and events

    Given mint <tokens> and confirm balance
    And Stake <stakes_tokens> to staking bridge and confirm staked balance is correct
    And vega event bus stream is open for staking events
    When we <unstake> the tokens
    Then confirm the <new_eth_account_bal> and the <staked_balance>
    And we get the stake withdrawal event logs and confirm content
    And we get the STATUS_ACCEPTED unstake event from vega event bus
    Examples:
      | tokens | stakes_tokens | unstake|new_eth_account_bal|staked_balance|
      | 100    |99             | 98     |               99 |1             |

  Scenario Outline: Delegate and Undelegate stake to a valid party on valid node

    Given mint <tokens> and confirm balance
    And Stake <stakes_tokens> to staking bridge and confirm staked balance is correct
    And we get the list of available nodes and identify one for use
    And we check the epoch length to 5s and sleep 5s
    And we check the core has seen the staking balance
    And we pause for a new epoch
    And we get the historic stake balances for the target node
    And vega event bus stream is open to listen to delegations
    When we submit a delegation command to a party and node in the network for <delegated_tokens>
    And we pause for a new epoch
    And we apply the competitionlevel factor
    And we get the vega delegation_balance event and confirm ok
    And we confirm the staked balances on the node after delegation

#    And the parties delegation details including balance are correct
#    Then submit a undelegate command to a party and node in the network
#    And we pause for a new epoch
#    And we confirm the node staking balance (after the undelegation) for the party has updated
#    And we get the post undelegation delegation_balance event and confirm new balance reflected
#    And we pause for a new epoch
#    And we get the parties account balance
#     And we check reward <asset_balance> in the parties account
    Examples:
      | tokens | stakes_tokens|delegated_tokens|
      |50      | 14            |7               |

#  Scenario:Rewards withdrawal
#    Given The staking rewards (vega tokens) are deposited into the reward pool
#    And A user delegates stake to a validator in the network
#    And We allow an epoch to pass so that the rewards are distributed to users
#    When We allow the delay for the distribution of the reward after epoch to pass too
#    Then User have now a balance in the reward asset available (can see throiugh the REST endpoint GET /parties/PARTY_ID/accounts on the data node)
#    And User can withdraw their rewards successfully



