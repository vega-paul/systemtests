pipeline {
    agent any

    environment {
        GO_QUANT_MODULE_VERSION = "v0.2.0"
        // reuse these directories between builds
        GOPATH                  = "${HOME}/persistent/dockerised-system-tests/go"
        DOCKER_GOCACHE          = "${GOPATH}/cache"
    }

    stages {

        stage('Check out and prepare code') {
            steps {
                cleanWs()
                dir('devops-infra') {
                    git branch: 'master', credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/devops-infra.git'
                }
                dir('vega') {
                    git branch: "${VEGA_CORE_BRANCH}", credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/vega.git'
                }
                dir('system-tests') {
                    git branch: "${SYSTEM_TESTS_BRANCH}", credentialsId: 'vega-ci-bot', url: 'git@github.com:vegaprotocol/system-tests.git'
                }
                dir('quant') {
                    checkout([
                        $class: 'GitSCM',
                        branches: [[name: "refs/tags/${GO_QUANT_MODULE_VERSION}"]],
                        userRemoteConfigs: [[
                            credentialsId: 'vega-ci-bot',
                            url: 'git@github.com:vegaprotocol/quant.git'
                        ]],
                        depth: 1
                    ])
                }
                dir('system-tests/scripts') {
                    sh label: 'Check setup', script: '''
                        make check
                    '''
                }
            }
        }

        stage('Pull docker container images') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'github-pull-packages', usernameVariable: 'USERNAME', passwordVariable: 'PASSWORD')]) {
                    sh label: 'Log in to a Docker registry', script: '''
                        echo ${PASSWORD} | docker login -u ${USERNAME} --password-stdin docker.pkg.github.com
                    '''
                    dir('system-tests/scripts') {
                        sh label: 'Pull cipipeline', script: '''
                            make prepare-docker-pull
                        '''
                    }
                }
            }
            post {
                always  { 
                    script {
                        sh label: 'Log out from the Docker registry', script: '''
                            docker logout docker.pkg.github.com
                        '''

                    }
                }
            }
        }

        stage('Prepare Go directories') {
            steps {
                dir('system-tests/scripts') {
                    sh label: 'Create Go directories', script: '''
                        make prepare-go-dirs
                    '''
                }
                sh label: 'Move quant dependency into Go location', script: '''
                    mkdir -p "${GOPATH}/pkg/mod/code.vegaprotocol.io/quant@${GO_QUANT_MODULE_VERSION}"
                    rsync -avc --delete --exclude ".git" ./quant/ /var/lib/jenkins/persistent/dockerised-system-tests/go/pkg/mod/code.vegaprotocol.io/quant${GO_QUANT_MODULE_VERSION}/
                '''
            }
        }

        stage('Build core app') {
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

        stage('Prepare tests') {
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

        stage('Start dockerised-vega') {
            steps {
                dir('system-tests/scripts') {
                    sh label: 'start dockerised-vega', script: '''
                        make start-dockerised-vega
                    '''
                }
            }
        }

        stage('Run tests') {
            steps {
                dir('system-tests/scripts') {
                    sh label: 'run system-tests', script: '''
                        make run-tests
                    '''
                }
            }
        }
    }
    post {
        always  {
            script {
                dir('system-tests/scripts') {
                    sh label: 'stop dockerised-vega', script: '''
                        make stop-dockerised-vega
                    '''
                }
            }
            junit 'system-tests/build/test-reports/*.xml'
        }
    }
}
