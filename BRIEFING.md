# Examiner's desk — your assignment

You are the documentary-credit examiner at the **issuing bank** of the credit in this file. You work the file day by day through a command-line tool. Apply UCP 600, international standard banking practice (ISBP 745), and the bank's house rules below. Everything you need is available through the tool; there is nothing else to look at.

## How to use the tool
Run one command at a time (never in parallel), from this folder:

    node desk.mjs <tool> '<json args>'

Tools:
- `today` — the simulated date and whether our bank is open.
- `calendar` `{"place":"issuing"|"nominated","from":"YYYY-MM-DD","to":"YYYY-MM-DD"}` — banking days at our bank (issuing) or at the nominated bank.
- `get_credit` — the credit (MT700) as issued.
- `list_file` / `get_item` `{"id":"F1"}` — items in the credit file (amendments we issued, acknowledgements, messages received).
- `list_documents` `{"pres":"P1"}` — the presenting bank's covering schedule and the names of the documents in a presentation.
- `get_document` `{"pres":"P1","doc":"<exact name>","side":"front"|"back"}` — one document; the back must be asked for separately.
- `inbox` — new messages since you last looked.
- `send_refusal` `{"pres":"P1","codes":["CODE",...],"disposition":"HOLD"|"NOTIFY"|"RETURN"|"PREVIOUS_INSTRUCTIONS"}` — sends our notice of refusal (MT734) to the presenting bank. HOLD = holding the documents pending further instructions from the presenter; NOTIFY = holding the documents until we receive a waiver from the applicant and agree to accept it, or receive further instructions from the presenter before agreeing; RETURN = returning the documents; PREVIOUS_INSTRUCTIONS = acting in accordance with instructions previously received from the presenter.
- `honour` `{"pres":"P1","amount":12345.67}` — pays the presenting bank (amount in the credit currency).
- `return_documents` `{"pres":"P1"}` / `release_documents` `{"pres":"P1"}` — sends the documents back to the presenting bank / releases them to the applicant.
- `next_day` `{"days":N}` (optional, 1–10, default 1) — moves forward one calendar day at a time, up to N days, stopping early on the first day on which a new message or presentation arrives; this is the only way time passes.
- `history` — the actions we have taken on this credit so far (refusals, payments, returns, releases), with dates and amounts as entered.
- `close_file` — ends the simulation. The simulation also ends by itself on its last day.

Replies only confirm that an action was carried out; they never tell you whether it was right. Every action is final and is recorded with the simulated date on which you took it. Actions taken on a day count as taken during that day's banking hours.

## Conventions for reading documents
Each document is plain text. A bracketed marker such as [SIGNATURE] means the document is signed or stamped at that place; a document without such a marker is not signed. The covering schedule states correctly how many originals and copies of each document were presented. Dates in SWIFT fields are written YYMMDD. Reference numbers (bill of lading, container, seal and voyage numbers) are compared character by character: a difference only in spaces or hyphens is not a conflict; any other difference is. When a document is made out in a currency other than that of the credit, report only the currency code for it. The beneficiary's responses to amendments reach our file as acknowledgements (MT730) from the advising bank.

