/* groovylint-disable CompileStatic, DuplicateMapLiteral, DuplicateStringLiteral, GStringExpressionWithinString, LineLength, NestedBlockDepth, NoDef, SpaceInsideParentheses, UnnecessaryGetter, VariableName, VariableTypeRequired */
@Library('vega-shared-library@capsule-jenkins-pipeline-for-system-tests') _

/* properties of scmVars (example):
    - GIT_BRANCH:PR-40-head
    - GIT_COMMIT:05a1c6fbe7d1ff87cfc40a011a63db574edad7e6
    - GIT_PREVIOUS_COMMIT:5d02b46fdb653f789e799ff6ad304baccc32cbf9
    - GIT_PREVIOUS_SUCCESSFUL_COMMIT:5d02b46fdb653f789e799ff6ad304baccc32cbf9
    - GIT_URL:https://github.com/vegaprotocol/vega.git
*/
def scmVars = null
def version = 'UNKNOWN'
def versionHash = 'UNKNOWN'
def commitHash = 'UNKNOWN'

pipeline {
    agent any
    options {
        skipDefaultCheckout true
        timestamps()
        timeout(time: 2, unit: 'HOURS')
    }
    parameters {
        string( name: 'VEGA_CORE_BRANCH', defaultValue: '',
                description: '''Git branch, tag or hash of the vegaprotocol/vega repository.
                    e.g. "develop", "v0.44.0 or commit hash. Default empty: use latests published version.''')
        string( name: 'DATA_NODE_BRANCH', defaultValue: '',
                description: '''Git branch, tag or hash of the vegaprotocol/data-node repository.
                    e.g. "develop", "v0.44.0" or commit hash. Default empty: use latests published version.''')
        string( name: 'VEGAWALLET_BRANCH', defaultValue: '',
                description: '''Git branch, tag or hash of the vegaprotocol/vegawallet repository.
                    e.g. "develop", "v0.9.0" or commit hash. Default empty: use latest published version.''')
        string( name: 'ETHEREUM_EVENT_FORWARDER_BRANCH', defaultValue: '',
                description: '''Git branch, tag or hash of the vegaprotocol/ethereum-event-forwarder repository.
                    e.g. "main", "v0.44.0" or commit hash. Default empty: use latest published version.''')
        string(name: 'DEVOPS_INFRA_BRANCH', defaultValue: 'master', description: 'Git branch name of the vegaprotocol/devops-infra repository')
        string(name: 'VEGATOOLS_BRANCH', defaultValue: 'develop', description: 'Git branch name of the vegaprotocol/vegatools repository')
        string(name: 'PROTOS_BRANCH', defaultValue: 'develop', description: 'Git branch name of the vegaprotocol/protos repository')
        string(name: 'VALIDATOR_NODE_COUNT', defaultValue: '2', description: 'Number of validator nodes when running system-tests')
        string(name: 'NON_VALIDATOR_NODE_COUNT', defaultValue: '1', description: 'Number of non-validator nodes when running system-tests')
        string(name: 'SYSTEM_TESTS_TEST_FUNCTION', defaultValue: '', description: 'Run only a tests with a specified function name. This is actually a "pytest -k $TEST_FUNCTION_NAME" command-line argument, see more: https://docs.pytest.org/en/stable/usage.html')
        string(name: 'SYSTEM_TESTS_TEST_DIRECTORY', defaultValue: '', description: 'Run tests from files in this directory and all sub-directories')
        string(name: 'SYSTEM_TESTS_TEST_MARK', defaultValue: 'smoke', description: 'Run tests only with the following pytest marks')
        string(name: 'SYSTEM_TESTS_LNL_LOAD_TIMEOUT', defaultValue: '', description: 'Override how long the LNL System tests will wait for the network to load from a checkpoint before failing.')
        string(name: 'VEGATOOLS', defaultValue: '', description: 'Path to the vegatools binary.')
        booleanParam(name: 'SYSTEM_TESTS_DEBUG', defaultValue: false, description: 'Enable debug logs for system-tests execution')
    }

    stages {
        stage('Config') {
            steps {
                cleanWs()
                sh 'printenv'
                echo "params=${params}"
                echo "isPRBuild=${isPRBuild()}"
                script {
                    params = pr.injectPRParams()
                }
                echo "params (after injection)=${params}"
            }
        }
        stage('Git Clone') {
            options { retry(3) }
            steps {
                script {
                    scmVars = checkout(scm)
                    versionHash = sh (returnStdout: true, script: "echo \"${scmVars.GIT_COMMIT}\"|cut -b1-8").trim()
                    version = sh (returnStdout: true, script: "git describe --tags 2>/dev/null || echo ${versionHash}").trim()
                    commitHash = getCommitHash()
                }
                echo "scmVars=${scmVars}"
                echo "commitHash=${commitHash}"
            }
        }

        stage('Linters') {
            parallel {
                stage('[FIXME] Python') {
                    options { retry(3) }
                    steps {
                        echo 'TODO: enable linter and fix all the issues'
                    // sh "git ls-files '*.py'"
                    // sh "git ls-files '*.py' | xargs flake8"
                    // sh "git ls-files '*.py' | xargs black -l 79 --check --diff"
                    }
                }
                stage('[FIXME] shellcheck') {
                    options { retry(3) }
                    steps {
                        echo 'TODO: enable linter and fix all the issues'
                    // sh "git ls-files '*.sh'"
                    // sh "git ls-files '*.sh' | xargs shellcheck"
                    }
                }
                stage('yamllint') {
                    options { retry(3) }
                    steps {
                        sh "git ls-files '*.yml' '*.yaml'"
                        sh "git ls-files '*.yml' '*.yaml' | xargs yamllint -s -d '{extends: default, rules: {line-length: {max: 160}}}'"
                    }
                }
                stage('json format') {
                    options { retry(3) }
                    steps {
                        sh "git ls-files '*.json'"
                        sh "for f in \$(git ls-files '*.json'); do echo \"check \$f\"; jq empty \"\$f\"; done"
                    }
                }
                stage('markdown spellcheck') {
                    options { retry(3) }
                    steps {
                        ansiColor('xterm') {
                            sh 'mdspell --en-gb --ignore-acronyms --ignore-numbers --no-suggestions --report "**/*.md"'
                        }
                    }
                }
                stage('approbation') {
                    when {
                        anyOf {
                            branch 'develop'
                            branch 'main'
                            branch 'master'
                        }
                    }
                    steps {
                        script {
                            runApprobation ignoreFailure: !isPRBuild(),
                                systemTests: commitHash
                        }
                    }
                }
            }
        }

        stage('Determine tests to run') {
            steps {
                script {
                    if ( env.CHANGE_TARGET ) {
                        // if on PR branch
                        sh label: 'List modified files', script: '''
                            git diff --name-only origin/${CHANGE_TARGET}... --
                        '''
                    }
                }
            }
        }

        stage(' ') {
            parallel {
                stage('System Tests') {
                    steps {
                        script {
                            systemTests systemTests: commitHash,
                                testDirectory: env.TEST_DIRECTORY,
                                testFunction: params.SYSTEM_TESTS_TEST_FUNCTION,
                                testMark: params.SYSTEM_TESTS_TEST_MARK,
                                vegaCore: params.VEGA_CORE_BRANCH,
                                dataNode: params.DATA_NODE_BRANCH,
                                vegawallet: params.VEGAWALLET_BRANCH,
                                vegatools: params.VEGATOOLS_BRANCH,
                                devopsInfra: params.DEVOPS_INFRA_BRANCH,
                                protos: params.PROTOS_BRANCH,
                                validators: params.VALIDATOR_NODE_COUNT,
                                nonValidators: params.NON_VALIDATOR_NODE_COUNT,
                                systemTestsDebug: params.SYSTEM_TESTS_DEBUG
                        }
                    }
                }
                stage('LNL System Tests') {
                    steps {
                        script {
                            systemTestsLNL systemTests: commitHash,
                                testDirectory: 'tests',
                                testLnlLoadTimeout: params.SYSTEM_TESTS_LNL_LOAD_TIMEOUT,
                                vegaCore: params.VEGA_CORE_BRANCH,
                                dataNode: params.DATA_NODE_BRANCH,
                                vegawallet: params.VEGAWALLET_BRANCH,
                                vegatools: params.VEGATOOLS_BRANCH,
                                devopsInfra: params.DEVOPS_INFRA_BRANCH,
                                protos: params.PROTOS_BRANCH,
                                validators: params.VALIDATOR_NODE_COUNT,
                                nonValidators: params.NON_VALIDATOR_NODE_COUNT,
                                systemTestsDebug: params.SYSTEM_TESTS_DEBUG,
                        }
                    }
                }
                stage('Capsule System Tests') {
                    node('system-tests-capsule') {
                        steps {
                            script {
                                capsuleSystemTests branchVega: params.VEGA_CORE_BRANCH,
                                branchDataNode: params.DATA_NODE_BRANCH,
                                branchSystemTests: commitHash,
                                branchVegawallet: params.VEGAWALLET_BRANCH,
                                branchProtos: params.PROTOS_BRANCH,,
                                branchVegatools: params.VEGATOOLS_BRANCH,,
                                systemTestsDebug: params.SYSTEM_TESTS_DEBUG,
                                ignoreFailure: true,

                            }
                        }
                    }
                }
            }
        }
    }
    post {
        success {
            retry(3) {
                script {
                    slack.slackSendCISuccess name: 'System-Tests Repo CI', channel: '#qa-notify'
                }
            }
        }
        unsuccessful {
            retry(3) {
                script {
                    slack.slackSendCIFailure name: 'System-Tests Repo CI', channel: '#qa-notify'
                }
            }
        }
    }
}
