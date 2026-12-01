import * as cdk from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lambda_event_sources from 'aws-cdk-lib/aws-lambda-event-sources';
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';
import * as tasks from 'aws-cdk-lib/aws-stepfunctions-tasks';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as cloudwatch_actions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subscriptions from 'aws-cdk-lib/aws-sns-subscriptions';
import * as events from 'aws-cdk-lib/aws-events';
import * as events_targets from 'aws-cdk-lib/aws-events-targets';
import { Construct } from 'constructs';
import * as path from 'path';

interface ProcessingStackProps extends cdk.StackProps {
  envName: string;
  sharedLayer: lambda.ILayerVersion;
  uploadsBucket: s3.Bucket;
  processedBucket: s3.Bucket;
  invoicesTable: dynamodb.Table;
  jobsTable: dynamodb.Table;
  processingQueue: sqs.Queue;
  processingDlq: sqs.Queue;
}

export class ProcessingStack extends cdk.Stack {
  public readonly stateMachine: sfn.StateMachine;
  public readonly processingQueue: sqs.Queue;

  constructor(
    scope: Construct,
    id: string,
    props: ProcessingStackProps
  ) {
    super(scope, id, props);

    const {
      envName,
      sharedLayer,
      uploadsBucket,
      processedBucket,
      invoicesTable,
      jobsTable,
      processingQueue,
      processingDlq,
    } = props;

    const lambdaRoot = path.join(
      __dirname,
      '../../backend/lambdas'
    );

    // ================================================================
    // SHARED ENVIRONMENT VARIABLES
    // ================================================================

    const sharedEnv = {
      INVOICES_TABLE:
        invoicesTable.tableName,

      JOBS_TABLE:
        jobsTable.tableName,

      UPLOADS_BUCKET:
        uploadsBucket.bucketName,

      PROCESSED_BUCKET:
        processedBucket.bucketName,

      BEDROCK_MODEL_ID:
        'us.amazon.nova-micro-v1:0',

      EVENTBRIDGE_BUS_NAME:
        'default',
    };

    // ================================================================
    // CLOUDWATCH LOG GROUP HELPER
    // ================================================================

    const logGroup = (name: string) =>
      new logs.LogGroup(
        this,
        `${name}Logs`,
        {
          logGroupName:
            `/aws/lambda/${name}-${envName}`,

          retention:
            logs.RetentionDays.TWO_WEEKS,

          removalPolicy:
            cdk.RemovalPolicy.DESTROY,
        }
      );

    // ================================================================
    // PROCESSING QUEUE
    // ================================================================

    this.processingQueue =
      processingQueue;

    // ================================================================
    // OCR LAMBDA
    // ================================================================

    // Default to Nova for dev; select textract explicitly for legacy deployments.
    const ocrProvider = this.node.tryGetContext('ocrProvider') ?? (envName === 'dev' ? 'bedrock_nova' : 'textract');
    if (!['bedrock_nova', 'textract'].includes(ocrProvider)) {
      throw new Error('Unsupported OCR provider');
    }
    if (ocrProvider === 'bedrock_nova' && this.node.tryGetContext('asyncOcrPilot') === 'true') {
      throw new Error('Async Textract pilot cannot be combined with Nova extraction');
    }
    if (ocrProvider === 'bedrock_nova' && this.region !== 'us-east-1') {
      throw new Error('Nova OCR permissions reviewed for us-east-1 only');
    }

    const ocrLambda =
      new lambda.Function(
        this,
        'OcrFunction',
        {
          functionName:
            `invoice-ocr-${envName}`,

          runtime:
            lambda.Runtime.PYTHON_3_12,

          architecture:
            lambda.Architecture.ARM_64,

          code:
            lambda.Code.fromAsset(
              path.join(
                lambdaRoot,
                'ocr'
              )
            ),

          handler:
            'handler.handler',

          environment:
            {
              ...sharedEnv,
              OCR_PROVIDER: ocrProvider,
            },

          timeout:
            cdk.Duration.seconds(60),

          memorySize:
            512,

          tracing:
            lambda.Tracing.ACTIVE,

          logGroup:
            logGroup(
              'invoice-ocr'
            ),

          layers:
            [sharedLayer],
        }
      );

    // S3 read permission
    uploadsBucket.grantRead(
      ocrLambda
    );

    // Grant only the selected extraction provider, with the US profile and
    // documented destination foundation models scoped to us-east-1 routing.
    if (ocrProvider === 'bedrock_nova') {
      ocrLambda.addToRolePolicy(new iam.PolicyStatement({
        actions: ['bedrock:InvokeModel'],
        resources: [
          `arn:${this.partition}:bedrock:${this.region}:${this.account}:inference-profile/us.amazon.nova-2-lite-v1:0`,
          ...['us-east-1', 'us-east-2', 'us-west-2'].map(region => `arn:${this.partition}:bedrock:${region}::foundation-model/amazon.nova-2-lite-v1:0`),
        ],
      }));
    } else {
      ocrLambda.addToRolePolicy(new iam.PolicyStatement({
        actions: ['textract:AnalyzeExpense'],
        resources: ['*'],
      }));
    }

    // Jobs table permissions
    jobsTable.grantReadWriteData(
      ocrLambda
    );

    // ================================================================
    // AI ANALYSIS LAMBDA
    // ================================================================

    const aiLambda =
      new lambda.Function(
        this,
        'AIAnalysisFunction',
        {
          functionName:
            `invoice-ai-analysis-${envName}`,

          runtime:
            lambda.Runtime.PYTHON_3_12,

          architecture:
            lambda.Architecture.ARM_64,

          code:
            lambda.Code.fromAsset(
              path.join(
                lambdaRoot,
                'ai_analysis'
              )
            ),

          handler:
            'handler.handler',

          environment:
            {
              ...sharedEnv,
            },

          timeout:
            cdk.Duration.seconds(60),

          memorySize:
            512,

          tracing:
            lambda.Tracing.ACTIVE,

          logGroup:
            logGroup(
              'invoice-ai-analysis'
            ),

          layers:
            [sharedLayer],
        }
      );

    // Bedrock permission
    aiLambda.addToRolePolicy(
      new iam.PolicyStatement({
        actions: [
          'bedrock:InvokeModel',
        ],

        resources: [
          `arn:${this.partition}:bedrock:${this.region}:${this.account}:inference-profile/us.amazon.nova-micro-v1:0`,
          ...['us-east-1', 'us-east-2', 'us-west-2'].map(region => `arn:${this.partition}:bedrock:${region}::foundation-model/amazon.nova-micro-v1:0`),
        ],
      })
    );

    // Jobs table permissions
    jobsTable.grantReadWriteData(
      aiLambda
    );

    // ================================================================
    // RISK SCORING LAMBDA
    // ================================================================

    const riskLambda =
      new lambda.Function(
        this,
        'RiskScoringFunction',
        {
          functionName:
            `invoice-risk-scoring-${envName}`,

          runtime:
            lambda.Runtime.PYTHON_3_12,

          architecture:
            lambda.Architecture.ARM_64,

          code:
            lambda.Code.fromAsset(
              path.join(
                lambdaRoot,
                'risk_scoring'
              )
            ),

          handler:
            'handler.handler',

          environment:
            {
              ...sharedEnv,
            },

          timeout:
            cdk.Duration.seconds(30),

          memorySize:
            256,

          tracing:
            lambda.Tracing.ACTIVE,

          logGroup:
            logGroup(
              'invoice-risk-scoring'
            ),

          layers:
            [sharedLayer],
        }
      );

    jobsTable.grantReadWriteData(
      riskLambda
    );

    // ================================================================
    // STORE RESULTS LAMBDA
    // ================================================================

    const storeLambda =
      new lambda.Function(
        this,
        'StoreResultsFunction',
        {
          functionName:
            `invoice-store-results-${envName}`,

          runtime:
            lambda.Runtime.PYTHON_3_12,

          architecture:
            lambda.Architecture.ARM_64,

          code:
            lambda.Code.fromAsset(
              path.join(
                lambdaRoot,
                'store_results'
              )
            ),

          handler:
            'handler.handler',

          environment:
            {
              ...sharedEnv,
            },

          timeout:
            cdk.Duration.seconds(30),

          memorySize:
            256,

          tracing:
            lambda.Tracing.ACTIVE,

          logGroup:
            logGroup(
              'invoice-store-results'
            ),

          layers:
            [sharedLayer],
        }
      );

    // DynamoDB permissions
    invoicesTable.grantReadWriteData(
      storeLambda
    );

    jobsTable.grantReadWriteData(
      storeLambda
    );

    // Processed bucket permission
    processedBucket.grantWrite(
      storeLambda
    );

    // EventBridge permission
    storeLambda.addToRolePolicy(
      new iam.PolicyStatement({
        actions: [
          'events:PutEvents',
        ],

        resources: ['*'],
      })
    );

    // ================================================================
    // STEP FUNCTIONS TASKS
    // ================================================================

    const ocrTask =
      new tasks.LambdaInvoke(
        this,
        'OCRTask',
        {
          lambdaFunction:
            ocrLambda,

          outputPath:
            '$.Payload',

          retryOnServiceExceptions:
            false,
        }
      );

    // Disabled unless explicitly selected at synthesis. Keep the default path unchanged.
    const asyncPilot = this.node.tryGetContext('asyncOcrPilot') === 'true';
    let asyncStart: tasks.LambdaInvoke | undefined;
    let asyncStatus: tasks.LambdaInvoke | undefined;
    let asyncCollect: tasks.LambdaInvoke | undefined;
    let completionDlq: sqs.Queue | undefined;
    if (asyncPilot) {
      const topic = new sns.Topic(this, 'TextractCompletionTopic', {
        topicName: `AmazonTextract-invoice-${envName}`,
      });
      const publishRole = new iam.Role(this, 'TextractPublishRole', {
        assumedBy: new iam.ServicePrincipal('textract.amazonaws.com', {
          conditions: {
            StringEquals: { 'aws:SourceAccount': this.account },
            ArnLike: { 'aws:SourceArn': `arn:${this.partition}:textract:${this.region}:${this.account}:*` },
          },
        }),
      });
      topic.grantPublish(publishRole);
      topic.addToResourcePolicy(new iam.PolicyStatement({
        effect: iam.Effect.DENY, principals: [new iam.AnyPrincipal()],
        actions: ['sns:Publish'], resources: [topic.topicArn],
        conditions: { ArnNotEquals: { 'aws:PrincipalArn': publishRole.roleArn } },
      }));
      completionDlq = new sqs.Queue(this, 'TextractCompletionDlq', {
        encryption: sqs.QueueEncryption.SQS_MANAGED,
        retentionPeriod: cdk.Duration.days(14), enforceSSL: true,
      });
      const queue = new sqs.Queue(this, 'TextractCompletionQueue', {
        encryption: sqs.QueueEncryption.SQS_MANAGED, enforceSSL: true,
        visibilityTimeout: cdk.Duration.seconds(180),
        retentionPeriod: cdk.Duration.days(4),
        deadLetterQueue: { queue: completionDlq, maxReceiveCount: 8 },
      });
      topic.addSubscription(new subscriptions.SqsSubscription(queue, { rawMessageDelivery: false }));
      queue.addToResourcePolicy(new iam.PolicyStatement({
        effect: iam.Effect.DENY, principals: [new iam.AnyPrincipal()],
        actions: ['sqs:SendMessage'], resources: [queue.queueArn],
        conditions: { ArnNotEquals: { 'aws:SourceArn': topic.topicArn } },
      }));
      const makeAsyncFunction = (id: string, suffix: string, handler: string, seconds: number, memory: number) =>
        new lambda.Function(this, id, {
          functionName: `invoice-ocr-${suffix}-${envName}`,
          runtime: lambda.Runtime.PYTHON_3_12, architecture: lambda.Architecture.ARM_64,
          code: lambda.Code.fromAsset(path.join(lambdaRoot, 'ocr')),
          handler: `async_handler.${handler}`, layers: [sharedLayer],
          environment: { ...sharedEnv, TEXTRACT_TOPIC_ARN: topic.topicArn, TEXTRACT_ROLE_ARN: publishRole.roleArn },
          timeout: cdk.Duration.seconds(seconds), memorySize: memory,
          logGroup: logGroup(`invoice-ocr-${suffix}`),
        });
      const start = makeAsyncFunction('AsyncOcrStart', 'start', 'start', 60, 256);
      const status = makeAsyncFunction('AsyncOcrStatus', 'status', 'status', 30, 256);
      const collect = makeAsyncFunction('AsyncOcrCollect', 'collect', 'collect', 120, 512);
      const completion = makeAsyncFunction('AsyncOcrCompletion', 'completion', 'completion', 30, 256);
      for (const fn of [start, completion]) {
        fn.addToRolePolicy(new iam.PolicyStatement({
          actions: ['dynamodb:GetItem', 'dynamodb:UpdateItem'], resources: [jobsTable.tableArn],
        }));
      }
      for (const fn of [status, collect]) {
        fn.addToRolePolicy(new iam.PolicyStatement({ actions: ['dynamodb:GetItem'], resources: [jobsTable.tableArn] }));
      }
      start.addToRolePolicy(new iam.PolicyStatement({ actions: ['textract:StartExpenseAnalysis'], resources: ['*'] }));
      start.addToRolePolicy(new iam.PolicyStatement({
        actions: ['iam:PassRole'], resources: [publishRole.roleArn],
        conditions: { StringEquals: { 'iam:PassedToService': 'textract.amazonaws.com' } },
      }));
      start.addToRolePolicy(new iam.PolicyStatement({
        actions: ['s3:GetObject', 's3:GetObjectVersion'], resources: [uploadsBucket.arnForObjects('invoices/*')],
      }));
      collect.addToRolePolicy(new iam.PolicyStatement({ actions: ['textract:GetExpenseAnalysis'], resources: ['*'] }));
      completion.addEventSource(new lambda_event_sources.SqsEventSource(queue, {
        batchSize: 1, reportBatchItemFailures: true,
      }));
      asyncStart = new tasks.LambdaInvoke(this, 'AsyncOCRStartTask', {
        lambdaFunction: start, outputPath: '$.Payload', retryOnServiceExceptions: false,
      });
      asyncStatus = new tasks.LambdaInvoke(this, 'AsyncOCRStatusTask', {
        lambdaFunction: status, resultSelector: { state: sfn.JsonPath.stringAt('$.Payload.state') },
        resultPath: '$.ocr_completion', retryOnServiceExceptions: false,
      });
      asyncCollect = new tasks.LambdaInvoke(this, 'AsyncOCRCollectTask', {
        lambdaFunction: collect, outputPath: '$.Payload', retryOnServiceExceptions: false,
      });
    }

    const aiTask =
      new tasks.LambdaInvoke(
        this,
        'AIAnalysisTask',
        {
          lambdaFunction:
            aiLambda,

          outputPath:
            '$.Payload',

          retryOnServiceExceptions:
            false,
        }
      );

    const riskTask =
      new tasks.LambdaInvoke(
        this,
        'RiskScoringTask',
        {
          lambdaFunction:
            riskLambda,

          retryOnServiceExceptions: false,

          outputPath:
            '$.Payload',
        }
      );

    const storeTask =
      new tasks.LambdaInvoke(
        this,
        'StoreResultsTask',
        {
          lambdaFunction:
            storeLambda,

          retryOnServiceExceptions: false,

          outputPath:
            '$.Payload',
        }
      );

    // ================================================================
    // STEP FUNCTIONS FAILURE HANDLER
    // ================================================================

    const handleFailure =
      new tasks.DynamoUpdateItem(
        this,
        'HandleFailure',
        {
          table:
            jobsTable,

          key: {
            job_id:
              tasks.DynamoAttributeValue.fromString(
                sfn.JsonPath.stringAt(
                  '$.job_id'
                )
              ),
          },

          updateExpression:
            'SET #s = :failed, #stage = :stage, updated_at = :now, error_message = :error REMOVE workflow_input',

          conditionExpression:
            'attribute_exists(job_id) AND #tenant = :tenant AND execution_id = :execution AND #s = :active',

          expressionAttributeNames: {
            '#s': 'status',
            '#tenant': 'tenant_id',
            '#stage': 'stage',
          },

          expressionAttributeValues: {
            ':execution': tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt('$.execution_id')),
            ':active': tasks.DynamoAttributeValue.fromString('PROCESSING'),
            ':error': tasks.DynamoAttributeValue.fromString('Invoice processing failed. Please upload again or contact support.'),
            ':stage': tasks.DynamoAttributeValue.fromString('WORKFLOW_FAILED'),
            ':failed':
              tasks.DynamoAttributeValue.fromString(
                'FAILED'
              ),

            ':now':
              tasks.DynamoAttributeValue.fromString(
                sfn.JsonPath.stringAt(
                  '$$.State.EnteredTime'
                )
              ),

            ':tenant':
              tasks.DynamoAttributeValue.fromString(
                sfn.JsonPath.stringAt(
                  '$.tenant_id'
                )
              ),
          },
        }
      );

