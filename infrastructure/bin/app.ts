#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import * as fs from 'fs';
import * as path from 'path';
import { StorageStack } from '../lib/storage-stack';
import { AuthStack } from '../lib/auth-stack';
import { ProcessingStack } from '../lib/processing-stack';
import { ApiStack } from '../lib/api-stack';
import { FrontendStack } from '../lib/frontend-stack';
import { SharedLayerStack } from '../lib/shared-layer-stack';

const app = new cdk.App();

interface TargetEnvironment {
  profile: string;
  accountId: string;
  region: string;
  iamUser: string;
}

interface TargetEnvironmentManifest {
  schemaVersion: number;
  environments: Record<string, TargetEnvironment>;
}

const env = app.node.tryGetContext('env');
if (typeof env !== 'string' || env.length === 0) {
  throw new Error('Deployment environment is required. Use --context env=<approved-environment>.');
}

const manifestCandidates = [
  path.resolve(__dirname, '../../deployment/target-environments.json'),
  path.resolve(__dirname, '../../../deployment/target-environments.json'),
];
const manifestPath = manifestCandidates.find(candidate => fs.existsSync(candidate));
if (!manifestPath) {
  throw new Error('Target environment manifest was not found.');
}

const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8')) as TargetEnvironmentManifest;
if (manifest.schemaVersion !== 1 || !manifest.environments) {
  throw new Error('Target environment manifest has an unsupported schema.');
}

const target = manifest.environments[env];
if (!target) {
  throw new Error(`Unknown deployment environment '${env}'.`);
}
for (const field of ['profile', 'accountId', 'region', 'iamUser'] as const) {
  if (typeof target[field] !== 'string' || target[field].length === 0) {
    throw new Error(`Environment '${env}' is missing required field '${field}'.`);
  }
}

const awsEnv = {
  account: target.accountId,
  region: target.region,
};
const tags    = { Project: 'InvoiceIntelligence', Environment: env };

// ── Stack 1: Storage (S3 + DynamoDB) ────────────────────────────────────────
const storageStack = new StorageStack(app, `InvoiceStorage-${env}`, {
  env: awsEnv, envName: env, tags,
});

// ── Stack 2: Auth (Cognito) ──────────────────────────────────────────────────
const authStack = new AuthStack(app, `InvoiceAuth-${env}`, {
  env: awsEnv, envName: env, tags,
});

// ── Stack 3: Shared Lambda layer ─────────────────────────────────────────────
const sharedLayerStack = new SharedLayerStack(app, `InvoiceSharedLayer-${env}`, {
  env: awsEnv, envName: env, tags,
});

// ── Stack 4: Processing Pipeline (SQS + Step Functions + Lambdas) ────────────
// NOTE: S3 → SQS event notification lives inside ProcessingStack to avoid a
// circular dependency (StorageStack ← ProcessingStack ← StorageStack).
const processingStack = new ProcessingStack(app, `InvoiceProcessing-${env}`, {
  env: awsEnv,
  envName: env,
  sharedLayer:    sharedLayerStack.layer,
  uploadsBucket:   storageStack.uploadsBucket,
  processedBucket: storageStack.processedBucket,
  invoicesTable:   storageStack.invoicesTable,
  jobsTable:       storageStack.jobsTable,
  processingQueue: storageStack.processingQueue,
  processingDlq:   storageStack.processingDlq,
  tags,
});
processingStack.addStackDependency(storageStack);
processingStack.addStackDependency(sharedLayerStack);

// ── Stack 5: API Gateway + API Lambdas ───────────────────────────────────────
const apiStack = new ApiStack(app, `InvoiceApi-${env}`, {
  env: awsEnv,
  envName: env,
  sharedLayer:  sharedLayerStack.layer,
  userPool:      authStack.userPool,
  uploadsBucket: storageStack.uploadsBucket,
  invoicesTable: storageStack.invoicesTable,
  jobsTable:     storageStack.jobsTable,
  // frontendUrl is passed after FrontendStack is deployed — on first deploy
  // it will be undefined and localhost origins will be used. After the first
  // full deploy, run: npx cdk deploy InvoiceApi-dev to pick up the CF URL.
  frontendUrl:   app.node.tryGetContext('frontendUrl'),
  tags,
});
apiStack.addStackDependency(authStack);
apiStack.addStackDependency(storageStack);
apiStack.addStackDependency(sharedLayerStack);

// ── Stack 6: Frontend (CloudFront + S3 static) ───────────────────────────────
const frontendStack = new FrontendStack(app, `InvoiceFrontend-${env}`, {
  env: awsEnv, envName: env, apiUrl: apiStack.apiUrl, tags,
});
frontendStack.addStackDependency(apiStack);

app.synth();
