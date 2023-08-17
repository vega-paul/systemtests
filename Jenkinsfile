/* groovylint-disable CompileStatic, DuplicateMapLiteral, DuplicateStringLiteral, GStringExpressionWithinString, LineLength, NestedBlockDepth, NoDef, SpaceInsideParentheses, UnnecessaryGetter, VariableName, VariableTypeRequired */
@Library('vega-shared-library') _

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
        disableConcurrentBuilds(abortPrevious: true)
    }
    parameters {
        string( name: 'VEGA_BRANCH', defaultValue: '',
                description: '''Git branch, tag or hash of the vegaprotocol/vega repository.
                    e.g. "develop", "v0.44.0 or commit hash. Default empty: use latests published version.''')
        string( name: 'VEGACAPSULE_BRANCH', defaultValue: '',
                description: '''Git branch, tag or hash of the vegaprotocol/vegacapsule repository.
                    e.g. "main", "v0.1.0" or commit hash. Default empty: use the default version.''')
        string(name: 'VEGATOOLS_BRANCH', defaultValue: 'develop', description: 'Git branch name of the vegaprotocol/vegatools repository')
        string(name: 'DEVOPS_INFRA_BRANCH', defaultValue: 'master', description: 'Git branch name of the vegaprotocol/devops-infra repository')
        string(name: 'DEVOPSSCRIPTS_BRANCH', defaultValue: 'main', description: 'Git branch name of the vegaprotocol/devopsscripts repository')
        string(name: 'JENKINS_SHARED_LIB_BRANCH', defaultValue: 'main', description: 'Git branch name of the vegaprotocol/jenkins-shared-library repository')
        string(name: 'NODE_LABEL', defaultValue: '', description: 'NODE_LABEL for the system-tests run. Empty for default NODE_LABEL')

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
                            systemTestsCapsule systemTests: commitHash,
                                vegaVersion: params.VEGA_BRANCH,
                                vegacapsule: params.VEGACAPSULE_BRANCH,
                                vegatools: params.VEGATOOLS_BRANCH,
                                devopsInfra: params.DEVOPS_INFRA_BRANCH,
                                devopsScripts: params.DEVOPSSCRIPTS_BRANCH,
                                jenkinsSharedLib: params.JENKINS_SHARED_LIB_BRANCH,
                                nodeLabel: params.NODE_LABEL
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
