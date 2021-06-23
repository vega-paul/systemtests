pipeline {
    agent any

    environment {
        // reuse these directories between builds
        GOPATH                  = "${HOME}/persistent/dockerised-system-tests/go"
        DOCKER_GOCACHE          = "${GOPATH}/cache"
        GITHUB_TOKEN_STATUS     = credentials('github-token-status-update')
    }

    stages {

        stage('GitHub: Set PR status to pending') {
            when {
                expression { params.GITHUB_PR_STATUS_HREF }
            }
            steps {
                retry(3) {
                    sh label: 'GitHub: Set PR status to pending', script: '''
                    curl "${GITHUB_PR_STATUS_HREF}" \
                        -H "Content-Type: application/json" \
                        -H "Authorization: token ${GITHUB_TOKEN_STATUS}" \
                        -X POST \
                        -d "{\\"state\\": \\"pending\\",\\"context\\": \\"jenkins/system-tests\\", \\"description\\": \\"bvt system-tests\\", \\"target_url\\": \\"${BUILD_URL}/console\\"}"
                    '''
                }
            }
        }

        stage('Check out and prepare code') {
            steps {
                retry(3) {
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
                    dir('system-tests/scripts') {
                        sh label: 'Check setup', script: '''
                            make check
                        '''
                    }
                }
            }
        }

        stage('Pull docker container images') {
            steps {
                retry(3) {
                    withCredentials([usernamePassword(credentialsId: 'vega-ci-bot-token-jenkins', usernameVariable: 'USERNAME', passwordVariable: 'PASSWORD')]) {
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
            }
            post {
                always  {
                    retry(3) {
                        script {
                            sh label: 'Log out from the Docker registry', script: '''
                                docker logout docker.pkg.github.com
                            '''

                        }
                    }
                }
            }
        }

        stage('Prepare Go directories') {
            steps {
                retry(3) {
                    dir('system-tests/scripts') {
                        sh label: 'Create Go directories', script: '''
                            make prepare-go-dirs
                        '''
                    }
                }
            }
        }

        stage('Build core app') {
            steps {
                retry(3) {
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
        }

        stage('Prepare tests') {
            steps {
                retry(3) {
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
            retry(3) {
                script {
                    dir('system-tests/scripts') {
                        sh label: 'stop dockerised-vega', script: '''
                            make stop-dockerised-vega
                        '''
                    }
                }
            }
            junit 'system-tests/build/test-reports/*.xml'
        }
        success {
            retry(3) {
                script {
                    if (params.GITHUB_PR_STATUS_HREF) {
                        sh label: 'GitHub: Set PR status to SUCCESS', script: '''
                        curl "${GITHUB_PR_STATUS_HREF}" \
                            -H "Content-Type: application/json" \
                            -H "Authorization: token ${GITHUB_TOKEN_STATUS}" \
                            -X POST \
                            -d "{\\"state\\": \\"success\\",\\"context\\": \\"jenkins/system-tests\\", \\"description\\": \\"bvt system-tests\\", \\"target_url\\": \\"${BUILD_URL}\\"}"
                        '''
                    }
                }
            }
        }
        failure {
            retry(3) {
                script {
                    if (params.GITHUB_PR_STATUS_HREF) {
                        sh label: 'GitHub: Set PR status to FAILED', script: '''
                        curl "${GITHUB_PR_STATUS_HREF}" \
                            -H "Content-Type: application/json" \
                            -H "Authorization: token ${GITHUB_TOKEN_STATUS}" \
                            -X POST \
                            -d "{\\"state\\": \\"failure\\",\\"context\\": \\"jenkins/system-tests\\", \\"description\\": \\"bvt system-tests\\", \\"target_url\\": \\"${BUILD_URL}/console\\"}"
                        '''
                    }
                }
            }
        }
    }
}