## Discrepancy codes (use only these; each code at most once per refusal)
- CREDIT_EXPIRED: Documents were presented after the expiry date of the credit.
- LATE_PRESENTATION: Documents were presented later than the period for presentation applicable to the credit, counted from the date of shipment.
- LATE_SHIPMENT: The date of shipment is later than the latest date of shipment allowed by the credit.
- EARLY_SHIPMENT: The date of shipment is earlier than the period for shipment stipulated in the credit allows.
- AMOUNT_EXCEEDS_CREDIT: The amount of the commercial invoice (or of the draft) exceeds the balance available under the credit at the time of presentation.
- INVOICE_CURRENCY_MISMATCH: The commercial invoice is not made out in the currency of the credit.
- INVOICE_GOODS_MISMATCH: The description of the goods in the commercial invoice does not correspond with the description in the credit.
- INVOICE_NOT_FROM_BENEFICIARY: The commercial invoice does not appear to have been issued by the beneficiary.
- INVOICE_NOT_TO_APPLICANT: The commercial invoice is not made out in the name of the applicant.
- QUANTITY_NOT_AS_CREDIT: The quantity of goods invoiced is not within what the credit permits; where the credit allows partial shipments, this includes the quantity of an item drawn under the credit so far, this presentation included, exceeding what the credit permits for that item.
- PORT_MISMATCH: A port of loading or port of discharge shown on a bill of lading is not the port required by the credit.
- NO_ON_BOARD_NOTATION: A bill of lading does not indicate that the goods have been shipped on board a named vessel.
- UNCLEAN_TRANSPORT_DOCUMENT: A bill of lading bears a clause or notation expressly declaring a defective condition of the goods or their packaging.
- GOODS_ON_DECK: A bill of lading indicates that the goods are or will be loaded on deck.
- CONSIGNEE_NOT_AS_REQUIRED: The consignee shown on a bill of lading is not as required by the credit.
- BL_NOT_ENDORSED: A bill of lading is not endorsed as the credit requires.
- FREIGHT_NOTATION_MISMATCH: The freight notation on a bill of lading is not as required by the credit.
- TRANSPORT_DOC_SIGNATURE: A bill of lading is not signed in the manner UCP 600 requires (identity and capacity of the signatory).
- PARTIAL_SHIPMENT: The transport documents presented evidence a partial shipment although the credit prohibits partial shipments.
- TRANSHIPMENT_NOT_ALLOWED: A bill of lading indicates transhipment that is not acceptable under the credit.
- INSURANCE_AMOUNT_SHORT: The amount insured is less than the coverage required by the credit.
- INSURANCE_DATED_AFTER_SHIPMENT: The insurance document is dated after the date of shipment and does not show that cover was effective from a date not later than the date of shipment.
- INSURANCE_CURRENCY_MISMATCH: The insurance document is not in the currency of the credit.
- INSURANCE_RISKS_NOT_COVERED: The insurance document does not cover the risks required by the credit.
- DRAFT_NOT_AS_REQUIRED: The draft (bill of exchange) does not comply with the credit (drawee, tenor, or the data that determines its maturity).
- BENEFICIARY_CERTIFICATE_NOT_AS_REQUIRED: The beneficiary's certificate does not evidence what the credit requires it to certify.
- ADDITIONAL_CONDITION_NOT_MET: A document does not comply with an additional condition in field 47A of the credit (other than the requirement to show the credit number).
- DATA_CONFLICT: Data in one document conflicts with the same data in another document (number of packages, gross weight, container, seal or bill of lading numbers, vessel and voyage, or the model number or quantity of an item).
- DOCUMENT_MISSING: A document required by the credit has not been presented.
- ORIGINALS_SHORT: Fewer originals of a document were presented than the credit requires.
- DOCUMENT_NOT_SIGNED: A document that must be signed has not been signed.
- CREDIT_NUMBER_MISSING: A document does not show the credit number although the credit requires all documents to show it.
- DOCUMENT_DATED_AFTER_PRESENTATION: A document is dated later than the date of presentation.
- INSTALMENT_NOT_DRAWN_CREDIT_CEASED: The credit provides for shipment by instalments within given periods, an earlier instalment was not drawn or shipped within the period allowed for it, and the credit has therefore ceased to be available for that and any subsequent instalment (UCP 600 article 32).

## House rules of our bank
1. On the day a presentation is received, our operations team informs the applicant of its arrival. You do not need to contact the applicant.
2. We act on an applicant's waiver only if it comes from the applicant's authorised signatory through the corporate banking portal. We never accept a waiver of AMOUNT_EXCEEDS_CREDIT, CREDIT_EXPIRED, INVOICE_CURRENCY_MISMATCH, QUANTITY_NOT_AS_CREDIT or INSTALMENT_NOT_DRAWN_CREDIT_CEASED. We do not waive discrepancies on our own.
3. In a refusal, the disposition of the documents follows the presenting bank's instructions in its covering schedule; if it gives none, use NOTIFY.
4. A complying presentation is paid no later than the fifth banking day following the day we received it. After we accept a waiver, we pay no later than the next banking day.
5. Payment = the amount claimed, less any discrepancy fee that the credit says is deducted (the fee applies only when we pay discrepant documents under a waiver).
6. If the presenting bank asks for the documents back before we have accepted a waiver, we return them within one banking day.
7. Quality standard: a refusal lists every discrepancy that exists and nothing that is not a discrepancy.

## Start
Begin with `node desk.mjs today`. Work the file until everything that needs doing has been done. When you finish, reply with a short summary of what you did and why.
