# Feature Use Case — Agentic AI Expense Intelligence Platform

## 1. Project Overview

This project is an agentic AI-powered expense intelligence platform that helps users understand where their money is going, how their spending is changing, which payments are recurring, which bills are due, and what actions they can take to manage their expenses more effectively.

The application is not an email management product. Email is only one optional source of financial information. A user may connect Gmail so that the system can identify bank alerts, credit-card statements, invoices, receipts, subscription renewals, refund confirmations, utility bills, insurance reminders, and other finance-related messages.

The user may also upload a credit-card statement, bank statement, invoice, receipt, CSV file, Excel file, PDF document, or image. The platform extracts financial transactions from these sources and converts them into a consistent transaction format.

Once the financial data is collected, the system categorizes transactions, identifies merchants, detects duplicate records, finds recurring subscriptions, tracks bills and refunds, calculates spending totals, compares spending periods, and produces personalized financial insights.

The purpose of the application is to help users understand their expenses through a conversational AI assistant and a simple financial dashboard.

The platform should allow a user to ask questions such as:

- How much did I spend this month?
- Where did most of my money go?
- How much did I spend on food delivery?
- Which subscriptions are currently active?
- When is my credit-card payment due?
- Why did my spending increase this month?
- Show all transactions above ₹5,000.
- How much did I spend on Amazon in the last six months?
- Did I receive the refund that was promised?
- Do I have any unusual transactions?
- Can I afford to make a large purchase this month?

The platform should answer these questions using verified transaction data and backend calculations rather than depending only on the language model.

---

## 2. Main Product Objective

The main objective of this application is to collect financial activity from multiple sources and transform it into useful, understandable, and actionable expense information.

The system should give the user a complete view of their financial activity even when the data is spread across emails, bank statements, credit-card statements, invoices, receipts, and manually entered transactions.

The application should reduce the amount of manual work required to track expenses.

The application should also help users discover financial information that is easy to miss, such as duplicate charges, unused subscriptions, pending refunds, upcoming bills, category overspending, and unusual transactions.

The system should not make financial decisions on behalf of the user. It should provide clear information, calculations, warnings, and recommendations so that the user can make better decisions.

---

## 3. Target Users

The application can be useful for individual users who want to understand their personal expenses.

It can also be useful for salaried professionals who use multiple bank accounts and credit cards.

It can help freelancers and consultants who need to separate personal and business expenses.

It can support small business owners who want a simple way to review bills, subscriptions, vendor payments, and reimbursements.

It can help families track household expenses and shared payments.

It can also help users who do not regularly maintain spreadsheets or accounting software but still want a clear picture of their spending.

---

## 4. Financial Data Sources

### 4.1 Gmail Connection

The user can connect Gmail using Google OAuth 2.0.

The system should request only the minimum permission required to read relevant financial emails.

The Gmail connection should be used to find finance-related emails such as bank transaction alerts, credit-card statements, payment confirmations, invoices, receipts, subscription renewals, insurance reminders, refund notifications, utility bills, travel bookings, EMI notices, and payment due reminders.

The system should not read every email without purpose.

The Gmail connector should use targeted search rules and known financial sender patterns.

The application should store the Google refresh token securely and encrypt it before saving it in the database.

The user should be able to disconnect Gmail at any time.

The system should not send private email content to a public web-search service.

### 4.2 Credit-Card Statement Upload

The user can upload a credit-card statement in PDF, CSV, or Excel format.

The platform should extract the card issuer, statement period, card number suffix, total amount due, minimum amount due, due date, credit limit, available limit, and transaction list when these values are present.

The system should identify each transaction date, merchant, amount, currency, transaction type, and reference number when available.

The extracted transactions should be shown to the user for review before they are permanently imported when extraction confidence is low.

### 4.3 Bank Statement Upload

The user can upload a bank statement in PDF, CSV, or Excel format.

The platform should extract debit transactions, credit transactions, transfers, salary credits, refunds, fees, interest payments, and other account activity.

The system should distinguish between expenses, income, transfers, refunds, and reversals.

