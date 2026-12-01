import * as cdk from 'aws-cdk-lib';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import * as fs from 'fs';
import * as path from 'path';

interface SharedLayerStackProps extends cdk.StackProps {
  envName: string;
}

export class SharedLayerStack extends cdk.Stack {
  public readonly layer: lambda.ILayerVersion;

  constructor(scope: Construct, id: string, props: SharedLayerStackProps) {
    super(scope, id, props);

    const generatedLayerPath = path.join(
      __dirname,
      '../../backend/lambdas/generated/shared-layer',
    );

    if (!fs.existsSync(path.join(generatedLayerPath, 'BUILD-METADATA.json'))) {
      throw new Error(
        'Generated shared layer is missing or unverified. Run backend/lambdas/shared/build-layer.ps1 first.',
      );
    }

    // Preserve the deployed legacy layer during the R6 migration.
    if (props.envName === 'dev') {
      if (this.account !== '357001292388' || this.region !== 'us-east-1') {
        throw new Error('Legacy migration is restricted to the verified AWS target');
      }

      const assetBucket = s3.Bucket.fromBucketName(
        this,
        'LegacyLayerAssetBucket',
        'cdk-hnb659fds-assets-357001292388-us-east-1',
      );

      const legacy = new lambda.LayerVersion(this, 'SharedLayer', {
        layerVersionName: `invoice-shared-${props.envName}`,
        code: lambda.Code.fromBucket(
          assetBucket,
          'c3007801347400f6ea9c1417c856670597c16de62a518cf68d63ab7a4d3b9778.zip',
        ),
        compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
        compatibleArchitectures: [lambda.Architecture.ARM_64],
        description: 'Generated Python 3.12 Linux ARM64 shared runtime dependencies and utilities',
      });

      this.exportValue(legacy.layerVersionArn);

      const previousR6 = new lambda.LayerVersion(this, 'SharedLayerR6', {
        layerVersionName: `invoice-shared-${props.envName}`,
        code: lambda.Code.fromBucket(
          assetBucket,
          '0d63cfc83025bd2640322fc1f6473b654e876cdf322152aebb5dc0f32462e71f.zip',
        ),
        compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
        compatibleArchitectures: [lambda.Architecture.ARM_64],
        description: 'Generated Python 3.12 Linux ARM64 shared runtime dependencies and utilities',
      });

      this.exportValue(previousR6.layerVersionArn);

      const previousPhase18 = new lambda.LayerVersion(this, 'SharedLayerPhase18', {
        layerVersionName: `invoice-shared-${props.envName}`,
        code: lambda.Code.fromBucket(
          assetBucket,
          'c22664b537fa31ced9955a38095c4e5162b295851d0a2f208dfed70ccbde39e9.zip',
        ),
        compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
        compatibleArchitectures: [lambda.Architecture.ARM_64],
        description: 'Generated Python 3.12 Linux ARM64 shared runtime dependencies and utilities',
      });

      this.exportValue(previousPhase18.layerVersionArn);
    }

    this.layer = new lambda.LayerVersion(this, 'SharedLayerPhase18H4', {
      layerVersionName: `invoice-shared-${props.envName}`,
      code: lambda.Code.fromAsset(generatedLayerPath),
      compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
      compatibleArchitectures: [lambda.Architecture.ARM_64],
      description: 'Generated Python 3.12 Linux ARM64 shared runtime dependencies and utilities',
    });
  }
}