    // ================================================================
    // RETRIES
    // ================================================================

    const pipelineFailed = new sfn.Fail(this, 'PipelineFailed');
    handleFailure.next(pipelineFailed);
    // If the job already completed or the failure update itself fails, keep the
    // workflow failed; scheduled reconciliation checks the durable job state.
    handleFailure.addCatch(pipelineFailed, { resultPath: sfn.JsonPath.DISCARD });

    const pipelineTasks = [ocrTask, aiTask, riskTask, storeTask];
    if (asyncStart && asyncStatus && asyncCollect) pipelineTasks.push(asyncStart, asyncStatus, asyncCollect);
    for (const task of pipelineTasks) {
      task.addRetry({
        // Synchronous Textract and Bedrock inference are not idempotent.
        // Replay only explicit provider throttling or a rejected Lambda invocation.
        errors: task === ocrTask
          ? ['OCRThrottled', 'Lambda.TooManyRequestsException']
          : task === aiTask
            ? ['AIThrottled', 'Lambda.TooManyRequestsException']
            : ['Lambda.ServiceException', 'Lambda.AWSLambdaException',
               'Lambda.SdkClientException', 'Lambda.TooManyRequestsException'],
        maxAttempts: 2,
        interval: cdk.Duration.seconds(2),
        backoffRate: 2,
      });
      task.addCatch(handleFailure, { resultPath: sfn.JsonPath.DISCARD });
    }