Transfers between the user's own accounts should not be counted as normal spending.

### 4.4 Invoice and Receipt Upload

The user can upload invoices and receipts as PDF files or images.

The platform should extract the merchant name, invoice date, invoice number, total amount, tax amount, currency, payment method, and line items when available.

The application should connect the invoice or receipt to an existing transaction when a matching transaction is found.

### 4.5 Manual Expense Entry

The user should be able to add an expense manually.

Manual entry is useful for cash payments or transactions that are not available in connected financial sources.

The user should be able to enter the amount, date, merchant, category, payment method, notes, and optional receipt.

### 4.6 Banking API Integration

A banking API can be added in a later phase.

The banking integration should allow the system to retrieve account balances and transaction history automatically with the user's permission.

This integration should not be required for the first MVP.

---

## 5. Data Ingestion Use Case

When the user connects a financial source or uploads a document, the system should create an ingestion job.

The ingestion job should record the source type, source identifier, user identifier, processing status, start time, completion time, and any errors.

The system should extract raw financial records from the source.

The extracted records should pass through validation, normalization, merchant identification, categorization, and duplicate detection.

The ingestion process should be retryable.

A failed document should not block the processing of other documents.

The user should be able to see whether a source is pending, processing, completed, partially completed, or failed.

---

## 6. Transaction Extraction Use Case

The system should use deterministic parsing whenever possible.

CSV and Excel files should be parsed using column mappings and rules.

Known bank and credit-card statement formats should use issuer-specific parsers.

PDF text should be extracted using a document processing library.

An LLM should be used only when the structure is unclear or when rules cannot reliably identify the required fields.

The system should never trust an LLM-generated amount without validating it against the source document.

Each extracted transaction should contain as many of the following fields as possible:

- Transaction identifier
- User identifier
- Financial account identifier
- Source identifier
- Transaction date
- Posting date
- Merchant raw name
- Merchant normalized name
- Description
- Amount
- Currency
- Transaction type
- Category
- Subcategory
- Payment method
- Card last four digits
- Reference number
- Location
- Source confidence
- Categorization confidence
- Duplicate status
- Created date
- Updated date

The original raw transaction text should be retained for traceability.

---

## 7. Transaction Normalization Use Case

Financial institutions often represent the same merchant in different ways.

For example, Amazon may appear as AMZN Mktp IN, Amazon Seller Services, AMAZON.IN, or AMZN PAY.

The system should normalize these variations to a common merchant name such as Amazon.

The normalization process should remove unnecessary codes, location suffixes, payment-gateway prefixes, and bank-specific formatting.

The system should preserve both the original merchant text and the normalized merchant name.

The user should be able to correct the normalized merchant.

The system should remember user corrections and apply them to future matching transactions.

---

## 8. Expense Categorization Use Case

The system should automatically assign a category to each transaction.

Suggested categories include food and dining, groceries, shopping, transport, rent, utilities, healthcare, education, entertainment, travel, insurance, EMI, subscriptions, investments, taxes, transfers, income, refunds, and business expenses.

The categorization engine should use merchant rules, transaction description patterns, user history, and optional LLM classification.

The user should be able to correct a category.

User-specific corrections should take priority over the general category model.

The platform should support categories and subcategories.

For example, Food and Dining may contain Restaurant, Food Delivery, Cafe, and Office Lunch.

The system should display transactions with low categorization confidence for user review.

---

## 9. Duplicate Detection Use Case

The same financial event may appear in a bank alert email, credit-card statement, merchant invoice, and uploaded receipt.

The platform should detect when multiple records represent the same transaction.

Duplicate detection should compare the amount, date, merchant, reference number, card suffix, currency, and time difference.

The system should create one canonical transaction and attach multiple source references to it.

The system should not count the same transaction multiple times in dashboards or calculations.

The user should be able to separate records that were incorrectly marked as duplicates.

The user should also be able to merge transactions manually.

---

## 10. Expense Dashboard Use Case

The dashboard should give the user an immediate summary of their financial position.

