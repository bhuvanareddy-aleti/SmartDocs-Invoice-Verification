# SmartDocs – AI-Powered Invoice Verification System

## 1. Project Overview

SmartDocs is a web-based invoice verification system designed to extract important information from supplier invoices and identify possible errors before approval.

The system uses OCR technology and Python-based validation rules to extract invoice details, verify calculations, identify missing information, and detect duplicate invoices.

Invoices containing errors, missing information, or duplicate records are flagged for human review.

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
- Detect duplicate invoices using file hash and invoice details.
- Display invoice verification results.
- Store invoice records in an SQLite database.
- Flag suspicious or incomplete invoices for human review.

## 5. How the System Works

1. The user uploads an invoice.
2. The system extracts selectable text from PDF files or uses OCR for scanned documents and images.
3. Extracted text is processed using Python-based extraction logic.
4. Important invoice details and line items are identified.
5. Validation rules check invoice totals, tax amounts, and missing information.
6. The system checks whether the invoice has already been uploaded.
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

Make sure this path matches the Tesseract installation location on your computer.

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
│   ├── invoice_1_result.png
│   ├── invoice_2_result.png
│   ├── invoice_3_result.png
│   ├── invoice_4_result.png
│   ├── invoice_5_result.png
│   ├── invoice_1_normal_gst.pdf
│   ├── invoice_2_multiple_items.pdf
│   ├── invoice_3_missing_vendor.pdf
│   ├── invoice_4_incorrect_total.pdf
│   ├── invoice_5_scanned.pdf
│   └── verification_log.txt
│
├── .gitignore
├── README.md
└── app.py
```

**Note:** `result.html` is an additional template and is not currently used in the active application flow.

## 8. Testing and Verification

The application was tested using five sample invoices covering different scenarios, along with a duplicate invoice upload test.

| Test | Scenario | Expected Behaviour / Result |
|---|---|---|
| 1 | Normal GST invoice | Invoice details and GST values extracted correctly |
| 2 | Multiple line items | Multiple items and amounts extracted correctly |
| 3 | Missing vendor details | Flagged for human review |
| 4 | Incorrect invoice total | Total mismatch detected and flagged |
| 5 | Scanned PDF invoice | OCR extracted invoice details and line items |
| 6 | Duplicate invoice upload | Existing invoice detected and duplicate warning displayed |

### Important Test Observations

- Vendor and invoice details were extracted from the tested invoices.
- Multiple line items were extracted and their amounts were checked.
- Missing vendor information was identified.
- Incorrect invoice totals were flagged.
- Scanned invoice text was processed using OCR.
- Duplicate invoices were detected successfully.
- Invoices requiring additional verification were flagged for human review.

### Test Evidence

Screenshots of verification results, sample invoice PDFs, and the verification log are available in the `test_evidence` folder.

## 9. Limitations

- OCR accuracy may vary depending on image quality, fonts, and table formatting.
- Complex invoice layouts may require manual verification.
- Vendor and line-item extraction may not work perfectly for every invoice format.
- Human review is required when important information is missing or calculations do not match.

## 10. Future Enhancements

- Improve OCR accuracy for complex scanned invoices.
- Support more invoice formats and layouts.
- Improve vendor and line-item extraction.
- Add advanced invoice analytics and reporting.
- Introduce advanced AI-based document understanding.
- Improve validation for different GST invoice formats.

## 11. Conclusion

SmartDocs simplifies invoice verification by combining document extraction, OCR, automated validation, and duplicate detection.

It helps identify potential invoice errors and highlights invoices that require human verification, supporting a more reliable invoice approval process.