    // ================================================================
    // STATE MACHINE DEFINITION
    // ================================================================

    ocrTask.next(aiTask);
    aiTask.next(riskTask).next(storeTask);
    let definition: sfn.IChainable = ocrTask;
    if (asyncStart && asyncStatus && asyncCollect) {
      const wait = new sfn.Wait(this, 'WaitForTextractCompletion', {
        time: sfn.WaitTime.duration(cdk.Duration.seconds(20)),
      });
      const completed = new sfn.Choice(this, 'TextractCompletionState')
        .when(sfn.Condition.stringEquals('$.ocr_completion.state', 'SUCCEEDED'), asyncCollect)
        .when(sfn.Condition.stringEquals('$.ocr_completion.state', 'WAITING'), wait)
        .otherwise(handleFailure);
      asyncStart.next(asyncStatus).next(completed);
      wait.next(asyncStatus);
      asyncCollect.next(aiTask);
      definition = new sfn.Choice(this, 'SelectOcrMode')
        .when(sfn.Condition.stringMatches('$.s3_key', '*.pdf'), asyncStart)
        .otherwise(ocrTask);
    }

    // ================================================================
    // STEP FUNCTIONS LOG GROUP
    // ================================================================

    const sfnLogGroup =
      new logs.LogGroup(
        this,
        'SfnLogs',
        {
          logGroupName:
            `/aws/states/invoice-pipeline-${envName}`,

          retention:
            logs.RetentionDays.TWO_WEEKS,

          removalPolicy:
            cdk.RemovalPolicy.DESTROY,
        }
      );