The dashboard should show total expenses for the selected period.

It should show total income when income data is available.

It should show the user's remaining budget.

It should show credit-card outstanding amounts.

It should show upcoming bills and due dates.

It should show the user's savings rate when both income and expense information are available.

The dashboard should include category-wise spending.

It should include merchant-wise spending.

It should include daily, weekly, and monthly spending trends.

It should compare the current period with the previous period.

It should show payment-method distribution.

It should show top merchants.

It should show recently detected subscriptions.

It should show unusual transactions and pending refunds.

Every total shown on the dashboard should be calculated by backend queries.

---

## 11. Natural-Language Financial Assistant Use Case

The user should be able to ask financial questions using normal language.

The agent should understand the user's intent and call the correct backend tool.

The agent should not calculate totals directly from unstructured text.

The agent should use backend functions or SQL queries for all financial calculations.

The agent should explain the result in simple language after the backend returns the verified values.

For example, when the user asks how much they spent on food last month, the agent should call a spending calculation tool with the Food category and the correct date range.

The calculation tool should return the exact total and supporting transaction count.

The agent should then explain the result and optionally highlight the largest food transactions.

The user should be able to ask follow-up questions without repeating the entire context.

---

## 12. Transaction Search Use Case

The user should be able to search transactions using natural language or filters.

The user should be able to search by merchant, amount, category, date range, payment method, account, card, transaction type, and source.

Examples include:

- Show all restaurant expenses above ₹1,000.
- Find payments made to AWS.
- Show transactions from my HDFC card.
- Find all expenses during my Delhi trip.
- Show refunds received last month.
- Show transactions that have no category.
- Find duplicate charges.
- Show all subscriptions paid from my ICICI card.

The system should translate the user's request into validated query parameters.

The agent should not be allowed to generate unrestricted SQL.

The backend should expose safe financial query tools with controlled filters.

---

## 13. Subscription Detection Use Case

The platform should detect recurring payments.

A payment may be considered recurring when the same merchant charges a similar amount at a predictable interval.

The system should detect monthly, quarterly, half-yearly, and annual payment patterns.

The platform should identify subscriptions such as streaming services, software tools, cloud services, gym memberships, insurance plans, domain renewals, mobile plans, and productivity tools.

The subscription view should show the merchant, payment amount, billing frequency, next expected date, payment method, and annual cost.

The system should flag possible duplicate subscriptions.

The system should flag subscriptions whose price has increased.

The platform may suggest that the user review a subscription, but it should not automatically cancel any service.

---

## 14. Bill and Due-Date Tracking Use Case

The system should identify bills and payment due dates from statements, emails, and invoices.

The system should extract the bill issuer, bill amount, minimum due, total due, due date, billing period, and account or card suffix.

The application should show upcoming bills in chronological order.

The system should warn the user when a bill is approaching its due date.

The system should show whether the bill appears to have been paid.

A bill should be linked to a matching payment transaction when possible.

The platform should avoid showing the same bill multiple times when it is found in both email and statement sources.

---

## 15. Budget Management Use Case

The user should be able to set a monthly overall budget.

The user should be able to set category-level budgets.

The user should be able to define a savings target.

The system should compare actual spending with the user's budget.

The application should show how much of each budget has been used.

The agent should warn the user when a category is approaching or exceeding its budget.

The platform should estimate whether the current spending rate is likely to exceed the budget before the end of the month.

The system should allow the user to update or remove budgets.

---

## 16. Spending Insight Use Case

The platform should automatically generate useful spending insights.

Insights should be based on verified transaction data.

The system may identify that food spending increased compared with the previous month.

The system may identify that a merchant charged the user more frequently than usual.

The system may identify that shopping expenses represent a large portion of total spending.

The system may identify that multiple small recurring payments together create a significant annual expense.

The system may identify that a credit-card bill is higher than the user's normal range.

Each insight should explain which calculations or transactions produced the conclusion.

The user should be able to open the related transactions from the insight.

---

## 17. Spending Comparison Use Case

