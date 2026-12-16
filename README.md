# PharmaSecure — Genomic Data Protection Prototype

PharmaSecure is a working prototype that shows how sensitive genomic sequencing data can be **validated, pseudonymised, encrypted, stored immutably and audited** before it is used for precision medicine research.

It implements the genomic data protection and audit integrity part of a larger security platform for pharmaceutical R&D, designed for the **EduQual Level 6 Diploma in Artificial Intelligence Operations** (Al Nafi International College, Topic 148).

> Synthetic data only. Educational proof of concept, not a certified clinical system.

---

## Why it matters

A genome cannot be changed like a password. Once it leaks, the damage is permanent and also affects the patient's relatives. Pharmaceutical research also has to prove to regulators that its records were never secretly altered. This prototype addresses both problems: **protect the data** and **prove the evidence is genuine**.

---

## How it works

```mermaid
flowchart LR
    A[Researcher login<br/>Argon2 + role check] --> B[FASTQ validation]
    B --> C[Pseudonymisation]
    C --> D[Upload to Amazon S3<br/>SSE-KMS + Object Lock]
    D --> E[Verify with AWS<br/>encryption, key, lock]
    E --> F[SHA-256 integrity check]
    A -.-> L[(Hash-chained<br/>audit log)]
    B -.-> L
    C -.-> L
    D -.-> L
    L --> V{Integrity check}
    V -- tampering found --> AL[(Permanent<br/>security alert log)]
```

Every step is written to a tamper-evident audit log. A failed integrity check is recorded permanently in a separate alert log, so the evidence of tampering remains even if the attacker later restores the original records.

---

## Security controls implemented

| Control | How it is implemented |
|---|---|
| Authentication | Login with **Argon2** password hashing |
| Role-based access | Only the `researcher` role can upload; denied attempts are logged |
| Input validation | FASTQ structure, DNA characters and sequence/quality length checked |
| Pseudonymisation | Read identifiers replaced before data leaves the local system |
| Encryption in transit | HTTPS/TLS to AWS |
| Encryption at rest | Amazon S3 **SSE-KMS** with a customer-managed key |
| Immutable storage | **S3 Object Lock** on every uploaded object |
| Verified controls | Code asks AWS to confirm encryption, KMS key, lock mode and retention |
| File integrity | **SHA-256** hash before upload compared with the stored object |
| Tamper-evident audit trail | Each record contains the hash of the previous record |
| Full verification | Every tampered record is reported: changed, added, deleted or moved |
| Permanent security alerts | Failed checks stored in a separate hash-chained alert log |
| Secrets management | Accounts and AWS settings kept in a Git-excluded secrets file |

---

## Regulatory alignment

The prototype demonstrates technical controls that these frameworks require. It is not a certified or validated system.

| Framework | Requirement | Supported by |
|---|---|---|
| **FDA 21 CFR Part 11** | Secure access, audit trails, records protected from undetected change | Authentication, role-based access, hash-chained audit log, Object Lock |
| **GxP / ALCOA+** | Data that is attributable, original, accurate and enduring | User and timestamp on every event, integrity checks, immutable storage |
| **UK/EU GDPR** (genetic data, Art. 9) | Pseudonymisation and encryption as safeguards | Pseudonymisation, SSE-KMS, TLS |
| **HIPAA Security Rule** | Access control, audit controls, integrity, transmission security | Login and roles, audit log, SHA-256, TLS |

---

## Demonstration

1. Sign in as a researcher.
2. **Upload** tab: select `data/sample_data_2.fastq` and click *Validate, Protect and Upload*. Each security step and the verification checklist are shown.
3. **Audit log** tab: click *Verify Audit Log Integrity* → the log is intact.
4. Edit any record in `logs/audit.log` (for example `SUCCESS` → `FAILED`) and verify again → every tampered line is reported.
5. Restore the original text and verify again → the log is intact, **but the security alert remains**.

---

## Quick start

```bash
git clone https://github.com/abdul-923/pharmasecure-genomic-prototype.git
cd pharmasecure-genomic-prototype
pip install -r requirements.txt
```

Create `.streamlit/secrets.toml` (never commit it):

```toml
[users.researcher1]
username = "researcher"
password_hash = "<Argon2 hash>"
role = "researcher"

[aws]
region = "<AWS region>"
bucket_name = "<S3 bucket with Object Lock enabled>"
kms_key_arn = "<KMS key ARN>"
```

AWS access comes from an AWS credentials profile or IAM role with permission to write and read objects in the bucket and use the KMS key. Then run:

```bash
streamlit run app/dashboard.py
```

---

## Project structure

```
app/dashboard.py          Streamlit dashboard (Upload and Audit log tabs)
src/auth.py               Authentication
src/validation.py         FASTQ validation
src/pseudonymization.py   Pseudonymisation
src/storage.py            S3 upload, KMS, Object Lock, integrity check
src/audit.py              Audit log, verification, security alerts
data/                     Synthetic FASTQ samples
logs/audit.log            Hash-chained audit log
.streamlit/config.toml    Dashboard theme
```

---

## Scope

| Implemented | Simulated | Design only (in the platform architecture) |
|---|---|---|
| Genomic upload pipeline, pseudonymisation, SSE-KMS, Object Lock, SHA-256 integrity, Argon2 login, role-based access, audit verification, security alerts | Blockchain audit trail (as a SHA-256 hash chain) | Federated learning (PySyft / TensorFlow Federated), GATK and Bioconductor, REDCap / OpenClinica, Hyperledger Fabric, MLOps governance, vaccine cold-chain monitoring, automated regulatory reporting |

---

## Limitations and production path

| Limitation in the prototype | Production approach |
|---|---|
| Pseudonymisation is not anonymisation: DNA can still identify a person | Federated learning so raw genomes stay at each site; strict data access policy |
| Object Lock in Governance mode, one-day retention | Compliance mode with the GxP retention period |
| Runs in `us-east-1` in a lab account | `eu-west-2` (London) for UK/EU data residency |
| A hash chain cannot detect deletion of the last records or a fully recalculated chain | Anchor the latest hash in S3 Object Lock or a Hyperledger Fabric ledger |
| Logs stored locally | Central protected logging (CloudWatch, SIEM) and append-only files |
| Accounts in a secrets file | Identity provider with MFA; AWS Secrets Manager |

---

## Use of AI tools

AI assistants were used for code suggestions, troubleshooting and documentation drafts. The architecture, scope, security decisions, testing and verification were carried out by the author, and all code was reviewed and tested before use.

---

## Author

**Abdullah Shakeel** — EduQual Level 6 Diploma in Artificial Intelligence Operations, Al Nafi International College.

*Developed for educational and demonstration purposes using synthetic genomic data only.*