    // ================================================================
    // STEP FUNCTIONS STATE MACHINE
    // ================================================================

    this.stateMachine =
      new sfn.StateMachine(
        this,
        'ProcessingPipeline',
        {
          stateMachineName:
            `invoice-processing-pipeline-${envName}`,

          definitionBody:
            sfn.DefinitionBody.fromChainable(
              definition
            ),

          stateMachineType:
            sfn.StateMachineType.STANDARD,

          timeout:
            cdk.Duration.minutes(asyncPilot ? 20 : 5),

          tracingEnabled:
            true,

          logs: {
            destination:
              sfnLogGroup,

            level:
              sfn.LogLevel.ERROR,

            includeExecutionData:
              false,
          },
        }
      );

    // ================================================================
    // SQS TRIGGER LAMBDA
    // ================================================================

    const sqsTriggerLambda =
      new lambda.Function(
        this,
        'SQSTriggerFunction',
        {
          functionName:
            `invoice-sqs-trigger-${envName}`,

          runtime:
            lambda.Runtime.PYTHON_3_12,

          architecture:
            lambda.Architecture.ARM_64,

          code:
            lambda.Code.fromAsset(
              path.join(
                lambdaRoot,
                'sqs_trigger'
              )
            ),

          handler:
            'handler.handler',

          environment: {
            ...sharedEnv,
            OCR_PROVIDER: ocrProvider,

            STATE_MACHINE_ARN:
              this.stateMachine
                .stateMachineArn,
          },

          timeout:
            cdk.Duration.seconds(30),

          memorySize:
            256,

          tracing:
            lambda.Tracing.ACTIVE,

          logGroup:
            logGroup(
              'invoice-sqs-trigger'
            ),

          layers:
            [sharedLayer],
        }
      );