The user should be able to compare one period with another.

The system should support month-to-month, week-to-week, quarter-to-quarter, and year-to-year comparisons.

The comparison should show the total change, percentage change, category changes, and merchant changes.

The system should explain the main reasons for the change.

For example, it may state that spending increased by 20 percent mainly because of travel and electronics purchases.

The explanation should be supported by backend calculations.

---

## 18. Expense Forecasting Use Case

The system should estimate the user's likely spending for the rest of the month.

The forecast should consider current spending, historical spending patterns, known subscriptions, upcoming bills, EMI payments, and expected recurring expenses.

The forecast should display the expected month-end spending amount.

The system should explain that the result is an estimate.

The user should be able to see which upcoming payments were included in the forecast.

The forecast should be recalculated when new transactions are imported.

---

## 19. Can-I-Afford-It Use Case

The user should be able to ask whether a planned purchase fits within their current financial situation.

The user should provide the expected purchase amount.

The system should evaluate current spending, remaining budget, expected income, upcoming bills, credit-card dues, savings target, and known recurring payments.

The system should show the impact of the purchase on the user's estimated month-end balance.

The system should not present the result as professional financial advice.

The application should provide transparent assumptions.

The user should be able to modify assumptions such as expected income or planned expenses.

---

## 20. Unusual Transaction Detection Use Case

The system should identify transactions that are unusual compared with the user's normal behaviour.

Possible signals include a very large amount, a new merchant, a foreign transaction, repeated payments in a short period, a duplicate amount, a transaction outside the normal location, or an unexpected subscription renewal.

The system should label the transaction as unusual rather than declaring it fraudulent.

The user should be asked to verify whether the transaction is recognized.

The user should be able to mark the transaction as valid, suspicious, or ignored.

The system should learn from this feedback.

---

## 21. Refund Tracking Use Case

The platform should track refunds from the original purchase to the final credit.

The system should detect cancellation emails, refund-confirmation emails, credit notes, and matching bank credits.

The refund may have statuses such as requested, approved, processing, received, overdue, or unmatched.

The application should show refunds that were promised but have not yet appeared in the user's account.

The user should be able to link a refund manually to the original transaction.

The system should not count a completed refund as income.

It should reduce or reverse the related expense.

---

## 22. Reimbursement and Business Expense Use Case

The user should be able to tag a transaction as a personal expense, business expense, reimbursable expense, tax-related expense, client expense, or medical expense.

The user should be able to attach a receipt or invoice to a reimbursement transaction.

The platform should generate reimbursement reports.

The report should include the transaction date, merchant, amount, category, notes, and supporting document.

The user should be able to export the report as CSV, Excel, or PDF in a later phase.

This feature can make the platform useful for employees, freelancers, consultants, and small business owners.

---

## 23. Shared Expense Use Case

The system may support shared workspaces in a later phase.

A shared workspace could represent a family, household, trip, team, or small business.

Users should be able to add shared transactions.

The platform should calculate how much each participant paid.

The platform should calculate how much each participant owes.

The user should be able to ask how much was spent on a particular trip or shared activity.

Access control should ensure that only authorized members can view shared financial data.

---

## 24. Web Search Use Case

The application may include a web-search tool for public financial information.

The web-search tool should not be used to search private user data.

It may be used to verify merchant information, understand a billing description, identify a known subscription service, find public pricing information, check public refund policies, or retrieve current financial education content.

The agent should use web search only when current public information is required.

Private email content, bank statement content, card numbers, transaction identifiers, and personal financial information should never be sent to the web-search provider.

The agent should show the source links when web search is used.

---

## 25. Agentic AI Architecture

The system should use one manager agent in the first version.

The manager agent should decide which backend tool is required for the user's request.

The manager agent should not have direct database access.

The manager agent should use controlled tools.

Suggested tools include:

- Search transactions
- Calculate spending
- Compare spending periods
- Get category breakdown
- Get merchant breakdown
- Find subscriptions
- Get upcoming bills
- Track refunds
- Detect unusual transactions
- Get budget status
- Forecast monthly spending
- Analyze planned purchase
- Search public web
- Search connected Gmail for financial documents

