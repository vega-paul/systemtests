# Changelog

## Unreleased

### 🚨 Breaking changes
- [](https://github.com/vegaprotocol/system-tests/pull/xxx) -

### 🗑️  Deprecation
- [](https://github.com/vegaprotocol/system-tests/pull/xxx) -

### 🛠  Improvements
- [1356](https://github.com/vegaprotocol/system-tests/pull/1356) - Negative decimals tests
- [1363](https://github.com/vegaprotocol/system-tests/pull/1363) - Test for ASSP020
- [1338](https://github.com/vegaprotocol/system-tests/pull/1338) - Extra checkpoint test for settled market.
- [1332](https://github.com/vegaprotocol/system-tests/pull/1332) - Extra checkpoint test for agreed checkpoint hash.
- [1259](https://github.com/vegaprotocol/system-tests/pull/1259) - Tests for batch market instructions
- [1332](https://github.com/vegaprotocol/system-tests/pull/1332) - Extra checkpoint test.
- [1299](https://github.com/vegaprotocol/system-tests/pull/1299) - Additional tests for proposals
- [1243](https://github.com/vegaprotocol/system-tests/pull/1243) - Tests for rewards
- [1173](https://github.com/vegaprotocol/system-tests/pull/1173) - Extra test for snapshots after checkpoint
- [1163](https://github.com/vegaprotocol/system-tests/pull/1163) - Additional tests for AMND
- [1013](https://github.com/vegaprotocol/system-tests/pull/1013) - Tests for modifying assets.
- [1311](https://github.com/vegaprotocol/system-tests/pull/1311) - Handle empty signature bundles represented by empty string instead of `'0x'`
- [1104](https://github.com/vegaprotocol/system-tests/pull/1104) - Additional oracle tests
- [1046](https://github.com/vegaprotocol/system-tests/pull/1046) - Upgraded tests to use datanode v2 api
- [1012](https://github.com/vegaprotocol/system-tests/pull/1012) - Add test coverage for `0032-PRIM-price_monitoring.md`
- [1002](https://github.com/vegaprotocol/system-tests/pull/1002) - Add clef support for system tests
- [858](https://github.com/vegaprotocol/system-tests/pull/858) - Enforce to have GOBIN set in the scripts Makefile
- [735](https://github.com/vegaprotocol/system-tests/pull/735) - Switch to public ganache image
- [720](https://github.com/vegaprotocol/system-tests/issues/720) - Add utilities to be able to interact with the `multisigcontrol` contract
- [685](https://github.com/vegaprotocol/system-tests/pull/685) - Use `vegacapsule ethereum multisig init` instead of the JS script in system tests
- [659](https://github.com/vegaprotocol/system-tests/pull/659) - Run nightly full system-tests with vegacapsule
- [621](https://github.com/vegaprotocol/system-tests/pull/621) - run approbation for develop/main/master only
- [616](https://github.com/vegaprotocol/system-tests/pull/616) - Add Approbation to CI pipeline
- [526](https://github.com/vegaprotocol/system-tests/pull/526) - Set fee factor network parameters to genesis values
- [523](https://github.com/vegaprotocol/system-tests/pull/523) - Add logging for failing fees tests
- [486](https://github.com/vegaprotocol/system-tests/pull/486) - Refactors `governMod.NewMarket` and declares and oracle case
- [503](https://github.com/vegaprotocol/system-tests/pull/503) - Test checkpoints when restart spans epochs
- [493](https://github.com/vegaprotocol/system-tests/pull/493) - Iterate over the file to find missing (rejected) events
- [488](https://github.com/vegaprotocol/system-tests/pull/488) - Skip modify network settings in mainnet checkpoint test cases
- [484](https://github.com/vegaprotocol/system-tests/pull/484) - Update of voting power script for pipeline run
- [433](https://github.com/vegaprotocol/system-tests/pull/433) - Add full nightly tests run in Jenkins
- [388](https://github.com/vegaprotocol/system-tests/pull/388) - Update `EthereumConfig` with latest proto definition
- [381](https://github.com/vegaprotocol/system-tests/pull/381) - Change to strings and disallow negative offset
- [372](https://github.com/vegaprotocol/system-tests/pull/372) - Replace sleeps in system tests with retry loops
- [367](https://github.com/vegaprotocol/system-tests/pull/367) - Update process for finding `addresses.json`
- [330](https://github.com/vegaprotocol/system-tests/pull/330) - Test checkpoints when restart is within one epoch
- [266](https://github.com/vegaprotocol/system-tests/pull/266) - Implement event scanner to replace gRPC `ObserveEventBus`
- [260](https://github.com/vegaprotocol/system-tests/pull/260) - Specify pytest markers in test jobs
- [217](https://github.com/vegaprotocol/system-tests/pull/217) - Run `BVT` tests only
- [628](https://github.com/vegaprotocol/system-tests/pull/628) - Add infrastructure for adding and removing nodes
- [215](https://github.com/vegaprotocol/system-tests/pull/215) - Check for one stake linking of status `ACCEPTED`
- [631](https://github.com/vegaprotocol/system-tests/pull/631) - Deterministic network parameter resets on teardown
- [641](https://github.com/vegaprotocol/system-tests/pull/641) - Streamline smoke run by untagging and adding concurrency
- [651](https://github.com/vegaprotocol/system-tests/pull/651) - Refactoring to support market, asset and positional precision
- [682](https://github.com/vegaprotocol/system-tests/pull/682) - Asset, market and positional precision tests
- [684](https://github.com/vegaprotocol/system-tests/pull/684) - Price bounds precision tests and rounding fixes
- [716](https://github.com/vegaprotocol/system-tests/pull/716) - Add rationale to proposals
- [727](https://github.com/vegaprotocol/system-tests/issues/727) - Use `SQL` store for capsule system tests
- [724](https://github.com/vegaprotocol/system-tests/pull/724) - Check mainnet pipeline network parameters against genesis.
- [521](https://github.com/vegaprotocol/system-tests/pull/521) - Add test for pending delegations in checkpoints.
- [516](https://github.com/vegaprotocol/system-tests/pull/516) - Add more test coverage for checkpoints.
- [801](https://github.com/vegaprotocol/system-tests/pull/801) - Add more test coverage/class/methods/bug fixes
- [844](https://github.com/vegaprotocol/system-tests/pull/844) - Save event stream to file
- [893](https://github.com/vegaprotocol/system-tests/pull/893) - Update mainnet test job to check stake linkings.
- [898](https://github.com/vegaprotocol/system-tests/pull/898) - Add support for parameter resets at module level to catch all differences
- [975](https://github.com/vegaprotocol/system-tests/pull/975) - Add support for Tendermint built-in application
- [1185](https://github.com/vegaprotocol/system-tests/issues/1185) - Generate fresh `ethereum` keys for `clef` nodes
- [1191](https://github.com/vegaprotocol/system-tests/pull/1191) - Run LNL pipeline in vegacapsule
- [1351](https://github.com/vegaprotocol/system-tests/pull/1351) - Fix LNL test scenario and add docs


### 🔨 Chores
- [1023](https://github.com/vegaprotocol/system-tests/pull/1023) - update scripts after merging protos into vega repo
- [799](https://github.com/vegaprotocol/system-tests/pull/799) - Use new ganache image (`v1.2.2`) with improved `ERC20` bridge and `ERC20` token. Update `ABI` for new smart contracts.
- [731](https://github.com/vegaprotocol/system-tests/pull/731) - Update smart contract image for VC system-tests
- [941](https://github.com/vegaprotocol/system-tests/pull/941) - Add dynamic environment variable for VC configuration filename

### 🐛 Fixes
- [665](https://github.com/vegaprotocol/system-tests/issues/665) - Add ability to wait for orders at price and fix scenarios
- [438](https://github.com/vegaprotocol/system-tests/pull/438) - Fix `LNL` tests after rewards refactor
- [689](https://github.com/vegaprotocol/system-tests/pull/689) - Fix check balances add absolute tolerance only on the integer value
- [690](https://github.com/vegaprotocol/system-tests/pull/690) - Disable settlement test
- [691](https://github.com/vegaprotocol/system-tests/pull/691) - Revert rounding fixes, move scaling to tests where appropriate
- [802](https://github.com/vegaprotocol/system-tests/pull/802) - Fix the limits failures on overnight run
- [795](https://github.com/vegaprotocol/system-tests/pull/795) - Fix 2 intermittent/failing data sourcing tests.
- [816](https://github.com/vegaprotocol/system-tests/pull/816) - Fix flaky liquidity tests.
- [825](https://github.com/vegaprotocol/system-tests/pull/825) - Fix flaky liquidity tests again.
- [841](https://github.com/vegaprotocol/system-tests/pull/841) - Fix timing issues seen when data node is run with snapshot support
- [834](https://github.com/vegaprotocol/system-tests/pull/834) - Fix order submission test library functions to check more errors.
- [867](https://github.com/vegaprotocol/system-tests/pull/867) - Fix new checkpoint tests now that they run on CI.
- [882](https://github.com/vegaprotocol/system-tests/pull/882) - Improved handling of large precisions, added balance difference support, switched on test
- [944](https://github.com/vegaprotocol/system-tests/pull/944) - Rename `test_validators_ranking_scores_stake` to `test_validators_rewards_scores_stake`
- [979](https://github.com/vegaprotocol/system-tests/pull/979) - fix: fixed `now=time.time()` before while loops
- [994](https://github.com/vegaprotocol/system-tests/pull/994) - fix: ensure `vegatools` is available on the path
- [1025](https://github.com/vegaprotocol/system-tests/pull/1025) - fix: remove go mod vendor from makefile
- [1033](https://github.com/vegaprotocol/system-tests/pull/1033) - fix: fixed failing tests on full run due to network order type
- [1057](https://github.com/vegaprotocol/system-tests/pull/1057) - add tests to complete `0028-GOVE-governance.md`
- [1052](https://github.com/vegaprotocol/system-tests/pull/1052) - fix: add test for `0055-TREA-010`
- [1077](https://github.com/vegaprotocol/system-tests/pull/1077) - add more tests to complete `0028-GOVE-governance.md` plus improvements
- [1061](https://github.com/vegaprotocol/system-tests/pull/1061) - fix: adding test for `0056-REWA-040`
- [1102](https://github.com/vegaprotocol/system-tests/pull/1102) - fix: adding test for `0069-VCBS-043`
- [1111](https://github.com/vegaprotocol/system-tests/pull/1111) - fix: adding test for `0010-MARG-001`
- [1112](https://github.com/vegaprotocol/system-tests/pull/1123) - fix: adding test for `rest apis`
- [1113](https://github.com/vegaprotocol/system-tests/pull/1113) - fix: split liquidity provision from proposal 
- [1137](https://github.com/vegaprotocol/system-tests/pull/1137) - fix: additional tests for validator weights `0066-VALW-006, 0066-VALW-007, 0066-VALW-008, 0066-VALW-009` 

### Tests
- [992](https://github.com/vegaprotocol/system-tests/pull/992) - Add test coverage for `0027-assp-asset_proposal.md` and `0031-ETHB-ethereum_bridge_spec.md`
- [974](https://github.com/vegaprotocol/system-tests/pull/974) - Add test coverage for `0051-PROD-product.md`
- [901](https://github.com/vegaprotocol/system-tests/pull/901) - Add test coverage for `0039-MKTD-market_depth_calculation.md`
- [943](https://github.com/vegaprotocol/system-tests/pull/943) - Add test coverage for `0013-ACCT-accounts.md`
- [920](https://github.com/vegaprotocol/system-tests/pull/920) - Add test coverage for `0013-ACCT-accounts.md`
- [907](https://github.com/vegaprotocol/system-tests/pull/907) - Add test coverage for `0013-ACCT-accounts.md`
- [895](https://github.com/vegaprotocol/system-tests/pull/895) - Add test coverage for `0026-AUCT-auctions.md`
- [855](https://github.com/vegaprotocol/system-tests/pull/855) - Add test coverage for `0061-REWP-pos_rewards.md`
- [1012](https://github.com/vegaprotocol/system-tests/pull/1012) - Add test coverage for `0032-PRIM-price_monitoring.md`
- [916](https://github.com/vegaprotocol/system-tests/pull/916) - Add test coverage for `0007-POSN-non_core_positions_api.md`
- [859](https://github.com/vegaprotocol/system-tests/pull/859) - Add initial coverage for `0027-ASSP-asset_proposal.md`, `0031-ETHB-ethereum_bridge_spec` and `0040-ASSF-asset_framework.md`
- [980](https://github.com/vegaprotocol/system-tests/pull/980) - Add test coverage for `0024-OSTA-order_status.md`
- [763](https://github.com/vegaprotocol/system-tests/pull/763) - Additional tests for `0048-DSRI-data_source_internal`
- [775](https://github.com/vegaprotocol/system-tests/pull/775) - Additional tests for `0003-NP-LIMI-limits_aka_training_wheels`
- [1029](https://github.com/vegaprotocol/system-tests/pull/1029) - fix: Add test coverage for `0069-VCBS-041-number-of-slots-increased`
- [1017](https://github.com/vegaprotocol/system-tests/pull/1017) - Tests for `0021-MDAT-market_data_spec.md`
- [863](https://github.com/vegaprotocol/system-tests/pull/863) - Add test coverage for `0025-OCRE-order_submission.md`
- [877](https://github.com/vegaprotocol/system-tests/pull/877) - Add test coverage for `0033-OCAN-cancel_orders.md`
- [889](https://github.com/vegaprotocol/system-tests/pull/889) - Add test coverage for `0001-MKTF-market_framework.md`
- [606](https://github.com/vegaprotocol/system-tests/pull/606) - Add test coverage for `0038-OLIQ-003 liquidity provision`
- [610](https://github.com/vegaprotocol/system-tests/pull/610) - Add test coverage for `0057-TRAN-transfers.md`
- [592](https://github.com/vegaprotocol/system-tests/pull/592) - Add test coverage for `0004-AMND-amends.md`
- [527](https://github.com/vegaprotocol/system-tests/pull/527) - Add test coverage for `0037-OPEG-pegged_orders.md`
- [820](https://github.com/vegaprotocol/system-tests/pull/820) - Add test coverage for `0062-SPAM-spam_protection.md`
- [854](https://github.com/vegaprotocol/system-tests/pull/854) - Add coverage for `0043-MKTL-market_lifecycle.md`
- [836](https://github.com/vegaprotocol/system-tests/pull/836) - Add coverage and placeholders for `0031-ETHB-ethereum_bridge_spec.md`
- [823](https://github.com/vegaprotocol/system-tests/pull/823) - Add coverage for `0061-REWP-pos_rewards.md`
- [822](https://github.com/vegaprotocol/system-tests/pull/822) - Add coverage for `0052-FPOS-fractional_orders_positions.md`
- [808](https://github.com/vegaprotocol/system-tests/pull/808) - Add more test coverage for `0045-DSRC-data_sourcing.md`, `0046-DSRM-data_source_signed_message.md`, `0047-DSRF-data_source_filter.md`, `0048-DSRI-data_source_internal.md`
- [807](https://github.com/vegaprotocol/system-tests/pull/807) - Add test coverage for validator performance score `0064-VALP-validator_performance_based_rewards.md`
- [787](https://github.com/vegaprotocol/system-tests/pull/787) - Add test coverage for Built-in Product: Cash Settled Futures `0016-PFUT-product_builtin_future.md`
- [798](https://github.com/vegaprotocol/system-tests/pull/798) - Add test coverage for trading rewards `0056-REWA-rewards_overview.md`
- [756](https://github.com/vegaprotocol/system-tests/pull/756) - Add test coverage for settlement updated `0002-STTL-settlement.md`
- [759](https://github.com/vegaprotocol/system-tests/pull/759) - Add test coverage for Vega hot key rotation `0067-KEYS-key_management.md`
- [658](https://github.com/vegaprotocol/system-tests/pull/658) - Add test coverage for `0066-VALW-validator_tendermint_weights.md`
- [629](https://github.com/vegaprotocol/system-tests/pull/629) - Add test coverage for `0002-STTL-settlement.md`
- [618](https://github.com/vegaprotocol/system-tests/pull/618) - Add test coverage for `0022-AUTH-auth.md`
- [607](https://github.com/vegaprotocol/system-tests/pull/607) - Add test coverage for `0006-POSI_core.md`
- [342](https://github.com/vegaprotocol/system-tests/issues/342) - Add test coverage for `0077-SNAP-snapshots.md`
- [683](https://github.com/vegaprotocol/system-tests/pull/683) - Add test coverage for `0055-TREA-on_chain_treasury.md`
- [721](https://github.com/vegaprotocol/system-tests/issues/721) - Add test coverage for `0045-DSRC-data_sourcing.md`, `0046-DSRM-data_source_signed_message.md`, `0047-DSRF-data_source_filter.md`, `0048-DSRI-data_source_internal.md`
- [712](https://github.com/vegaprotocol/system-tests/pull/712) - Add test coverage and support for market updates `0028-GOVE-governance.md`
- [987](https://github.com/vegaprotocol/system-tests/pull/987) - Additional test for `0069-VCBS-validators_chosen_by_stake`
- [1202](https://github.com/vegaprotocol/system-tests/pull/1202) - Additional test for `0026-AUCT-auctions.md`
- [1292](https://github.com/vegaprotocol/system-tests/pull/1292) - Additional tests for `0021-MDAT-market_data_spec.md`
- [1305](https://github.com/vegaprotocol/system-tests/pull/1305) - Add test for `0029-FEES-010`
- [1308](https://github.com/vegaprotocol/system-tests/pull/1308) - Additional tests for `0027-ASSP-asset_proposal.md`
- [1303](https://github.com/vegaprotocol/system-tests/pull/1303) - Additional tests for `0069-VCBS-validators_chosen_by_stake.md`
- [1321](https://github.com/vegaprotocol/system-tests/pull/1321) - Additional test for `0027-ASSP-asset_proposal`
- [1323](https://github.com/vegaprotocol/system-tests/pull/1323) - Tests for `0020-APIS-core_api.md`
- [1333](https://github.com/vegaprotocol/system-tests/pull/1333) - Additional tests for `0039-MKTD-market_depth_calculation.md`
- [1324](https://github.com/vegaprotocol/system-tests/pull/1324) - Tests for GraphQL queries