    // Validate the stored object before starting the processing workflow.
    uploadsBucket.grantRead(sqsTriggerLambda);
    sqsTriggerLambda.addToRolePolicy(new iam.PolicyStatement({
      actions: ['s3:DeleteObjectVersion'],
      resources: [uploadsBucket.arnForObjects('invoices/*')],
    }));

    // Start Step Functions execution
    this.stateMachine.grantStartExecution(
      sqsTriggerLambda
    );

    // Jobs table permission
    jobsTable.grantReadWriteData(
      sqsTriggerLambda
    );

    // SQS event source
    sqsTriggerLambda.addEventSource(
      new lambda_event_sources.SqsEventSource(
        processingQueue,
        {
          batchSize: 1,

          reportBatchItemFailures:
            true,
        }
      )
    );

    // ================================================================
    // SCHEDULED JOB RECONCILIATION
    // ================================================================
    const reconcileLambda = new lambda.Function(this, 'JobReconcileFunction', {
      functionName: `invoice-job-reconcile-${envName}`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      code: lambda.Code.fromAsset(path.join(lambdaRoot, 'sqs_trigger')),
      handler: 'reconcile.handler',
      environment: {
        JOBS_TABLE: jobsTable.tableName,
        UPLOADS_BUCKET: uploadsBucket.bucketName,
        PROCESSED_BUCKET: processedBucket.bucketName,
        STATE_MACHINE_ARN: this.stateMachine.stateMachineArn,
      },
      layers: [sharedLayer],
      timeout: cdk.Duration.seconds(120),
      memorySize: 256,

      retryAttempts: 0,
      logGroup: logGroup('invoice-job-reconcile'),
    });
    reconcileLambda.addToRolePolicy(new iam.PolicyStatement({
      actions: ['dynamodb:GetItem', 'dynamodb:UpdateItem'],
      resources: [jobsTable.tableArn],
    }));
    reconcileLambda.addToRolePolicy(new iam.PolicyStatement({
      actions: ['dynamodb:Query'],
      resources: [`${jobsTable.tableArn}/index/job-status-updated-index`],
    }));
    reconcileLambda.addToRolePolicy(new iam.PolicyStatement({
      actions: ['states:DescribeExecution'],
      resources: [this.formatArn({
        service: 'states',
        resource: 'execution',
        resourceName: `invoice-processing-pipeline-${envName}:*`,
        arnFormat: cdk.ArnFormat.COLON_RESOURCE_NAME,
      })],
    }));
    for (const [bucket, prefix] of [
      [uploadsBucket, 'invoices/'],
      [processedBucket, 'processed-text/'],
    ] as const) {
      reconcileLambda.addToRolePolicy(new iam.PolicyStatement({
        actions: ['s3:ListBucketVersions'],
        resources: [bucket.bucketArn],
        conditions: { StringLike: { 's3:prefix': `${prefix}*` } },
      }));
      reconcileLambda.addToRolePolicy(new iam.PolicyStatement({
        actions: ['s3:DeleteObject', 's3:DeleteObjectVersion'],
        resources: [bucket.arnForObjects(`${prefix}*`)],
      }));
    }
    new events.Rule(this, 'JobReconcileSchedule', {
      schedule: events.Schedule.rate(cdk.Duration.minutes(5)),
      targets: [new events_targets.LambdaFunction(reconcileLambda)],
    });

