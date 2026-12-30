# SmartDocs – AI-Powered Invoice Verification System

## 1. Project Overview

SmartDocs is a web-based invoice verification system designed to extract important information from supplier invoices and identify possible errors before approval.

The system uses OCR technology and Python-based validation rules to extract invoice details, verify calculations, identify missing information, and detect duplicate invoices.

Invoices that contain errors or incomplete information are flagged for human review.

## 2. Problem Statement

Manual invoice verification can be time-consuming and may lead to errors.

SmartDocs helps simplify this process by automatically extracting invoice information and checking important details such as invoice numbers, dates, subtotal, GST amounts, and total values.

## 3. Technologies Used

- **Programming Language:** Python
- **Backend:** Flask
- **Frontend:** HTML, CSS
- **Database:** SQLite
- **PDF Text Extraction:** PyMuPDF
- **OCR:** Tesseract OCR
- **Image Processing:** Pillow
- **Development Assistance:** ChatGPT

## 4. Key Features

- Upload invoices in PDF, PNG, JPG, and JPEG formats.
- Extract vendor name and invoice number.
- Extract invoice date and due date.
- Extract subtotal, CGST, SGST, IGST, and invoice total.
- Extract invoice line items, quantities, unit prices, and amounts.
- Validate invoice calculations.
- Identify missing or incorrect information.
- Detect duplicate invoices.
- Display verification results.
- Store invoice records in an SQLite database.
- Flag suspicious or incomplete invoices for human review.

## 5. How the System Works

1. The user uploads an invoice.
2. The system reads PDF text or uses OCR for image-based invoices.
3. Extracted text is processed using Python extraction logic.
4. Important invoice details and line items are identified.
5. Validation rules check invoice totals and missing information.
6. The system checks whether the invoice is a duplicate.
7. Based on the validation results, the invoice is classified as:
   - Safe to approve
   - Needs human review
8. Invoice information and verification status are stored in SQLite.

## 6. Installation and Setup

### Prerequisites

- Python installed
- Tesseract OCR installed
- Required Python libraries

### Install Dependencies

```bash
pip install Flask PyMuPDF pytesseract Pillow
```

### Tesseract Configuration

Install Tesseract OCR and configure its executable path in the Python application.

Example Windows path:

```python
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
```

### Run the Application

Open the project folder in a terminal and execute:

```bash
python app.py
```

Open the application in your browser:

```text
http://127.0.0.1:5000/
```

## 7. Project Structure

```text
SmartDocs-Invoice-Verification/
│
├── templates/
│   ├── index.html
│   └── result.html
│
├── test_evidence/
│   ├── invoice_5_result.png
│   ├── invoice_5_scanned.pdf
│   └── verification_log.txt
│
├── .gitignore
├── README.md
└── app.py
```
Note: result.html is an additional template and is not currently used in the active application flow.

## 8. Testing and Verification

The application was tested using six invoice scenarios.

| Test | Scenario | Result |
|---|---|---|
| 1 | Normal GST invoice | Extraction verified |
| 2 | Multiple line items | Passed |
| 3 | Missing vendor details | Human review |
| 4 | Incorrect invoice total | Human review |
| 5 | Scanned invoice | OCR limitation identified; human review |
| 6 | Duplicate invoice | Passed |

### Important Test Observations

- Missing vendor information was identified.
- Incorrect invoice totals were flagged.
- Duplicate invoices were detected successfully.
- Multiple line items were extracted correctly in the tested sample.
- The scanned invoice test showed OCR limitations with table formatting and financial values.

## 9. Limitations

- OCR accuracy may vary depending on image quality, fonts, and table formatting.
- Some complex invoice layouts may require manual verification.
- Vendor and line-item extraction may not work perfectly for every invoice format.
- Human review is required when important information is missing or calculations do not match.

## 10. Future Enhancements

- Improve OCR accuracy for complex scanned invoices.
- Support more invoice formats and layouts.
- Improve vendor and line-item extraction.
- Add advanced invoice analytics and reporting.
- Introduce AI-based document understanding.

## 11. Conclusion

SmartDocs simplifies invoice verification by combining document extraction, OCR, automated validation, and duplicate detection.

It helps identify potential invoice errors and highlights invoices that require human verification, supporting a more reliable invoice approval process.
