# Security and Compliance

## Certifications and compliance
NovaDesk is **SOC 2 Type II** certified and **ISO/IEC 27001:2022** certified. The platform is **GDPR** compliant and processes personal data in line with South Africa's **POPIA**. Enterprise customers can request the latest audit reports under NDA.

## Encryption
Customer data is encrypted at rest using **AES-256** and in transit using **TLS 1.3** (TLS 1.2 is accepted for legacy integrations). Backups are encrypted with the same AES-256 standard.

## Authentication and access
Two-factor authentication (2FA) is available on every plan and can be enforced by workspace admins. **SSO/SAML** and **SCIM** user provisioning are included from the **Scale** plan upward. Role-based access control includes Admin, Team Lead, Agent and Read-only roles. API keys inherit the permissions of the user who created them.

## AI data handling
AI prompts and responses are retained for **30 days** for abuse monitoring and quality checks, and are **not used to train NovaDesk's models** or shared with third parties for training. AI Assist can be disabled workspace-wide at any time.

## Audit logs and retention
Audit logs are retained for **90 days on Starter** and **12 months on Growth, Scale and Enterprise**. After a workspace is cancelled, customer data is retained for **30 days** in read-only mode (so it can be exported), then permanently deleted within 7 days. Encrypted backups are kept for **35 days** and then rotated out.

## Incident response
If a confirmed security breach affects customer data, NovaDesk notifies affected customers **within 72 hours** of confirming the incident, with details of impact and remediation. Service incidents are posted on status.novadesk.example.

## Testing and reporting vulnerabilities
NovaDesk commissions an independent **penetration test annually**. Security researchers can report issues through the bug bounty programme by emailing **security@novadesk.example**. NovaDesk does not pursue legal action against good-faith researchers who follow the disclosure policy.

## Subprocessors
Current subprocessors include **Amazon Web Services** (hosting), **Stripe** (payments), **Twilio** (SMS and WhatsApp delivery) and **SendGrid** (transactional email). The current list is published at novadesk.example/subprocessors and customers receive 30 days' notice before a new subprocessor is added.