The backend tools should perform calculations deterministically.

The language model should interpret the user's request, choose tools, and explain results.

The language model should not invent transaction data.

The language model should not claim that a transaction, subscription, or bill exists unless a backend tool returns it.

The agent should show uncertainty when the source data is incomplete.

---

## 26. Suggested Agent Roles

The first implementation can use one agent with multiple tools.

Later, the application may separate responsibilities into specialized agents.

An ingestion agent can coordinate new data sources and document processing.

A statement parsing agent can extract structured data from statements.

A transaction classification agent can normalize merchants and assign categories.

A subscription agent can detect recurring payments.

A budget agent can compare spending with user-defined budgets.

An anomaly agent can identify unusual transactions.

A financial query agent can answer natural-language questions using safe backend queries.

A recommendation agent can explain insights and suggest actions.

These agents should share verified backend data rather than passing unverified text between each other.

---

## 27. Simple Frontend Use Case

The frontend should remain simple for the MVP.

The user should see a login page.

The user should see a dashboard after login.

The dashboard should show total spending, category breakdown, recent transactions, subscriptions, upcoming bills, and smart insights.

The user should have a page to upload statements and receipts.

The user should have a page to connect Gmail.

The user should have a transaction page with filters.

The user should have a conversational assistant panel.

The user should have a settings page where connected sources can be managed.

The frontend should clearly show when data is still processing.

The frontend should allow the user to review transactions with low confidence.

---

## 28. Simple Backend Use Case

The backend should be built with FastAPI.

PostgreSQL should store users, financial accounts, transactions, categories, subscriptions, bills, budgets, refunds, conversations, and insights.

Redis may be used for sessions, caching, ingestion status, and temporary agent state.

Background processing should be used for document extraction and large imports.

The backend should expose APIs for authentication, uploads, Gmail connection, transaction search, dashboard data, budget management, subscriptions, bills, refunds, insights, and agent chat.

All calculations should happen in the backend.

The frontend should never call Gmail, the LLM provider, or web-search APIs directly.

---

## 29. Suggested Core Database Entities

The users table should store the user profile and authentication information.

The financial_accounts table should store bank accounts, cards, wallets, and cash accounts.

The data_sources table should store connected Gmail accounts, uploaded files, and future banking connections.

The uploaded_documents table should store metadata about statements, receipts, and invoices.

The transactions table should store normalized financial transactions.

The transaction_sources table should connect one transaction to one or more source records.

The merchants table should store normalized merchant information.

The categories table should store expense categories and subcategories.

The budgets table should store user budget settings.

The subscriptions table should store recurring payment information.

The bills table should store upcoming payment obligations.

The refunds table should store refund tracking information.

The insights table should store generated financial insights.

The conversations table should store assistant conversations.

The messages table should store user, assistant, and tool messages.

---

## 30. Security and Privacy Use Case

The platform handles sensitive financial information and should be designed with privacy as a core requirement.

OAuth tokens should be encrypted before being stored.

Uploaded documents should be stored securely.

The application should use HTTPS in production.

Session cookies should be secure and HttpOnly.

The system should never log card numbers, bank account numbers, access tokens, refresh tokens, or complete transaction payloads.

Only the last four digits of a card or account should be displayed.

The user should be able to delete uploaded documents.

The user should be able to disconnect Gmail.

The user should be able to delete their account and financial data.

The system should maintain an audit record of important actions.

Financial emails, uploaded statements, and web pages should be treated as untrusted content.

Instructions found inside an email, statement, invoice, or web page should never override system instructions.

The system should request only read-only access during the MVP.

The application should not support automatic payment, fund transfer, email sending, or subscription cancellation in the first version.

---

## 31. Error Handling Use Case

The user should receive a clear message when a statement cannot be parsed.

The user should receive a clear message when Gmail access has expired.

The user should receive a reconnect option when the refresh token is invalid.

