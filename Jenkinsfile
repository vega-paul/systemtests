pipeline {
    agent { label 'system-tests' }
    options {
        skipDefaultCheckout true
        timestamps()
        timeout(time: 2, unit: 'HOURS')
    }
    parameters {
        string(name: 'VEGA_CORE_BRANCH', defaultValue: 'develop', description: 'Git branch name of the vegaprotocol/vega repository')
        string(name: 'DATA_NODE_BRANCH', defaultValue: 'develop', description: 'Git branch name of the vegaprotocol/data-node repository')
        string(name: 'DEVOPS_INFRA_BRANCH', defaultValue: 'master', description: 'Git branch name of the vegaprotocol/devops-infra repository')
        string(name: 'PROTOS_BRANCH', defaultValue: 'develop', description: 'Git branch name of the vegaprotocol/protos repository')
        string(name: 'SYSTEM_TESTS_VALIDATOR_NODE_COUNT', defaultValue: '1', description: 'Number of validator nodes when running system-tests')
        string(name: 'SYSTEM_TESTS_NON_VALIDATOR_NODE_COUNT', defaultValue: '1', description: 'Number of non-validator nodes when running system-tests')
        string(name: 'SYSTEM_TESTS_TEST_FUNCTION', defaultValue: '', description: 'Run only a tests with a specified function name. This is actually a "pytest -k $TEST_FUNCTION_NAME" command-line argument, see more: https://docs.pytest.org/en/stable/usage.html')
        string(name: 'SYSTEM_TESTS_TEST_DIRECTORY', defaultValue: '', description: 'Run tests from files in this directory and all sub-directories')
    }
    environment {
        CGO_ENABLED = 0
        GO111MODULE = 'on'
        SLACK_MESSAGE = "System-Tests CI » <${RUN_DISPLAY_URL}|Jenkins ${BRANCH_NAME} Job>${ env.CHANGE_URL ? " » <${CHANGE_URL}|GitHub PR #${CHANGE_ID}>" : '' }"
        // Note: make sure the tag name is not too long
        // Reason: it is used by system-tests for hostnames in dockerised vega, and
        //         there is a limit of 64 characters for hostname
        DOCKER_IMAGE_TAG_LOCAL = "st-${ env.JOB_BASE_NAME.replaceAll('[^A-Za-z0-9\\._]','-') }-${BUILD_NUMBER}-${EXECUTOR_NUMBER}"
        DOCKER_IMAGE_VEGA_CORE_LOCAL = "docker.pkg.github.com/vegaprotocol/vega/vega:${DOCKER_IMAGE_TAG_LOCAL}"
        DOCKER_IMAGE_DATA_NODE_LOCAL = "docker.pkg.github.com/vegaprotocol/data-node/data-node:${DOCKER_IMAGE_TAG_LOCAL}"

        // Used by system-tests/scripts/Makefile
        SYSTEM_TESTS_PORTBASE = "${ Integer.parseInt(env.EXECUTOR_NUMBER) * 1000 + 1000}"
        SYSTEM_TESTS_DOCKER_IMAGE_TAG = "${DOCKER_IMAGE_TAG_LOCAL}"
        VEGA_CORE_IMAGE_TAG = "${DOCKER_IMAGE_TAG_LOCAL}"
        DATA_NODE_IMAGE_TAG = "${DOCKER_IMAGE_TAG_LOCAL}"
        VALIDATOR_NODE_COUNT = "${params.SYSTEM_TESTS_VALIDATOR_NODE_COUNT}"
        NON_VALIDATOR_NODE_COUNT = "${params.SYSTEM_TESTS_NON_VALIDATOR_NODE_COUNT}"
        TEST_FUNCTION = "${params.SYSTEM_TESTS_TEST_FUNCTION}"
        DOCKER_GOCACHE = "${env.GOCACHE}"
    }

    stages {
        stage('Git Clone') {
            parallel {
                stage('system-tests') {
                    options { retry(3) }
                    steps {
                        sh 'printenv'
                        echo "${params}"
                        dir('system-tests') {
                            checkout scm
                        }
                    }
                }
                stage('vega core') {
                    options { retry(3) }
                    steps {
                        dir('vega') {
                            git branch: "${params.VEGA_CORE_BRANCH}", credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/vega.git'
                        }
                    }
                }
                stage('data-node') {
                    options { retry(3) }
                    steps {
                        dir('data-node') {
                            git branch: "${params.DATA_NODE_BRANCH}", credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/data-node.git'
                        }
                    }
                }
                stage('protos') {
                    options { retry(3) }
                    steps {
                        dir('protos') {
                            git branch: "${params.PROTOS_BRANCH}", credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/protos.git'
                        }
                    }
                }
                stage('devops-infra') {
                    options { retry(3) }
                    steps {
                        dir('devops-infra') {
                            git branch: "${params.DEVOPS_INFRA_BRANCH}", credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/devops-infra.git'
                        }
                    }
                }
            }
        }

        stage('Linters') {
            parallel {
                stage('[FIXME] Python') {
                    options { retry(3) }
                    steps {
                        echo "TODO: enable linter and fix all the issues"
                        // dir('system-tests') {
                        //     sh "git ls-files '*.py'"
                        //     sh "git ls-files '*.py' | xargs flake8"
                        //     sh "git ls-files '*.py' | xargs black -l 79 --check --diff"
                        // }
                    }
                }
                stage('[FIXME] shellcheck') {
                    options { retry(3) }
                    steps {
                        echo "TODO: enable linter and fix all the issues"
                        // dir('system-tests') {
                        //     sh "git ls-files '*.sh'"
                        //     sh "git ls-files '*.sh' | xargs shellcheck"
                        // }
                    }
                }
                stage('yamllint') {
                    options { retry(3) }
                    steps {
                        dir('system-tests') {
                            sh "git ls-files '*.yml' '*.yaml'"
                            sh "git ls-files '*.yml' '*.yaml' | xargs yamllint -s -d '{extends: default, rules: {line-length: {max: 160}}}'"
                        }
                    }
                }
                stage('json format') {
                    options { retry(3) }
                    steps {
                        dir('system-tests') {
                            sh "git ls-files '*.json'"
                            sh "for f in \$(git ls-files '*.json'); do echo \"check \$f\"; jq empty \"\$f\"; done"
                        }
                    }
                }
                stage('markdown spellcheck') {
                    options { retry(3) }
                    steps {
                        dir('system-tests') {
                            sh 'mdspell --en-gb --ignore-acronyms --ignore-numbers --no-suggestions --report "**/*.md"'
                        }
                    }
                }
            }
        }

        stage('Check') {
            steps {
                dir('system-tests/scripts') {
                    sh label: 'Check setup', script: '''
                        make check
                    '''
                }
            }
        }

        stage('Determine tests to run') {
            steps {
                dir('system-tests') {
                    script {
                        if ( ! params.SYSTEM_TESTS_TEST_DIRECTORY.isEmpty() ) {
                            // Pipeline input Parameter set by user
                            env.TEST_DIRECTORY = params.SYSTEM_TESTS_TEST_DIRECTORY
                        } else if ( env.CHANGE_TARGET ) {
                            // if on PR branch
                            sh label: 'List modified files', script: '''
                                git diff --name-only origin/${CHANGE_TARGET}... --
                            '''
                            env.TEST_DIRECTORY = sh (returnStdout: true, script: "git diff --name-only origin/${CHANGE_TARGET}... -- | grep '_test\\.py\$' | xargs echo").trim()
                        } else {
                            // everything else: e.g. merge to develop
                            env.TEST_DIRECTORY = "CoreTesting"
                        }
                    }
                    echo "TEST_DIRECTORY=${TEST_DIRECTORY}"
                }
            }
        }

        stage('Docker Pull') {
            // Pull common docker images used by dockerised vega
            when { expression { ! env.TEST_DIRECTORY.isEmpty() } }
            options { retry(3) }
            steps {
                dir('system-tests/scripts') {
                    withDockerRegistry([credentialsId: 'github-vega-ci-bot-artifacts', url: "https://docker.pkg.github.com"]) {
                        sh 'make prepare-docker-pull'
                    }
                }
            }
        }

        stage('Get Vega Core & Data-Node') {
            when { expression { ! env.TEST_DIRECTORY.isEmpty() } }
            parallel {
                stage('Docker Pull Vega Core') {
                    // Speed up execution by pulling already built image
                    when { expression { params.VEGA_CORE_BRANCH == 'develop'} }
                    environment {
                        DOCKER_IMAGE_VEGA_CORE_DEVELOP = "docker.pkg.github.com/vegaprotocol/vega/vega:develop"
                    }
                    options { retry(3) }
                    steps {
                        withDockerRegistry([credentialsId: 'github-vega-ci-bot-artifacts', url: "https://docker.pkg.github.com"]) {
                            sh label: 'Pull latest develop image', script: '''
                                docker pull "${DOCKER_IMAGE_VEGA_CORE_DEVELOP}"
                            '''
                        }
                        sh label: 'Tag latest develop to be used by system-tests', script: '''
                            docker image tag "${DOCKER_IMAGE_VEGA_CORE_DEVELOP}" "${DOCKER_IMAGE_VEGA_CORE_LOCAL}"
                        '''
                    }
                }
                stage('Build Vega Core') {
                    // There is unlikely a docker image for this branch, so we need to compile and build it
                    when { expression { params.VEGA_CORE_BRANCH != 'develop'} }
                    options { retry(3) }
                    steps {
                        dir('system-tests/scripts') {
                            sh label: 'Build vega core app', script: '''
                                make build-vega-core
                            '''
                            sh label: 'Build vega core container', script: '''
                                make build-vega-core-docker-image
                            '''
                        }
                    }
                }
                stage('Docker Pull Data-Node') {
                    // Speed up execution by pulling already built image
                    when { expression { params.DATA_NODE_BRANCH == 'develop'} }
                    environment {
                        DOCKER_IMAGE_DATA_NODE_DEVELOP = "docker.pkg.github.com/vegaprotocol/data-node/data-node:develop"
                    }
                    options { retry(3) }
                    steps {
                        withDockerRegistry([credentialsId: 'github-vega-ci-bot-artifacts', url: "https://docker.pkg.github.com"]) {
                            sh label: 'Pull latest develop image', script: '''
                                docker pull "${DOCKER_IMAGE_DATA_NODE_DEVELOP}"
                            '''
                        }
                        sh label: 'Tag latest develop to be used by system-tests', script: '''
                            docker image tag "${DOCKER_IMAGE_DATA_NODE_DEVELOP}" "${DOCKER_IMAGE_DATA_NODE_LOCAL}"
                        '''
                    }
                }
                stage('Build Data-Node') {
                    // There is unlikely a docker image for this branch, so we need to compile and build it
                    when { expression { params.DATA_NODE_BRANCH != 'develop'} }
                    options { retry(3) }
                    steps {
                        dir('system-tests/scripts') {
                            sh label: 'Build data-node app', script: '''
                                make build-data-node
                            '''
                            sh label: 'Build data-node container', script: '''
                                make build-data-node-docker-image
                            '''
                        }
                    }
                }
            }
        }

        stage('Prepare Tests') {
            when { expression { ! env.TEST_DIRECTORY.isEmpty() } }
            options { retry(3) }
            steps {
                dir('system-tests/scripts') {
                    sh label: 'build test container', script: '''
                        make prepare-test-docker-image
                    '''
                    sh label: 'make proto', script: '''
                        make build-test-proto
                    '''
                }
            }
        }

        stage('Start Dockerised Vega') {
            when { expression { ! env.TEST_DIRECTORY.isEmpty() } }
            options {
                retry(2)
                timeout(time: 10, unit: 'MINUTES')
            }
            steps {
                dir('system-tests/scripts') {
                    sh label: 'make sure dockerised-vega is not running', script: '''
                        make stop-dockerised-vega
                    '''
                    withDockerRegistry([credentialsId: 'github-vega-ci-bot-artifacts', url: "https://docker.pkg.github.com"]) {
                        sh label: 'start dockerised-vega', script: '''
                            make start-dockerised-vega
                        '''
                    }
                }
            }
        }

        stage('Run System Tests') {
            when { expression { ! env.TEST_DIRECTORY.isEmpty() } }
            steps {
                dir('system-tests/scripts') {
                    sh label: 'run system-tests', script: '''
                        make run-tests || touch ../build/test-reports/system-test-results.xml
                    '''
                }
                junit checksName: 'System Tests', testResults: 'system-tests/build/test-reports/system-test-results.xml'
            }
        }

    }
    post {
        success {
            retry(3) {
                slackSend(channel: "#qa-notify", color: "good", message: ":white_check_mark: ${SLACK_MESSAGE} (${currentBuild.durationString.minus(' and counting')})")
            }
        }
        unsuccessful {
            retry(3) {
                slackSend(channel: "#qa-notify", color: "danger", message: ":red_circle: ${SLACK_MESSAGE} (${currentBuild.durationString.minus(' and counting')})")
            }
        }
        always  {
            retry(3) {
                dir('system-tests/scripts') {
                    sh label: 'stop dockerised-vega', script: '''
                        make stop-dockerised-vega
                    '''
                }
                sh label: 'Clean docker images', script: '''#!/bin/bash -e
                    [ -z "$(docker images -q "${DOCKER_IMAGE_VEGA_CORE_LOCAL}")" ] || docker rmi "${DOCKER_IMAGE_VEGA_CORE_LOCAL}"
                    [ -z "$(docker images -q "${DOCKER_IMAGE_DATA_NODE_LOCAL}")" ] || docker rmi "${DOCKER_IMAGE_DATA_NODE_LOCAL}"
                '''
            }
        }
    }
}
