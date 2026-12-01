import * as cdk from 'aws-cdk-lib';

import * as s3 from 'aws-cdk-lib/aws-s3';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as cloudfront_origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';

import { Construct } from 'constructs';

import * as path from 'path';
import * as fs from 'fs';

interface FrontendStackProps extends cdk.StackProps {
  envName: string;
  apiUrl: string;
}

export class FrontendStack extends cdk.Stack {
  public readonly distributionUrl: string;
  public readonly distributionId: string;

  constructor(
    scope: Construct,
    id: string,
    props: FrontendStackProps
  ) {
    super(scope, id, props);

    const {
      envName,
      apiUrl,
    } = props;

    // ================================================================
    // S3 BUCKET FOR FRONTEND
    // ================================================================

    const frontendBucket =
      new s3.Bucket(
        this,
        'FrontendHostingBucket',
        {
          bucketName:
            `invoice-frontend-hosting-${envName}-${this.account}`,

          blockPublicAccess:
            s3.BlockPublicAccess.BLOCK_ALL,

          removalPolicy:
            envName === 'prod'
              ? cdk.RemovalPolicy.RETAIN
              : cdk.RemovalPolicy.DESTROY,

          autoDeleteObjects:
            envName !== 'prod',
        }
      );

    // ================================================================
    // CLOUDFRONT DISTRIBUTION
    // ================================================================

    const distribution =
      new cloudfront.Distribution(
        this,
        'Distribution',
        {
          comment:
            `Invoice Intelligence Platform — ${envName}`,

          defaultBehavior: {
            origin:
              cloudfront_origins
                .S3BucketOrigin
                .withOriginAccessControl(
                  frontendBucket
                ),

            viewerProtocolPolicy:
              cloudfront
                .ViewerProtocolPolicy
                .REDIRECT_TO_HTTPS,

            cachePolicy:
              cloudfront
                .CachePolicy
                .CACHING_DISABLED,

            allowedMethods:
              cloudfront
                .AllowedMethods
                .ALLOW_GET_HEAD_OPTIONS,

            compress: true,
          },

          defaultRootObject:
            'index.html',

          // ========================================================
          // SPA ROUTING
          // ========================================================

          errorResponses: [
            {
              httpStatus: 404,

              responseHttpStatus: 200,

              responsePagePath:
                '/index.html',

              ttl:
                cdk.Duration.seconds(
                  0
                ),
            },

            {
              httpStatus: 403,

              responseHttpStatus: 200,

              responsePagePath:
                '/index.html',

              ttl:
                cdk.Duration.seconds(
                  0
                ),
            },
          ],

          // Cheapest CloudFront price class
          priceClass:
            cloudfront.PriceClass
              .PRICE_CLASS_100,
        }
      );

    // ================================================================
    // DISTRIBUTION OUTPUT VALUES
    // ================================================================

    this.distributionUrl =
      `https://${distribution.distributionDomainName}`;

    this.distributionId =
      distribution.distributionId;

    // ================================================================
    // DEPLOY REACT FRONTEND
    // ================================================================

    const distPath =
      path.join(
        __dirname,
        '../../frontend/dist'
      );

    if (
      fs.existsSync(
        distPath
      )
    ) {
      new s3deploy.BucketDeployment(
        this,
        'DeployFrontend',
        {
          sources: [
            s3deploy.Source.asset(
              distPath
            ),
          ],

          destinationBucket:
            frontendBucket,

          distribution,

          distributionPaths: [
            '/*',
          ],

          cacheControl: [s3deploy.CacheControl.noCache()],
        }
      );
    } else {
      new cdk.CfnOutput(
        this,
        'FrontendDeployNote',
        {
          value:
            'Run: cd frontend && npm run build — then redeploy this stack',
        }
      );
    }

    // ================================================================
    // CLOUDFORMATION OUTPUTS
    // ================================================================

    new cdk.CfnOutput(
      this,
      'CloudFrontUrl',
      {
        value:
          this.distributionUrl,

        exportName:
          `CloudFrontUrl-${envName}`,
      }
    );

    new cdk.CfnOutput(
      this,
      'DistributionId',
      {
        value:
          this.distributionId,

        exportName:
          `DistributionId-${envName}`,
      }
    );

    new cdk.CfnOutput(
      this,
      'FrontendBucketName',
      {
        value:
          frontendBucket.bucketName,
      }
    );

    new cdk.CfnOutput(
      this,
      'ApiUrlPassthrough',
      {
        value:
          apiUrl,
      }
    );

  }
}