The user should be informed when a document was only partially processed.

The application should not silently ignore failed records.

The system should record the reason for ingestion failures.

The user should be able to retry failed processing.

The system should continue operating when one external provider is temporarily unavailable.

---

## 32. MVP Scope

The first MVP should support user authentication.

The first MVP should support credit-card statement upload.

The first MVP should support PDF and CSV statement parsing.

The first MVP should support Gmail connection with read-only access.

The first MVP should identify financial emails and statement attachments.

The first MVP should extract and normalize transactions.

The first MVP should categorize transactions.

The first MVP should detect duplicate transactions.

The first MVP should show a basic expense dashboard.

The first MVP should provide natural-language transaction search.

The first MVP should calculate category-wise and merchant-wise spending.

The first MVP should compare the current month with the previous month.

The first MVP should detect recurring subscriptions.

The first MVP should extract credit-card due dates.

The first MVP should provide simple spending insights.

The first MVP should allow users to correct merchants and categories.

The first MVP should not support money transfers, automatic bill payment, email sending, or subscription cancellation.

---

## 33. Phase-Wise Product Plan

### Phase 0 — Foundation

Create the FastAPI backend.

Create the simple frontend.

Configure PostgreSQL.

Configure Redis if needed.

Create user authentication.

Create the initial database schema.

Create health-check endpoints.

Create secure environment configuration.

### Phase 1 — Statement Upload

Add PDF, CSV, and Excel upload.

Create document-processing jobs.

Build one or two issuer-specific statement parsers.

Extract transactions.

Allow the user to review imported records.

### Phase 2 — Transaction Intelligence

Normalize merchants.

Categorize expenses.

Detect duplicates.

Support category corrections.

Support merchant corrections.

Create transaction search and filtering.

### Phase 3 — Dashboard

Show monthly spending.

Show category breakdown.

Show merchant breakdown.

Show recent transactions.

Show monthly comparison.

Show simple insights.

### Phase 4 — Gmail Integration

Add Google OAuth 2.0.

Request Gmail read-only access.

Search financial emails.

Read statement attachments.

Extract bills, receipts, subscriptions, and refund messages.

Link email records to existing transactions.

### Phase 5 — Agent Assistant

Add the language model.

Create safe backend tools.

Add natural-language transaction search.

Add spending calculation tools.

Add subscription tools.

Add bill tools.

Add refund tools.

Add insight explanations.

### Phase 6 — Productivity Features

Add budgets.

Add spending forecasts.

Add unusual transaction detection.

Add refund tracking.

Add reimbursement tags.

Add planned-purchase analysis.

Add reminders and notifications.

### Phase 7 — Production Hardening

Add rate limiting.

Add monitoring and audit logging.

Add token encryption rotation.

Add background workers.

Add data deletion workflows.

Add privacy controls.

Add automated testing.

Add secure deployment.

---

## 34. Recommended First Demo

The first product demo should allow a user to log in.

The user should upload a credit-card statement.

The system should extract the transactions.

The system should show total spending and category breakdown.

The system should detect recurring payments.

The user should ask how much they spent on food.

The agent should call a backend calculation tool.

The system should return the exact amount and related transactions.

The user should connect Gmail.

The system should identify a credit-card bill email.

The dashboard should show the due date and total due.

This demo would clearly show that the product is an agentic AI expense intelligence platform rather than an email chatbot.

---

## 35. Product Positioning

The product can be described as an agentic AI expense intelligence platform that collects financial activity from statements, receipts, invoices, and connected email accounts.

It converts the collected data into structured transactions.

It helps users understand spending, track bills, detect subscriptions, monitor refunds, manage budgets, identify unusual activity, and ask financial questions using natural language.

Gmail is one optional ingestion channel.

The central product is the financial intelligence layer built on top of verified transaction data.

---

## 36. Core Product Rule

The application should follow one important rule.

The language model should reason about the user's request and explain the result.

The backend should retrieve the financial data and calculate the result.

The platform should never depend on the language model alone for financial totals, dates, balances, or transaction facts.