    // ================================================================
    // EVENTBRIDGE + SNS HIGH-RISK ALERT
    // ================================================================

    const alertTopic =
      new sns.Topic(
        this,
        'HighRiskAlertTopic',
        {
          topicName:
            `invoice-high-risk-alerts-${envName}`,
        }
      );

    new events.Rule(
      this,
      'HighRiskRule',
      {
        ruleName:
          `invoice-high-risk-${envName}`,

        eventPattern: {
          source: [
            'invoice-platform',
          ],

          detailType: [
            'InvoiceProcessed',
          ],

          detail: {
            risk_level: [
              'HIGH',
            ],
          },
        },

        targets: [
          new events_targets.SnsTopic(
            alertTopic
          ),
        ],
      }
    );

    // ================================================================
    // DLQ CLOUDWATCH ALARM
    // ================================================================

    if (completionDlq) {
      const completionAlarm = new cloudwatch.Alarm(this, 'TextractCompletionDlqAlarm', {
        metric: completionDlq.metricApproximateNumberOfMessagesVisible(), threshold: 1,
        evaluationPeriods: 1, treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
      });
      completionAlarm.addAlarmAction(new cloudwatch_actions.SnsAction(alertTopic));
    }
    const reconcileAlarm = new cloudwatch.Alarm(this, 'JobReconcileAlarm', {
      metric: reconcileLambda.metricErrors({ period: cdk.Duration.minutes(5) }),
      threshold: 1,
      evaluationPeriods: 1,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    reconcileAlarm.addAlarmAction(new cloudwatch_actions.SnsAction(alertTopic));

    const dlqAlarm =
      new cloudwatch.Alarm(
        this,
        'DLQAlarm',
        {
          alarmName:
            `invoice-dlq-messages-${envName}`,

          alarmDescription:
            'Messages in DLQ ? invoice processing failed',

          metric:
            processingDlq.metricApproximateNumberOfMessagesVisible(),

          threshold: 1,

          evaluationPeriods: 1,

          comparisonOperator:
            cloudwatch.ComparisonOperator
              .GREATER_THAN_OR_EQUAL_TO_THRESHOLD,

          treatMissingData:
            cloudwatch.TreatMissingData
              .NOT_BREACHING,
        }
      );

    dlqAlarm.addAlarmAction(
      new cloudwatch_actions.SnsAction(
        alertTopic
      )
    );

    // ================================================================
    // CLOUDFORMATION OUTPUTS
    // ================================================================

    new cdk.CfnOutput(
      this,
      'StateMachineArn',
      {
        value:
          this.stateMachine
            .stateMachineArn,
      }
    );

    new cdk.CfnOutput(
      this,
      'AlertTopicArn',
      {
        value:
          alertTopic.topicArn,
      }
    );
  }
}
