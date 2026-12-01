<div align="center">

<img src="novamind-logo.png" alt="NovaMind AI project logo" width="180" />

# NovaMind AI

### AWS-Powered Intelligent Invoice Processing & Risk Analytics

**Built By Aamir**

*From unstructured invoices to explainable financial evidence — powered by Amazon Bedrock and AWS serverless architecture.*

[![GitHub Profile](https://img.shields.io/badge/GitHub-aamir490-181717?style=for-the-badge&logo=github)](https://github.com/aamir490)
<!-- Replace LINKEDIN_PROFILE_URL with the actual profile URL, then uncomment:
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Aamir%20Imran-0A66C2?style=for-the-badge)](LINKEDIN_PROFILE_URL)
-->

[![Repository stars](https://img.shields.io/github/stars/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics?style=flat-square)](https://github.com/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics/stargazers)
[![Forks](https://img.shields.io/github/forks/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics?style=flat-square)](https://github.com/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics/forks)
[![Issues](https://img.shields.io/github/issues/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics?style=flat-square)](https://github.com/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics/issues)
![Last commit](https://img.shields.io/github/last-commit/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics?style=flat-square)
![Repository size](https://img.shields.io/github/repo-size/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics?style=flat-square)
![Primary language](https://img.shields.io/github/languages/top/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics?style=flat-square)

![AWS Cloud](https://img.shields.io/badge/AWS-Cloud-FF9900?style=flat-square)
![Generative AI Amazon Bedrock](https://img.shields.io/badge/Generative%20AI-Amazon%20Bedrock-232F3E?style=flat-square)
![Architecture Serverless](https://img.shields.io/badge/Architecture-Serverless-146EB4?style=flat-square)
![IaC AWS CDK](https://img.shields.io/badge/IaC-AWS%20CDK-E7157B?style=flat-square)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![React Frontend](https://img.shields.io/badge/React-Frontend-149ECA?style=flat-square&logo=react&logoColor=white)
![TypeScript Application](https://img.shields.io/badge/TypeScript-Application-3178C6?style=flat-square&logo=typescript&logoColor=white)

</div>

---

## 1. 🚀 About the Project — What I Built

I built NovaMind AI — an AWS-powered Intelligent Invoice Processing and Risk Analytics Platform to demonstrate how Generative AI, serverless cloud architecture, and deterministic financial intelligence can work together to solve real-world business problems.

The platform transforms unstructured invoice documents into structured financial information using Amazon Bedrock and Amazon Nova foundation models, automates document processing through AWS serverless services, and identifies financial discrepancies through a deterministic risk assessment engine.

Unlike traditional OCR applications, NovaMind AI goes beyond text extraction by providing GST reconciliation, financial validation, risk scoring, multi-currency analytics, automated notifications, and a conversational AI Assistant.

Through this project, I gained hands-on experience in designing, developing, deploying, securing, monitoring, and troubleshooting an end-to-end Generative AI application on AWS.

Core Engineering Philosophy: Let Generative AI understand the document, deterministic logic validate the financial evidence, and humans make informed decisions.

| Document input | Processing and intelligence | User-facing output |
| --- | --- | --- |
| PDF or supported invoice image | AI-assisted OCR and structured extraction | Searchable invoice details |
| Financial amounts and tax evidence | Arithmetic checks, GST reconciliation and risk rules | Risk assessment and human-review indicators |
| Stored invoice records | Authorized analytics and assistant tools | Dashboard, financial summaries and conversational answers |

**Engineering principle:** Generative AI interprets the document; deterministic logic evaluates supported financial evidence. Missing evidence remains visible instead of being silently converted into a low-risk result.

This is an AWS-deployed educational portfolio project, not a certified accounting, tax or fraud-detection product.

## 2. 🎯 Why I Built This Project

I built NovaMind AI to explore how modern Generative AI and AWS cloud-native technologies can automate complex financial document processing while maintaining reliability, security, and explainability.

My objective was to develop more than a simple AI demonstration by implementing an end-to-end application that combines:

- **Generative AI Engineering** — Intelligent document understanding and conversational AI.
- **AWS Cloud Architecture** — Event-driven and serverless application design.
- **Financial Intelligence** — Deterministic risk scoring, GST reconciliation, and anomaly detection.
- **Cloud Security** — Authentication, authorization, and controlled data access.
- **DevOps & Infrastructure as Code** — Automated infrastructure provisioning, deployment safeguards, and versioned dependencies.
- **AI Reliability** — Structured output validation, evidence-aware assessments, and safe fallback mechanisms.

This project bridges the gap between learning individual AWS and Generative AI technologies and applying them together in a practical business application.

| Business challenge | NovaMind AI approach |
| --- | --- |
| Repetitive manual data entry | Extract invoice identifiers, amounts, dates and line items into a structured representation. |
| Inconsistent invoice formats | Use a foundation model to interpret document content, with normalization and validation downstream. |
| Tax and arithmetic discrepancies | Compare available line-item, subtotal, tax and total evidence using deterministic checks. |
| Unclear financial risk | Return rule-based indicators and evidence limitations; route ambiguous records to review. |
| Limited financial visibility | Provide invoice dashboards and currency-aware analytics. |
| Difficulty finding information | Use an AI Assistant with authorized backend tools rather than unrestricted data access. |
| Operational complexity | Use managed AWS services, asynchronous workflows and infrastructure as code. |

The project also demonstrates practical engineering decisions: failure-aware processing, deployment safety, model response validation, human review and the separation of AI interpretation from financial decision-making.

## Table of Contents

| Architecture & implementation | Operations & portfolio |
| --- | --- |
| [3. Key features](#3-key-features) | [13. Security](#13-security) |
| [4. AWS architecture](#4-aws-architecture) | [14. Reliability and observability](#14-reliability-and-observability) |
| [5. End-to-end workflow](#5-end-to-end-workflow) | [15. Project structure](#15-project-structure) |
| [6. AWS services and technology stack](#6-aws-services-and-technology-stack) | [16. Installation and deployment](#16-installation-and-deployment) |
| [7. Infrastructure as code](#7-infrastructure-as-code) | [17. Testing and validation](#17-testing-and-validation) |
| [8. Lambda function inventory](#8-lambda-function-inventory) | [18. Engineering challenges](#18-engineering-challenges) |
| [9. Generative AI architecture](#9-generative-ai-architecture) | [19. Demo invoices](#19-demo-invoices) |
| [10. Financial risk assessment](#10-financial-risk-assessment) | [20. Learning outcomes](#20-learning-outcomes) |
| [11. Conversational AI Assistant](#11-conversational-ai-assistant) | [21. Limitations and future work](#21-limitations-and-future-work) |
| [12. Application and AWS screenshots](#12-application-and-aws-screenshots) | [22. Author and attribution](#22-author-and-attribution) |

## 3. Key Features

| Capability | Implementation overview | Business value |
| --- | --- | --- |
| Intelligent OCR | Amazon Nova 2 Lite via Bedrock; extraction and normalization modules | Reduce manual transcription |
| Structured extraction | Invoice metadata, amounts, tax fields and line-item evidence | Queryable financial records |
| Asynchronous processing | SQS, Lambda and Step Functions | Decouple upload from longer-running processing |
| GSTIN checks | Checksum validation of extracted GST identifiers | Detect malformed identifiers; not proof of registration |
| GST reconciliation | Compare tax and adjustment evidence where sufficient | Surface inconsistent or incomplete tax information |
| Financial validation | Deterministic arithmetic and line-item checks | Explain discrepancies without relying on model guesses |
| Risk assessment | LOW, MEDIUM, HIGH or unassessed according to available evidence | Prioritize human review |
| Human review | Separate extraction-quality and risk indicators; review workflow | Retain uncertainty and accountability |
| Currency analytics | Normalize currency representations and report currency-aware values | Avoid misleading combined currency totals |
| Conversational AI | Amazon Nova Micro, tool calls and validated responses | Explore authorized invoice data using natural language |
| Invoice management | Authenticated upload, retrieval, status, review and deletion endpoints | Manage the document lifecycle |
| Administration | Administrative operations view and job management information | Visibility into application operations |
| Notifications | Notification workflow for relevant processing or risk events | Surface records needing attention; verify exact trigger conditions locally |
| Modern web application | React, TypeScript, Tailwind CSS and theme support | Accessible workflow for users and administrators |

## 4. AWS Architecture

### High-level architecture diagram


![NovaMind AI AWS architecture diagram — Built By Aamir](project_pic\Architecture.png)


The following Mermaid diagram is a **logical architecture**, not a resource-by-resource CloudFormation graph. It omits exact event bindings, storage prefixes and IAM policies. The CDK definitions and deployed templates remain authoritative for those details.

```mermaid
flowchart LR
    U[User / Administrator] --> Web[React web app via CloudFront and S3]
    Web <-->|Authentication| Auth[Amazon Cognito]
    Web --> API[Amazon API Gateway]
    Auth -. Token authorization .-> API
    API --> LF[API Lambda functions]
    LF --> Upload[Amazon S3 invoice storage]
    Upload --> Queue[Amazon SQS processing queue]
    Queue --> Trigger[SQS trigger Lambda]
    Trigger --> SF[AWS Step Functions]
    SF --> OCR[OCR Lambda]
    OCR <-->|Document extraction| Lite[Bedrock - Nova 2 Lite]
    SF --> Analysis[AI analysis Lambda]
    Analysis <-->|Structured interpretation| Micro[Bedrock - Nova Micro]
    SF --> Risk[Deterministic risk scoring]
    SF --> Store[Store results Lambda]
    Store --> DB[(DynamoDB invoice and job data)]
    LF <-->|Authorized queries| DB
    LF <-->|Assistant tool loop| Micro
    Ops[Scheduled job reconciliation] -.-> DB
    SF -.-> Notify[Notification workflow]
    SF -.-> CW[CloudWatch monitoring]
    LF -.-> CW
```

### Architecture by layer

| Layer | Components | Responsibility |
| --- | --- | --- |
| User and access | User and administrator interfaces | Upload, review, explore and manage invoice data according to access level |
| Presentation | React, TypeScript, S3 frontend hosting, CloudFront | Serve the web application over HTTPS |
| Identity | Amazon Cognito | Authenticate users and supply identity tokens for protected routes |
| Application | API Gateway and five API Lambda functions | Validate requests, apply authorization and expose invoice and analytics operations |
| Ingestion | Upload API, S3 document storage | Accept and retain supported invoice files through controlled upload operations |
| Asynchronous execution | SQS and trigger Lambda | Decouple file ingestion from processing execution |
| Orchestration | Step Functions and processing Lambda functions | Coordinate OCR, analysis, risk and persistence tasks |
| Model inference | Bedrock and Amazon Nova models | Interpret documents and generate bounded conversational responses |
| Financial rules | Python normalization, reconciliation and risk modules | Produce deterministic financial evidence and review indicators |
| Persistence | DynamoDB and S3 | Maintain invoice records, processing state and document artifacts |
| Operations | EventBridge scheduled reconciliation, CloudWatch, notification workflow | Reconcile jobs, observe execution and support operational alerts |
| Infrastructure | CDK and CloudFormation | Define and manage the cloud deployment declaratively |

## 4.A Applications Screenshot


## Application Screenshots

### 1. Landing Page

The modern NovaMind AI landing page introduces the AWS-powered intelligent invoice processing and financial risk analytics platform.

![Landing Page](project_pic\ligh-front-page.png)
-
![Landing Page](project_pic/NovaMind_AI_frontpage.png)

---

### 2. Secure Login Page

Amazon Cognito-powered authentication provides secure access to the NovaMind AI application.

![Login Page](project_pic/NovaMind_AI_frontloginpage.png)

---

### 3. Main Dashboard

A centralized dashboard displaying invoice statistics, processing activity, financial summaries and risk assessment insights.

![Main Dashboard](project_pic/dashboard1.png)

---

### 4. Intelligent Invoice Upload

Users can upload invoice documents through the application to initiate automated AI-powered document processing.

![Invoice Upload](project_pic/invoices_upload2.png)

---

### 5. Automated Invoice Processing

The serverless processing workflow extracts invoice information, performs financial analysis and evaluates risk indicators.

![Invoice Processing](project_pic/invoice_orocessing.png)

---

### 6. Extracted Invoice Details

Amazon Nova-powered document extraction presents structured invoice information, vendor details, financial amounts and tax components.

![Extracted Invoice Details](project_pic/inoices_result1.png)

---

### 7. Financial Validation and Risk Assessment

Detailed invoice analysis presents financial reconciliation, calculation checks, evidence coverage and risk assessment results.

![Financial Validation and Risk Assessment](project_pic/invoices_result2.png)

---

### 8. Invoice Extraction and Financial Analysis Results

Demonstration of the application's invoice extraction, structured financial analysis, GST validation and risk assessment capabilities.

![Best Invoice Extraction Result](project_pic/Invoices_Best_Result.png)

---

### 9. Financial Analytics Dashboard

Interactive financial analytics provides insights into invoice trends, vendor statistics, currency-specific amounts, risk distribution and financial anomalies.

![Financial Analytics Dashboard](project_pic/Analytics3.png)

---

### 10. Generative AI Assistant

An Amazon Bedrock-powered conversational assistant enables users to query authorized invoice information, financial summaries and risk-related insights using natural language.

![Generative AI Assistant](project_pic/Ai_Assistance4.png)

---

### 11. Administrative Operations Dashboard

A dedicated administrative interface provides visibility into invoice processing operations, application activity and operational status.

![Admin Dashboard](project_pic/Admin_dashbaord5.png)

---

### 12. Automated Email Notification

An example of the notification mechanism associated with automated invoice processing and financial risk assessment.

![Automated Email Notification](project_pic/aws_notification.png)

---




## 5. End-to-End Workflow

```mermaid
flowchart TD
    A[Authenticate user] --> B[Request invoice upload]
    B --> C[Store invoice in S3]
    C --> D[Queue and initiate processing]
    D --> E[OCR and structured extraction]
    E --> F[Normalize document evidence]
    F --> G[AI financial interpretation]
    G --> H[Deterministic reconciliation and risk checks]
    H --> I{Sufficient evidence?}
    I -->|Yes| J[Record supported risk classification]
    I -->|No| K[Record unassessed or review-required state]
    J --> L[Persist results and processing status]
    K --> L
    L --> M[Show invoice details and analytics]
    L -. As configured .-> N[Notifications]
    M --> O[Authorized AI Assistant queries]
```

1. **Authenticate and authorize.** The web application uses Cognito identity and protected API operations to establish the caller context.
2. **Upload.** The upload endpoint manages the document upload workflow. The invoice is stored in S3 rather than being processed entirely inside a synchronous browser request.
3. **Queue and orchestrate.** SQS and the trigger Lambda support asynchronous execution through Step Functions. Job state is tracked for monitoring and recovery.
4. **Extract.** Nova 2 Lite interprets invoice content. The OCR pipeline normalizes supported fields, line items, dates and currency evidence.
5. **Analyze.** Nova Micro provides structured financial observations. Model output is validated before downstream consumption.
6. **Reconcile and score.** Python rules evaluate available arithmetic and GST evidence. Unsupported or missing fields are not automatically assumed to be zero.
7. **Persist.** Store-results logic records invoice and processing information in DynamoDB and uses document artifacts as appropriate. A completed processing job does not guarantee a fully reconciled invoice.
8. **Review and notify.** Users inspect extracted details, evidence limitations and risk indicators. Notification behavior depends on the deployed rules.
9. **Explore.** Dashboards present stored results, and the assistant queries authorized invoice records through backend tools.

Exact upload event routing, retry policies and notification subscriptions should be checked against `infrastructure/lib/processing-stack.ts` and the corresponding Lambda handlers before documenting detailed resource-level behavior.

## 6. AWS Services and Technology Stack

### AWS cloud services

![Amazon Bedrock AWS](https://img.shields.io/badge/Amazon%20Bedrock-AWS-232F3E?style=flat-square) ![Amazon Nova AWS](https://img.shields.io/badge/Amazon%20Nova-AWS-7B42BC?style=flat-square) ![AWS Lambda AWS](https://img.shields.io/badge/AWS%20Lambda-AWS-FF9900?style=flat-square) ![AWS Step Functions AWS](https://img.shields.io/badge/AWS%20Step%20Functions-AWS-E7157B?style=flat-square) ![Amazon S3 AWS](https://img.shields.io/badge/Amazon%20S3-AWS-569A31?style=flat-square) ![Amazon SQS AWS](https://img.shields.io/badge/Amazon%20SQS-AWS-E7157B?style=flat-square) ![Amazon DynamoDB AWS](https://img.shields.io/badge/Amazon%20DynamoDB-AWS-527FFF?style=flat-square) ![Amazon API Gateway AWS](https://img.shields.io/badge/Amazon%20API%20Gateway-AWS-8C4FFF?style=flat-square)

![Amazon Cognito AWS](https://img.shields.io/badge/Amazon%20Cognito-AWS-DD344C?style=flat-square) ![Amazon CloudFront AWS](https://img.shields.io/badge/Amazon%20CloudFront-AWS-8C4FFF?style=flat-square) ![Amazon EventBridge AWS](https://img.shields.io/badge/Amazon%20EventBridge-AWS-E7157B?style=flat-square) ![Amazon SNS AWS](https://img.shields.io/badge/Amazon%20SNS-AWS-E7157B?style=flat-square) ![Amazon CloudWatch AWS](https://img.shields.io/badge/Amazon%20CloudWatch-AWS-E7157B?style=flat-square) ![AWS IAM AWS](https://img.shields.io/badge/AWS%20IAM-AWS-DD344C?style=flat-square) ![AWS CDK AWS](https://img.shields.io/badge/AWS%20CDK-AWS-FF9900?style=flat-square) ![AWS CloudFormation AWS](https://img.shields.io/badge/AWS%20CloudFormation-AWS-E7157B?style=flat-square)

| Service | Category | Role | Design benefit |
| --- | --- | --- | --- |
| Amazon Bedrock | AI inference | Managed foundation-model access for OCR, analysis and assistant | Avoid operating model-serving infrastructure |
| Amazon Nova | Foundation models | Nova 2 Lite for OCR; Nova Micro for analysis and assistant | Separate model roles by task |
| AWS Lambda | Compute | API handlers and processing tasks | Event-driven compute without managing servers |
| AWS Step Functions | Orchestration | Invoice processing workflow | Explicit task orchestration and execution visibility |
| Amazon S3 | Object storage | Invoice documents, artifacts and frontend assets | Durable storage and separation of application assets |
| Amazon SQS | Messaging | Asynchronous processing queue | Decouple ingestion and processing |
| Amazon DynamoDB | Database | Invoice records and processing-job state | Managed key-value/document persistence |
| Amazon API Gateway | API management | Protected application API routes | Central API entry point and CORS configuration |
| Amazon Cognito | Identity | Application authentication | Managed identity and token-based access |
| Amazon CloudFront | Content delivery | Web application delivery | HTTPS delivery and edge caching |
| Amazon EventBridge | Scheduling/events | Scheduled job reconciliation | Decouple operational checks from request handling |
| Amazon SNS | Notifications | Notification delivery where configured | Publish-subscribe delivery |
| Amazon CloudWatch | Observability | Application logs, metrics and operational visibility | Centralized monitoring |
| AWS IAM | Security | Service roles and authorization policies | Scoped AWS permissions |
| AWS CDK | Infrastructure as code | TypeScript infrastructure definitions | Versioned infrastructure and synthesis |
| AWS CloudFormation | Deployment | Stack creation and reviewed updates | Managed infrastructure lifecycle and change sets |

### Application and engineering technologies

![Tailwind CSS UI](https://img.shields.io/badge/Tailwind%20CSS-UI-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white) ![Pytest Testing](https://img.shields.io/badge/Pytest-Testing-0A9EDC?style=flat-square&logo=pytest&logoColor=white) ![ESLint Lint](https://img.shields.io/badge/ESLint-Lint-4B32C3?style=flat-square&logo=eslint&logoColor=white) ![PowerShell Automation](https://img.shields.io/badge/PowerShell-Automation-5391FE?style=flat-square) ![Git Version control](https://img.shields.io/badge/Git-Version%20control-F05032?style=flat-square&logo=git&logoColor=white) ![GitHub Portfolio](https://img.shields.io/badge/GitHub-Portfolio-181717?style=flat-square&logo=github&logoColor=white) ![Docker Layer build](https://img.shields.io/badge/Docker-Layer%20build-2496ED?style=flat-square&logo=docker&logoColor=white)

| Domain | Technology | Application |
| --- | --- | --- |
| Backend | Python 3.12 | Lambda handlers, extraction, validation and APIs |
| Frontend | React, TypeScript, Tailwind CSS | Web interface, invoice details, dashboards and assistant |
| Model integration | Amazon Bedrock Converse and tool calling | Bounded conversational analysis and structured outputs |
| Data | S3, DynamoDB | Document artifacts and queryable application state |
| Security | IAM, Cognito, controlled CORS | Identity and authorization boundaries |
| Testing | Pytest, TypeScript checks, ESLint | Automated source-level verification |
| Infrastructure | TypeScript, AWS CDK | Synthesis of CloudFormation stacks |
| Deployment | PowerShell, AWS CLI, Docker | Deployment safeguards, asset builds and Lambda layer packaging |
| Version control | Git, GitHub | Source history and portfolio documentation |

## 7. Infrastructure as Code

The verified development deployment used six CloudFormation stacks. The separation supports targeted changes while keeping dependencies explicit.

| Stack | Responsibility |
| --- | --- |
| `InvoiceStorage-dev` | Storage resources for application data and documents |
| `InvoiceAuth-dev` | Cognito identity resources |
| `InvoiceSharedLayer-dev` | Shared Python Lambda dependency layer and retained legacy versions |
| `InvoiceProcessing-dev` | Processing Lambdas, asynchronous orchestration and job reconciliation |
| `InvoiceApi-dev` | API Gateway routes and application API Lambda functions |
| `InvoiceFrontend-dev` | Frontend hosting and CloudFront distribution |

The shared layer is an explicit cross-stack dependency of API and processing functions. Storage and identity resources are consumed by the appropriate application components. Refer to the CDK app and stack constructors for exact dependency ordering.

**Verified deployment snapshot (30 November 2026):** all 11 application Lambda functions used shared layer V4. Versions V1–V4 remained available after the corrective API deployment. The five API functions were updated while the six processing functions and the other five stacks remained unchanged.

The existing migration code intentionally contains account-specific guards and legacy layer asset references. These are recovery constraints for the original environment, not a portable deployment recipe. Do not remove the identity checks or replace retained layer identifiers without reviewing a migration plan.

## 8. Lambda Function Inventory

| Function (development environment) | Responsibility |
| --- | --- |
| `invoice-api-upload-dev` | Control the invoice upload workflow |
| `invoice-api-invoices-dev` | Invoice retrieval, status, review and deletion operations |
| `invoice-api-analytics-dev` | Invoice summaries, vendor and risk analytics |
| `invoice-api-assistant-dev` | Authorized conversational tool execution and response validation |
| `invoice-api-admin-dev` | Administrative operations information |
| `invoice-sqs-trigger-dev` | Consume processing queue events and initiate processing |
| `invoice-ocr-dev` | Document extraction and OCR normalization |
| `invoice-ai-analysis-dev` | AI-assisted financial observations |
| `invoice-risk-scoring-dev` | Deterministic reconciliation and risk assessment |
| `invoice-store-results-dev` | Persist invoice results and processing status |
| `invoice-job-reconcile-dev` | Reconcile processing jobs and support recovery |

The shared layer packages runtime dependencies separately from the application handlers. Generated packages are excluded from Git; the build scripts and lockfile are retained for reproducibility. A clean rebuild and restoration of the complete project in a different account has not been demonstrated.

## 9. Generative AI Architecture

| Model | Role | Boundary |
| --- | --- | --- |
| Amazon Nova 2 Lite | Document OCR and understanding | Extracts candidate fields; not an authority on financial truth |
| Amazon Nova Micro | AI financial analysis | Produces observations subject to validation |
| Amazon Nova Micro | Conversational assistant | Uses authorized tools and bounded response handling |

The OCR pipeline includes modules for advanced extraction, document context, currency normalization, confidence handling, expense pages and provider integration. Financial observations are processed separately from deterministic conclusions.

<details>
<summary><strong>Model reliability and output handling</strong></summary>

- Prompts guide extraction and structured response generation.
- Model outputs are parsed and validated before use; incomplete or invalid answers must not be treated as verified evidence.
- Extraction-quality limitations remain visible to users; uncalibrated model confidence is not a measured accuracy percentage.
- The assistant can return authorized tool results when an AI-generated explanation is unavailable.
- Logging of incomplete assistant responses was enhanced to expose safe stop-reason diagnostics without needing to log raw sensitive content.

The root cause of incomplete model responses had not been conclusively established at the final corrective deployment. A live, authenticated assistant retest remains to be documented.

</details>

## 10. Financial Risk Assessment

The risk engine is designed to evaluate supported financial inconsistencies, not to label an invoice or supplier as fraudulent. AI observations and deterministic checks have different evidentiary roles.

| Evidence category | Assessment intent |
| --- | --- |
| Invoice totals | Compare stated totals with supported subtotal, tax and adjustment evidence |
| Line-item arithmetic | Compare extracted line totals against available quantity and rate evidence |
| GST components | Compare available CGST, SGST, IGST and aggregate tax evidence |
| GSTIN checksum | Validate identifier format/checksum, not actual registration status |
| Currency | Normalize supported currency evidence and preserve ambiguity |
| Missing or ambiguous data | Mark incomplete coverage or require human review rather than infer unsupported values |

| State | Meaning |
| --- | --- |
| LOW | A low-risk classification under the implemented rules and available evidence |
| MEDIUM | A mid-level classification under the implemented rules |
| HIGH | Significant risk indicators under the implemented rules; investigation is warranted |
| Unassessed | Evidence is insufficient to support a risk classification |

The UI presents extraction quality, financial risk, processing status and reconciliation as separate concepts. A successfully completed OCR job may still have partial evidence or require review. No risk classification constitutes payment authorization.

Exact rule weights, score thresholds and tolerances are intentionally not reproduced here because the current `backend/lambdas/risk_scoring/rules.py` and `reconciliation.py` contents have not been independently reviewed for this document.

## 11. Conversational AI Assistant

The assistant uses Amazon Bedrock Nova Micro and backend tool execution to answer invoice-related questions. Rather than handing unrestricted database access to a model, the API selects supported tools and applies application-side authorization. Tool results are evidence; model prose is an explanation of that evidence.

```mermaid
sequenceDiagram
    actor User
    participant API as Assistant API Lambda
    participant Model as Bedrock Nova Micro
    participant Tool as Authorized invoice tools
    participant DB as DynamoDB
    User->>API: Authenticated natural-language question
    API->>Model: Request with supported tool definitions
    Model-->>API: Tool request
    API->>Tool: Validate request and caller scope
    Tool->>DB: Authorized data query
    DB-->>Tool: Scoped records or summary
    Tool-->>API: Structured evidence
    API->>Model: Tool results for explanation
    alt Valid complete response
        Model-->>API: Explanation
        API-->>User: Validated response
    else Incomplete or invalid response
        API-->>User: Readable authorized tool results with limitation
    end
```

Example queries to try in the application:

- Show my high-risk invoices.
- Give me a financial summary.
- Show my invoice totals by currency.
- Which invoices need manual review?

The high-risk fallback formatter was specifically corrected to show readable vendor, invoice, risk score and evidence coverage instead of raw JSON. Exact support for every example query should be confirmed in the running application before publishing a demonstration.

## 12. Application and AWS Screenshots

The galleries below contain explicit image slots. Uncomment each image after adding and reviewing the corresponding file. Existing application filenames are retained exactly as reported in the local Git status, including their original spelling. A filename alone does not prove the screenshot contents or privacy status.

### Application experience

<details>
<summary><strong>Landing page</strong> — Existing filename</summary>

![Landing page](project_pic/NovaMind_AI_frontpage.png)
</details>


<details>
<summary><strong>Login page</strong> — Existing filename</summary>

![Login page](project_pic/NovaMind_AI_frontloginpage.png)
</details>


<details>
<summary><strong>Dashboard</strong> — Existing filename</summary>

![Dashboard](project_pic/dashboard1.png)
</details>


<details>
<summary><strong>Invoice upload</strong> — Existing filename</summary>

![Invoice upload](project_pic/invoices_upload2.png)
</details>


<details>
<summary><strong>Invoice processing</strong> — Existing filename</summary>

![Invoice processing](project_pic/invoice_orocessing.png)
</details>


<details>
<summary><strong>Extracted invoice details</strong> — Existing filename</summary>

![Extracted invoice details](project_pic/inoices_result1.png)
</details>


<details>
<summary><strong>Additional invoice result</strong> — Existing filename</summary>

![Additional invoice result](project_pic/invoices_result2.png)
</details>


<details>
<summary><strong>Best invoice extraction result</strong> — Existing filename</summary>

![Best invoice extraction result](project_pic/Invoices_Best_Result.png)
</details>


<details>
<summary><strong>LOW-risk demonstration</strong> — Pending actual result</summary>

![LOW-risk demonstration](project_pic/invoice-low-risk.png)
</details>


<details>
<summary><strong>Analytics</strong> — Existing filename</summary>

![Analytics](project_pic/Analytics3.png)
</details>


<details>
<summary><strong>AI Assistant</strong> — Existing filename</summary>

![AI Assistant](project_pic/Ai_Assistance4.png)
</details>


<details>
<summary><strong>Admin dashboard</strong> — Existing filename</summary>

![Admin dashboard](project_pic/Admin_dashbaord5.png)
</details>


<details>
<summary><strong>Notification example</strong> — Existing filename</summary>

![Notification example](project_pic/aws_notification.png)
</details>


### AWS deployment evidence

Capture these from the actual AWS Console in the deployed region, not from generated mockups. Redact account identifiers, principal names, email addresses, credentials, document data and sensitive logs. For services whose exact deployment status is not independently documented here, add screenshots only after confirming their presence.

<details>
<summary><strong>CloudFormation — six stack statuses</strong> — Pending screenshot</summary>

![CloudFormation — six stack statuses](aws_project_pic\aws_cloudformation.png)



</details>

<details>
<summary><strong>Lambda — application function list</strong> — Pending screenshot</summary>

![Lambda — application function list](aws_project_pic\aws_lambda.png)


</details>

<details>
<summary><strong>Step Functions — workflow graph</strong> — Pending screenshot</summary>

![Step Functions — workflow graph](aws_project_pic\aws_step_function.png)


</details>

<details>
<summary><strong>API Gateway — API routes</strong> — Pending screenshot</summary>

![API Gateway — API routes](aws_project_pic\aws_api_gateway.png)


</details>

<details>
<summary><strong>S3 — project buckets</strong> — Pending screenshot</summary>

![S3 — project buckets](aws_project_pic\aws_s3_bucket.png)


</details>

<details>
<summary><strong>DynamoDB — application tables</strong> — Pending screenshot</summary>

![DynamoDB — application tables](aws_project_pic\aws_dynamo_db.png)


</details>

<details>
<summary><strong>SQS — processing queues</strong> — Pending screenshot</summary>

![SQS — processing queues](aws_project_pic\aws_sqs.png)


</details>

<details>
<summary><strong>Cognito — user pool overview</strong> — Pending screenshot</summary>

![Cognito — user pool overview](aws_project_pic\aws_cognito.png)


</details>

<details>
<summary><strong>CloudFront — distribution overview</strong> — Pending screenshot</summary>

![CloudFront — distribution overview](aws_project_pic\aws_cloudfront.png)


</details>

<details>
<summary><strong>Bedrock — model or inference profile</strong> — Pending screenshot</summary>

![Bedrock — model or inference profile](aws_project_pic\aws_bedrock.png)


</details>

<details>
<summary><strong>CloudWatch — safe metrics or log group overview</strong> — Pending screenshot</summary>

![CloudWatch — safe metrics or log group overview](aws_project_pic\aws_cloudwatch_logs.png)


</details>

<details>
<summary><strong>SNS — notification topic if deployed</strong> — Pending screenshot</summary>

![SNS — notification topic if deployed](aws_project_pic\aws_sns.png)


</details>

<details>
<summary><strong>EventBridge — reconciliation schedule</strong> — Pending screenshot</summary>

![EventBridge — reconciliation schedule](aws_project_pic\aws_eventbridge.png)


</details>

## 13. Security

Security is a design requirement, not a claim of comprehensive certification. Application-side authorization and deployment safeguards complement AWS-managed identity and encryption controls.

| Control | Implementation / verification status |
| --- | --- |
| Authentication | Cognito and protected API routes; unauthenticated requests rejected in live checks |
| IAM permissions | Application service roles and policies; full least-privilege audit not established |
| Tenant scoping | Application and assistant authorization design; tenant-isolation unit tests reported, full authenticated live isolation test not established |
| Document storage | Four project S3 buckets reported private and encrypted in baseline verification |
| Data persistence | Two application DynamoDB tables reported active; encryption baseline checked |
| CORS | Expected frontend origin verified for tested routes |
| Input and output validation | Backend validation, model-response checks and review workflows |
| Invoice deletion | Application deletion endpoint and unit tests; full deletion lifecycle not independently verified here |
| Deployment protection | Explicit account, identity and region checks; reviewed CloudFormation change sets |
| Data publication | Exclude credentials, local environment settings, private invoices, generated layers and operational reports |

Before publishing or reusing this repository, inspect GitHub Actions, test fixtures, screenshots and all account-specific configuration. A preliminary pattern scan with zero matches is not proof of absence of sensitive information.

## 14. Reliability and Observability

| Reliability concern | Engineering approach |
| --- | --- |
| Slow or long-running processing | Asynchronous queue and workflow orchestration |
| Duplicate processing | Processing idempotency mechanisms and related unit tests |
| Incomplete extraction | Quality assessment, normalization and evidence-aware review states |
| Model response failures | Output validation, bounded fallback behavior and diagnostics |
| Persistence failures | DynamoDB transaction handling and targeted validation fixes |
| Stale processing jobs | Scheduled reconciliation function |
| Operational debugging | CloudWatch logs and safe diagnostic fields |
| Deployment changes | Identity checks, reviewed change sets, targeted updates and post-deployment verification |

Retry parameters, timeouts, dead-letter queues, alarm thresholds and retention settings must be documented from the deployed CDK definitions, not assumed from AWS service defaults. A load test, service-level objective and disaster-recovery exercise have not been established.

## 15. Project Structure

This tree is based on the reported local repository inventory. The public version should contain only reviewed, publication-appropriate files.

```text
AI_Invoice_OCR/
├── backend/
│   ├── lambdas/
│   │   ├── ai_analysis/
│   │   ├── api/
│   │   │   ├── admin.py
│   │   │   ├── analytics.py
│   │   │   ├── assistant.py
│   │   │   ├── invoices.py
│   │   │   └── upload.py
│   │   ├── ocr/
│   │   ├── risk_scoring/
│   │   │   ├── rules.py
│   │   │   └── reconciliation.py
│   │   ├── shared/
│   │   │   ├── build-layer.ps1
│   │   │   └── requirements.layer.lock
│   │   ├── sqs_trigger/
│   │   └── store_results/
│   └── tests/unit/
├── frontend/
│   ├── public/
│   └── src/
│       ├── components/
│       ├── hooks/
│       ├── pages/
│       ├── services/
│       └── store/
├── infrastructure/
│   ├── bin/app.ts
│   ├── lib/
│   │   ├── api-stack.ts
│   │   ├── auth-stack.ts
│   │   ├── frontend-stack.ts
│   │   ├── processing-stack.ts
│   │   ├── shared-layer-stack.ts
│   │   └── storage-stack.ts
│   └── package.json
├── deployment/                    # Identity guard and deployment scripts
├── learning/                      # Reviewed learning documentation
├── project_pic/                   # Reviewed screenshots
│   ├── architecture/              # Planned diagram location
│   └── aws/                       # Planned AWS evidence gallery
├── demo/                          # Planned synthetic test data
├── .github/                       # Review workflows before publication
├── .env.example
├── .gitignore
├── novamind-logo.png
└── README.md
```

Generated Python packages, `node_modules`, virtual environments, private invoice directories, operational backups and CDK assemblies are intentionally excluded from source control.

## 16. Installation and Deployment

### Prerequisites

- Git, Python 3.12, Node.js and npm (use the versions compatible with the project lockfiles).
- AWS CLI v2 and appropriately authorized AWS credentials managed outside the repository.
- AWS CDK tooling and a compatible Docker environment for the Lambda layer build.
- Access to the required Amazon Bedrock models/inference profiles in the target region.
- An explicit AWS budget and a reviewed deployment plan.

### Clone and inspect

```bash
git clone https://github.com/aamir490/Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics.git
cd Use-Case-27-NovaMind-AI-AWS-Invoice-Processing-and-Risk-Analytics
```

For local Python development on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Inspect the per-function `requirements.txt` files and shared layer lockfile before installing dependencies. For frontend and infrastructure dependencies, use the respective `package.json` and retained lockfiles. Run `npm run` inside each package to inspect available scripts; use `npm ci` only where the corresponding lockfile is present and consistent.

### AWS environment and layer preparation

<details>
<summary><strong>Deployment safety and recovery constraints</strong></summary>

The original deployment uses an identity manifest, PowerShell deployment guards and a legacy layer migration path restricted to the original development account and region. The published source is not a turnkey new-account deployment.

1. Review `deployment/target-environments.json` (or its reviewed public example) and the deployment guard tests. Configure a dedicated authorized environment locally; do not publish real credentials.
2. Review `infrastructure/lib/shared-layer-stack.ts` for account-bound legacy asset and retained layer constraints. A fresh-account installation needs a separately reviewed clean-bootstrap path.
3. Inspect `backend/lambdas/shared/build-layer.ps1` and `requirements.layer.lock`. The verified layer build used Docker for Python 3.12 on ARM64. Confirm the required invocation and output path from the script before rebuilding.
4. Configure required application settings using the actual `.env.example`, frontend configuration and CDK context. Do not substitute production endpoints into a public example.
5. Verify the identity locally using the AWS CLI and compare it with the approved deployment target. Do not paste credentials into commands or documentation.

```powershell
aws sts get-caller-identity --profile YOUR_APPROVED_PROFILE --region YOUR_APPROVED_REGION
```

</details>

### Synthesis, deployment and verification

The verified development workflow synthesized CDK templates using an explicit `frontendUrl` context value. Only use a confirmed frontend origin for the intended environment. Do not deploy an assembly from an unknown or mismatched account.

A **reference synthesis command** (replace the placeholder with your approved origin; it is not a fresh-account deployment command):

```powershell
Set-Location infrastructure
npm run synth -- --context frontendUrl=YOUR_APPROVED_FRONTEND_ORIGIN --output cdk.out.review --quiet
```

Review the synthesized stacks, dependency assets, IAM policies, authorization settings and CORS. Prepare CloudFormation change sets, review additions/modifications/replacements, and execute only an approved change set. Verify stack state, Lambda code and shared-layer versions, CORS preflight and authentication before running authenticated synthetic invoice tests.

Exact clean-account bootstrap, deployment-script arguments, local frontend environment variables and test commands should be filled in from the source/runbook after local inspection. They are intentionally not invented here. The previously deployed environment was validated, but a complete clean-account restore has not been demonstrated.

### Resource cleanup

AWS services can incur charges. Preserve source, configuration, reproducible dependency builds, deployment artifacts or instructions and recovery documentation before cleanup. Inspect stack dependencies and retention policies, review deletion scope and obtain explicit approval before destroying any resources. Never remove retained documents or layer assets blindly. No automatic destruction command is provided.

## 17. Testing and Validation

The following results are historical evidence reported during development and deployment, not a guarantee about every future commit or environment.

| Test area | Reported result |
| --- | --- |
| Backend unit tests | 597 passed before the final corrective patches; no final full-suite count established |
| Frontend | TypeScript, ESLint and build passed during the deployment preparation |
| Infrastructure | TypeScript checks and CDK synthesis passed during preparation |
| Store-results correction | Four focused mocked cases passed for missing and classified risk levels |
| Assistant correction | Readable high-risk fallback, safe stop-reason logging and syntax checks passed |
| AWS stacks | Six stacks successfully deployed; corrective API update completed |
| Lambda dependencies | All 11 application functions verified on shared layer V4 after the API correction |
| API security | Unauthenticated invoice, analytics, admin and assistant requests rejected |
| CORS | Tested `/assistant` and `/invoices/uploadurl` preflights passed |
| Live invoice demo | Synthetic GST invoice completed in 9.6 seconds in one observed run |

The synthetic GST demo returned matching displayed subtotal, tax, total and three line calculation checks, but reconciliation remained review-required and risk unassessed. The 9.6-second observation is a single run, not a performance benchmark.

The final full invoice regression, comprehensive live tenant isolation, accuracy evaluation, authenticated assistant retest and clean-account restoration were not established by the available evidence.

## 18. Engineering Challenges

| Challenge | Root cause / design concern | Implemented response |
| --- | --- | --- |
| Unstructured document formats | Invoice layouts and extracted fields vary | Nova-powered extraction plus normalization modules |
| Missing financial evidence | Model output can be incomplete or ambiguous | Evidence-aware review and unassessed risk states |
| Unreconciled GST | Tax components or adjustments may be missing | Deterministic reconciliation and explicit evidence limitations |
| Currency ambiguity | Currency codes and representations vary | Currency normalization and currency-aware analytics |
| Duplicate processing | Asynchronous delivery can repeat work | Idempotency and processing-job lifecycle mechanisms |
| Shared dependencies | Lambda runtime and packaging compatibility | Versioned Python layer and reproducible build inputs |
| DynamoDB write failure | Null `risk_level` was not valid for a string GSI key | Omit the absent index attribute; preserve assessment evidence |
| CORS regression | CDK synthesis omitted the intended frontend origin | Explicit frontend context and template comparison before deployment |
| Incomplete assistant response | Model response validation rejected incomplete output; exact model stop cause unresolved | Readable authorized high-risk fallback and safe stop-reason logging |
| Cloud deployment safety | Cross-stack references and retained resource constraints | Identity safeguards, scoped change sets and post-update verification |

## 19. Demo Invoices

Use synthetic documents only for public demonstrations. No real customer or supplier invoices should be included without the appropriate permission and privacy review.

| Planned file | Purpose | Expected / observed behavior |
| --- | --- | --- |
| `demo/NovaMind_Demo_GST_Invoice.pdf` | Consistent arithmetic and GST evidence | Observed extraction of INR 20,000 subtotal, INR 3,600 GST and INR 23,600 total; review-required and unassessed risk |
| `demo/NovaMind_High_Risk_Demo_Invoice.png` | Deliberate arithmetic discrepancy | Intended to exercise high-risk rules; actual classification requires live verification |

For the GST sample, both extracted GSTINs passed checksum validation; this does not establish that either identifier belongs to a registered taxpayer. All three displayed line calculation checks matched. Use the actual application result rather than a generated mockup.

<!-- Add relative links after copying the reviewed synthetic files to demo/:
[GST sample](demo/NovaMind_Demo_GST_Invoice.pdf) · [Discrepancy sample](demo/NovaMind_High_Risk_Demo_Invoice.png)
-->

## 20. Learning Outcomes

The project demonstrates practical experience across the lifecycle of an AWS Generative AI application:

| Skill area | Demonstrated work |
| --- | --- |
| AWS architecture | Managed compute, storage, identity, API and orchestration services |
| Generative AI engineering | Bedrock inference, structured extraction, tool calling and response handling |
| Responsible AI | Evidence boundaries, human review and safe fallbacks |
| Financial data engineering | Normalization, reconciliation and deterministic risk rules |
| Backend development | Python APIs, persistence, processing tasks and validation |
| Frontend development | React and TypeScript dashboards, invoice views and assistant interface |
| Infrastructure as code | CDK stack design, synthesis and CloudFormation change review |
| DevOps and reliability | Dependency packaging, deployment guards, targeted releases and diagnostics |
| Cloud security | Identity-aware API design, private storage and unauthorized-request verification |

## 21. Limitations and Future Work

**Current limitations**

- Extraction quality depends on document format, image clarity and available evidence; handwritten or complex documents may require additional review.
- AI confidence is not independently calibrated into a guaranteed accuracy metric.
- Financial risk may remain unassessed even when document processing completes successfully.
- GSTIN checksum validation is not verification of legal registration or tax compliance.
- Incomplete model responses can lead to safe tool-result fallbacks instead of generated explanations.
- The current development infrastructure includes account-bound migration safeguards; fresh-account portability and recovery need further validation.
- Full production security, load, disaster-recovery and end-to-end regression certification are outside the demonstrated portfolio scope.

**Possible future enhancements (not claimed as implemented):** larger labeled evaluation sets, improved extraction evidence coverage, authenticated isolation testing, model reliability analysis, performance/load measurement and a clean-account bootstrap and restoration runbook.

> **Disclaimer:** NovaMind AI supports document understanding and financial review. It does not determine fraud, approve payments, certify tax compliance or provide financial or tax advice.


## 🏆 Project Highlights

![AWS Deployment](https://img.shields.io/badge/AWS-Deployment%20Validated-FF9900?style=for-the-badge)
![Backend Tests](https://img.shields.io/badge/Backend-597%20Tests%20Passed-brightgreen?style=for-the-badge)
![Lambda Functions](https://img.shields.io/badge/AWS%20Lambda-11%20Functions-orange?style=for-the-badge)
![CloudFormation](https://img.shields.io/badge/CloudFormation-6%20Stacks-blue?style=for-the-badge)
![Foundation Models](https://img.shields.io/badge/Amazon%20Nova-2%20Models-purple?style=for-the-badge)
![Architecture](https://img.shields.io/badge/Architecture-Serverless-success?style=for-the-badge)

| 🚀 Engineering Achievement | Result |
|---|---|
| AWS Infrastructure | 6 successfully deployed CloudFormation stacks |
| Serverless Backend | 11 AWS Lambda functions |
| AWS Cloud Integration | 14+ AWS services and infrastructure tools |
| Generative AI Models | Amazon Nova 2 Lite and Amazon Nova Micro |
| Backend Testing | 597 unit tests passed before final corrective patches |
| Frontend Validation | TypeScript, ESLint and production build passed |
| Infrastructure as Code | AWS CDK with TypeScript |
| Runtime Environment | Python 3.12 with ARM64 Lambda dependency packaging |
| Invoice Processing | Automated asynchronous processing pipeline |
| Observed Processing Time | 9.6 seconds for one synthetic GST invoice |
| Financial Intelligence | Deterministic risk scoring and financial reconciliation |
| Multi-Currency Support | Separate INR and USD financial analytics |
| Conversational AI | Amazon Bedrock-powered assistant with authorized tool calling |
| Security | Cognito authentication, IAM controls and private encrypted S3 storage |
| Deployment Safety | Reviewed CloudFormation change sets and account identity safeguards |
| Monitoring | Amazon CloudWatch and scheduled job reconciliation |
| Notifications | Automated EventBridge and SNS notification workflow |

> Test results represent verified development milestones. The observed invoice processing time is from a single demonstration, not a performance benchmark.

### 💡 What Makes This Project Different?

NovaMind AI is not just an OCR application or an LLM chatbot. It combines Generative AI, deterministic financial validation, event-driven processing, cloud security, conversational analytics, and infrastructure automation into a unified AWS-powered application.



## 22. Author and Attribution

<div align="center">

### Aamir Imran

**Built By Aamir**

AWS Cloud • Generative AI • Agentic AI • MLOps • DevOps

[![GitHub](https://img.shields.io/badge/GitHub-aamir490-181717?style=for-the-badge&logo=github)](https://github.com/aamir490)
<!-- LinkedIn: insert the confirmed profile URL and uncomment the badge below.
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-0A66C2?style=for-the-badge)](LINKEDIN_PROFILE_URL)
-->

</div>

### Attribution and licensing

This portfolio repository contains work developed from an existing project and subsequently extended. Preserve the original author credits, applicable license terms and third-party notices. Confirm redistribution rights before making the repository public. No new open-source license is asserted by this README.

---

<div align="center">

**NovaMind AI** — Intelligent Invoice Processing & Risk Analytics  
**Built By Aamir**

</div>
