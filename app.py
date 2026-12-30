
import os
import re
import sqlite3
import hashlib
from datetime import datetime
from io import BytesIO

import pytesseract
import pymupdf

from PIL import Image, ImageOps, ImageEnhance, ImageFilter
from flask import Flask, render_template, request
from werkzeug.utils import secure_filename


# ==================================================
# 1. FLASK CONFIGURATION
# ==================================================

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
DATABASE = os.path.join(BASE_DIR, "invoices.db")

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


# ==================================================
# 2. DATABASE
# ==================================================

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            file_hash TEXT,
            vendor TEXT,
            invoice_number TEXT,
            invoice_date TEXT,
            due_date TEXT,
            subtotal REAL DEFAULT 0,
            tax REAL DEFAULT 0,
            total REAL DEFAULT 0,
            status TEXT,
            reasons TEXT,
            created_at TEXT,
            is_duplicate INTEGER DEFAULT 0,
            duplicate_of INTEGER
        )
    """)

    columns = [
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(invoices)"
        ).fetchall()
    ]

    if "is_duplicate" not in columns:
        conn.execute(
            "ALTER TABLE invoices ADD COLUMN is_duplicate INTEGER DEFAULT 0"
        )

    if "duplicate_of" not in columns:
        conn.execute(
            "ALTER TABLE invoices ADD COLUMN duplicate_of INTEGER"
        )

    conn.commit()
    conn.close()


# ==================================================
# 3. FILE VALIDATION AND HASH
# ==================================================

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def calculate_file_hash(file_bytes):
    return hashlib.sha256(file_bytes).hexdigest()


# ==================================================
# 4. IMAGE PREPROCESSING AND OCR
# ==================================================

def preprocess_image(image):
    image = ImageOps.grayscale(image)
    image = ImageEnhance.Contrast(image).enhance(2)
    image = ImageEnhance.Sharpness(image).enhance(2)
    image = image.filter(ImageFilter.SHARPEN)

    return image


def extract_text_from_image(image):
    processed = preprocess_image(image)

    return pytesseract.image_to_string(
        processed,
        config="--psm 6"
    )


def extract_text_from_pdf(file_bytes):
    text_pages = []

    document = pymupdf.open(
        stream=file_bytes,
        filetype="pdf"
    )

    try:
        for page in document:
            page_text = page.get_text("text").strip()

            # Use OCR when PDF text is not selectable.
            if len(page_text) < 20:
                pix = page.get_pixmap(
                    matrix=pymupdf.Matrix(2, 2),
                    alpha=False
                )

                image = Image.open(
                    BytesIO(pix.tobytes("png"))
                )

                page_text = extract_text_from_image(image)

            text_pages.append(page_text)

    finally:
        document.close()

    return "\n".join(text_pages)


def extract_document_text(file_bytes, extension):
    if extension == "pdf":
        return extract_text_from_pdf(file_bytes)

    image = Image.open(BytesIO(file_bytes))
    return extract_text_from_image(image)




# ==================================================
# 5. TEXT CLEANING AND AMOUNT EXTRACTION
# ==================================================

def clean_text(text):
    text = text.replace("\xa0", " ")
    text = text.replace("\u200b", "")
    text = text.replace("₹", "₹")
    return text


def parse_amount(value):
    try:
        value = str(value)
        value = value.replace(",", "")
        value = value.replace("₹", "")
        value = value.replace("Rs.", "")
        value = value.replace("Rs", "")
        value = value.replace("INR", "")
        value = value.strip()

        return float(value)

    except (ValueError, AttributeError):
        return 0.0


def extract_labeled_amount(text, labels):

    text = clean_text(text)

    amount_pattern = re.compile(
        r"(?<![\d])"
        r"(?:₹\s*|Rs\.?\s*|INR\s*)?"
        r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?"
        r"|\d+(?:\.\d{1,2})?)"
        r"(?![\d])",
        re.IGNORECASE
    )

    for label in labels:

        pattern = re.compile(
            label + r"\s*[:\-]?\s*",
            re.IGNORECASE
        )

        for match in pattern.finditer(text):

            # Search for the amount immediately after the label.
            remaining = text[match.end():match.end() + 100]

            # Avoid crossing into another labelled field.
            next_field = re.search(
                r"\b(?:CGST|SGST|IGST|Subtotal|"
                r"Taxable Amount|Grand Total|"
                r"Invoice Total|Total Tax|"
                r"Amount Payable)\b",
                remaining,
                re.IGNORECASE
            )

            if next_field:
                remaining = remaining[:next_field.start()]

            amount_match = amount_pattern.search(remaining)

            if amount_match:
                return parse_amount(amount_match.group(1))

    return 0.0




def extract_tax_component(text, label):

    pattern = (
        rf"\b{re.escape(label)}\b"
        rf"\s*(?:@\s*\d+(?:\.\d+)?\s*%?)?"
        rf"\s*[:\-]?\s*"
        rf"[^0-9\n]{{0,20}}"
        rf"([\d,]+\.\d{{2}})"
    )

    match = re.search(
        pattern,
        text,
        re.IGNORECASE
    )

    if match:
        return parse_amount(match.group(1))

    return 0.0





def extract_tax(text):
    cgst = extract_tax_component(text, "CGST")
    sgst = extract_tax_component(text, "SGST")
    igst = extract_tax_component(text, "IGST")

    # Support aggregate tax format:
    # CGST Total INR 1,374.00
    # SGST Total INR 1,374.00

    if cgst == 0:
        match = re.search(
            r"\bCGST\s+Total\s+(?:INR|₹|Rs\.?)\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE
        )
        if match:
            cgst = parse_amount(match.group(1))

    if sgst == 0:
        match = re.search(
            r"\bSGST\s+Total\s+(?:INR|₹|Rs\.?)\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE
        )
        if match:
            sgst = parse_amount(match.group(1))

    if igst == 0:
        match = re.search(
            r"\bIGST\s+Total\s+(?:INR|₹|Rs\.?)\s*([\d,]+\.\d{2})",
            text,
            re.IGNORECASE
        )
        if match:
            igst = parse_amount(match.group(1))

    gst = extract_labeled_amount(
        text,
        [
            r"\bTotal\s+GST\b",
            r"\bGST\s*\(\s*\d+(?:\.\d+)?\s*%\s*\)",
            r"\bGST\s+at\s+\d+(?:\.\d+)?\s*%"
        ]
    )

    if cgst + sgst + igst > 0:
        total_tax = cgst + sgst + igst
    else:
        total_tax = gst

    return {
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "gst": gst,
        "tax": total_tax
    }





# ==================================================
# 6. VENDOR AND INVOICE DETAILS
# ==================================================

def extract_vendor(text):

    text = clean_text(text)

    # Stop vendor search before the BILL TO section
    bill_to_match = re.search(
        r"\bBILL\s+TO\b|\bBUYER\s*\(",
        text,
        re.IGNORECASE
    )

    if bill_to_match:
        vendor_text = text[:bill_to_match.start()]
    else:
        vendor_text = text

    lines = [
        line.strip()
        for line in vendor_text.splitlines()
        if line.strip()
    ]

    ignored = {
        "tax invoice",
        "original for recipient",
        "duplicate for supplier",
        "triplicate",
        "bill to",
        "ship to",
        "invoice details",
        "gstin",
        "phone",
        "email",
        "address",
        "description",
        "authorised signatory",
        "authorized signatory",
        "amount in words",
        "terms",
        "receiver",
        "invoice no",
        "invoice number",
        "invoice date",
        "place of supply",
        "payment due",
        "due date",
        "date",
        "name",
        "sample vendor",
        "sample gst invoice",
        "supplier details left blank",
        "supplier / from (left blank)",
        "supplier name",
        "address & state code",
        "vendor / supplier details",
        "vendor / supplier (bill from)",
        "vendor / supplier"
    }

    def valid_vendor(candidate):

        candidate = candidate.strip(" :-|·")
        lower = candidate.lower()

        if not candidate or len(candidate) > 70:
            return False

        if lower in ignored:
            return False

        if any(word in lower for word in ignored):
            return False

        if "@" in candidate or "www." in lower:
            return False

        if re.search(r"\d{5,}", candidate):
            return False

        if re.search(
            r"GSTIN|TAX INVOICE|ORIGINAL FOR|ADDRESS|BILL TO",
            candidate,
            re.IGNORECASE
        ):
            return False

        words = re.findall(
            r"[A-Za-z][A-Za-z&.'-]*",
            candidate
        )

        return len(words) >= 2

    # FORMAT 1: Vendor name immediately before TAX INVOICE
    match = re.search(
        r"([A-Za-z][A-Za-z&.,'-]*(?:\s+[A-Za-z][A-Za-z&.,'-]*){1,5})\s+TAX\s*INVOICE",
        vendor_text,
        re.IGNORECASE
    )

    if match:
        candidate = match.group(1).strip()

        if valid_vendor(candidate):
            return candidate

    # FORMAT 2: Vendor name at the beginning
    # Handles vendor name followed by GSTIN or Address.
    for line in lines[:10]:

        if re.search(
            r"GSTIN|ADDRESS|TAX INVOICE|BILL TO|INVOICE DETAILS",
            line,
            re.IGNORECASE
        ):
            continue

        if valid_vendor(line):
            return line

    # FORMAT 3: Vendor name after supplier heading
    for i, line in enumerate(lines):

        if re.search(
            r"^\s*(?:VENDOR\s*/?\s*SUPPLIER(?:\s+DETAILS|\s*\(BILL FROM\))?|SUPPLIER DETAILS|BILL FROM)\s*$",
            line,
            re.IGNORECASE
        ):

            for candidate_line in lines[i + 1:i + 5]:

                if valid_vendor(candidate_line):
                    return candidate_line

    # FORMAT 4: Vendor after supplier heading
    for i, line in enumerate(lines):

        if re.search(
            r"VENDOR\s*/?\s*SUPPLIER|BILL\s+FROM",
            line,
            re.IGNORECASE
        ):

            for candidate_line in lines[i + 1:i + 5]:

                if valid_vendor(candidate_line):
                    return candidate_line

    return "Unknown Vendor"


def extract_invoice_number(text):

    patterns = [
        r"\bSale\s*No\.?\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/-]*)",
        r"\bInvoice\s*(?:Number|No\.?)\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/-]*)",
        r"\bInv\.?\s*(?:Number|No\.?)?\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/-]*)",
        r"\bBill\s*No\.?\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/-]*)",
        r"\bDocument\s*No\.?\s*[:#\-]?\s*([A-Z0-9][A-Z0-9/-]*)"
    ]

    for pattern in patterns:

        match = re.search(
            pattern,
            text,
            re.IGNORECASE
        )

        if match:
            return match.group(1).strip()

    return ""


def extract_date(text, label):

    if label.lower() == "invoice date":
        label_pattern = r"(?<!Due )\b(?:Invoice\s+)?Date\b"

    elif label.lower() == "due date":
        label_pattern = r"\b(?:Due\s+Date|Payment\s+Due)\b"

    else:
        label_pattern = re.escape(label)

    date_pattern = (
        r"(\d{1,2}\s*[-/.]\s*\d{1,2}\s*[-/.]\s*\d{4}"
        r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
        r"|\d{1,2}\s*[-/.]\s*[A-Za-z]{3,9}\s*[-/.]\s*\d{4})"
    )

    pattern = (
        label_pattern
        + r"\s*[:\-]?\s*"
        + date_pattern
    )

    match = re.search(
        pattern,
        text,
        re.IGNORECASE
    )

    if match:
        return re.sub(
            r"\s+",
            " ",
            match.group(1)
        ).strip()

    return ""







# ==================================================
# 7. LINE ITEM EXTRACTION - MULTI FORMAT OCR SUPPORT
# ==================================================

def extract_line_items(text):

    line_items = []
    text = clean_text(text)

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in text.splitlines()
        if line.strip()
    ]

    def add_item(description, quantity, unit_price, amount, tax=0):

        description = re.sub(r"\s+", " ", str(description)).strip(" :-|")

        if not description:
            return

        skip_words = [
            "description", "quantity", "qty", "unit price", "rate",
            "amount", "subtotal", "grand total", "gst", "cgst",
            "sgst", "igst", "invoice", "tax invoice", "taxable amount",
            "total", "hsn", "bank details", "terms", "amount in words",
            "authorised signatory", "authorized signatory"
        ]

        if any(word in description.lower() for word in skip_words):
            return

        if quantity <= 0 or unit_price <= 0 or amount <= 0:
            return

        expected_amount = quantity * unit_price
        if abs(expected_amount - amount) > 2 and abs(expected_amount + tax - amount) > 2:
            return

        for item in line_items:
            if (
                item["description"].lower() == description.lower()
                and item["quantity"] == quantity
                and abs(item["amount"] - amount) <= 0.01
            ):
                return

        line_items.append({
            "description": description,
            "quantity": float(quantity),
            "unit_price": float(unit_price),
            "amount": float(amount)
        })

    # FORMAT 1: pipe-separated OCR table rows.
    # Handles HSN and quantity in one cell or separate cells.
    money_pattern = re.compile(r"(?<!\d)(\d{1,3}(?:,\d{3})+|\d+)\.\d{2}(?!\d)")
    number_pattern = re.compile(r"\d+(?:\.\d+)?")

    for line in lines:
        if "|" not in line:
            continue

        cells = [cell.strip(" \t:") for cell in line.strip().strip("|").split("|")]
        cells = [cell for cell in cells if cell]

        if len(cells) < 4 or not re.fullmatch(r"\d{1,3}", cells[0]):
            continue

        description = cells[1].strip(" :-")
        if not re.search(r"[A-Za-z]", description):
            continue

        # Find HSN and quantity. OCR may combine them, e.g. "4802 8".
        quantity = None
        quantity_cell_index = None

        for idx in range(2, min(5, len(cells))):
            nums = number_pattern.findall(cells[idx])
            if not nums:
                continue

            if len(nums) >= 2 and re.fullmatch(r"\d{4,8}", nums[0]):
                quantity = float(nums[-1])
                quantity_cell_index = idx
                break

            if re.fullmatch(r"\d{4,8}", nums[0]) and len(nums) == 1:
                if idx + 1 < len(cells):
                    next_nums = number_pattern.findall(cells[idx + 1])
                    if next_nums and len(next_nums) == 1:
                        quantity = float(next_nums[0])
                        quantity_cell_index = idx + 1
                        break

        if quantity is None or quantity_cell_index is None:
            continue

        # Extract the first two monetary values after the quantity cell.
        monetary_values = []
        for cell in cells[quantity_cell_index + 1:]:
            for value in money_pattern.findall(cell):
                monetary_values.append(parse_amount(value))

        if len(monetary_values) < 2:
            # Sometimes the quantity and monetary values share a cell.
            for cell in cells[max(2, quantity_cell_index):]:
                for value in money_pattern.findall(cell):
                    monetary_values.append(parse_amount(value))
            # Avoid collecting the same values twice.
            monetary_values = monetary_values[:2]

        if len(monetary_values) >= 2:
            add_item(
                description,
                quantity,
                monetary_values[0],
                monetary_values[1]
            )

    # FORMAT 2: compact inline rows without pipe separators.
    inline_pattern = re.compile(
        r"^\s*\d+\s+(.+?)\s+(\d{4,8})\s+"
        r"(\d+(?:\.\d+)?)\s+"
        r"[₹%I]?\s*([\d,]+\.\d{2})\s+"
        r"[₹%I]?\s*([\d,]+\.\d{2})"
        r"(?:\s+[₹%I]?\s*[\d,]+\.\d{2})?\s*$",
        re.IGNORECASE
    )

    for line in lines:
        if "|" in line:
            continue
        match = inline_pattern.fullmatch(line)
        if match:
            add_item(
                match.group(1),
                float(match.group(3)),
                parse_amount(match.group(4)),
                parse_amount(match.group(5))
            )

    # FORMAT 3: simple description, quantity, unit price, amount.
    simple_pattern = re.compile(
        r"^(.+?)\s+(\d+(?:\.\d+)?)\s*"
        r"(?:PCS|PC|NOS|BOX|KG|SET|UNIT|REAM|PACK)?\s+"
        r"[₹I]?\s*([\d,]+\.\d{2})\s+"
        r"[₹I]?\s*([\d,]+\.\d{2})$",
        re.IGNORECASE
    )

    for line in lines:
        if "|" in line:
            continue
        match = simple_pattern.fullmatch(line)
        if match:
            add_item(
                match.group(1),
                float(match.group(2)),
                parse_amount(match.group(3)),
                parse_amount(match.group(4))
            )

    # FORMAT 4: multi-line description with HSN, quantity, price and amount.
    for i in range(len(lines) - 3):
        quantity_match = re.fullmatch(
            r"(\d+(?:\.\d+)?)\s*(?:PCS|PC|NOS|BOX|KG|SET|UNIT|REAM|PACK)?",
            lines[i],
            re.IGNORECASE
        )
        if not quantity_match:
            continue

        price_match = re.fullmatch(r"[₹I]?\s*([\d,]+\.\d{2})", lines[i + 1])
        amount_match = re.fullmatch(r"[₹I]?\s*([\d,]+\.\d{2})", lines[i + 2])

        if not price_match or not amount_match:
            continue

        if i < 1 or not re.fullmatch(r"\d{4,8}", lines[i - 1]):
            continue

        description_parts = []
        j = i - 2

        while j >= 0:
            if re.fullmatch(r"\d+", lines[j]):
                break
            if re.fullmatch(r"[₹I]?\s*[\d,]+\.\d{2}", lines[j]):
                break
            if re.search(
                r"DESCRIPTION|HSN|SAC|QUANTITY|UNIT PRICE|AMOUNT|SUBTOTAL|GRAND TOTAL|BUYER|VENDOR",
                lines[j],
                re.IGNORECASE
            ):
                break
            description_parts.insert(0, lines[j])
            j -= 1

        if description_parts:
            add_item(
                " ".join(description_parts),
                float(quantity_match.group(1)),
                parse_amount(price_match.group(1)),
                parse_amount(amount_match.group(1))
            )

    return line_items




# ==================================================
# 8. EXTRACT ALL INVOICE DETAILS
# ==================================================

def extract_invoice_details(text):

    text = clean_text(text)

    vendor = extract_vendor(text)
    invoice_number = extract_invoice_number(text)
    invoice_date = extract_date(text, "Invoice Date")
    due_date = extract_date(text, "Due Date")

    # Read the OCR subtotal first; it may later be corrected using line items.
    subtotal = extract_labeled_amount(
        text,
        [
            r"\bTaxable\s+Amount\b",
            r"\bSub\s*Total\b",
            r"\bSubtotal\b",
            r"\bNet\s+Amount\b"
        ]
    )

    tax_details = extract_tax(text)
    cgst = tax_details["cgst"]
    sgst = tax_details["sgst"]
    igst = tax_details["igst"]
    gst = tax_details["gst"]
    tax = tax_details["tax"]

    total = extract_labeled_amount(
        text,
        [
            r"\bGrand\s+Total\b",
            r"\bInvoice\s+Total\b",
            r"\bTotal\s+Amount\b",
            r"\bTotal\s+Payable\b",
            r"\bAmount\s+Payable\b"
        ]
    )

    line_items = extract_line_items(text)
    item_subtotal = round(
        sum(item.get("amount", 0.0) for item in line_items),
        2
    )

    # Reconcile an unreadable GST component using the invoice total.
    # For an intra-state invoice, CGST and SGST are normally equal.
    intra_state = bool(re.search(r"\bIntra[\s-]*State\b", text, re.IGNORECASE))

    if item_subtotal > 0 and total > 0 and intra_state and igst == 0:
        implied_tax = round(total - item_subtotal, 2)

        if implied_tax >= 0:
            if cgst == 0 and sgst > 0:
                missing_cgst = round(implied_tax - sgst, 2)
                if abs(missing_cgst - sgst) <= 2:
                    cgst = missing_cgst

            elif sgst == 0 and cgst > 0:
                missing_sgst = round(implied_tax - cgst, 2)
                if abs(missing_sgst - cgst) <= 2:
                    sgst = missing_sgst

            elif cgst == 0 and sgst == 0 and abs(implied_tax / 2 - round(implied_tax / 2, 2)) < 0.01:
                # Only infer a split when both tax labels are present in the OCR text.
                has_cgst_label = bool(re.search(r"\bCGST\b", text, re.IGNORECASE))
                has_sgst_label = bool(re.search(r"\bSGST\b", text, re.IGNORECASE))
                if has_cgst_label and has_sgst_label:
                    cgst = round(implied_tax / 2, 2)
                    sgst = round(implied_tax / 2, 2)

    component_tax = round(cgst + sgst + igst, 2)
    if component_tax > 0:
        tax = component_tax
    elif gst > 0:
        tax = gst
    elif item_subtotal > 0 and total >= item_subtotal:
        # Keep the reconciled tax total when OCR cannot read its component labels.
        tax = round(total - item_subtotal, 2)

    # Prefer the line-item subtotal only when it reconciles with the invoice total.
    # This prevents an OCR error such as 35,000 from overriding a reliable 5,000 item sum.
    if item_subtotal > 0:
        if total > 0 and abs((item_subtotal + tax) - total) <= 2:
            subtotal = item_subtotal
        elif subtotal <= 0:
            subtotal = item_subtotal

    if total <= 0 and subtotal > 0:
        total = round(subtotal + tax, 2)

    return {
        "vendor": vendor,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "due_date": due_date,
        "subtotal": round(subtotal, 2),
        "cgst": round(cgst, 2),
        "sgst": round(sgst, 2),
        "igst": round(igst, 2),
        "gst": round(gst, 2),
        "tax": round(tax, 2),
        "total": round(total, 2),
        "items": line_items,
        "line_items": line_items
    }




# ==================================================
# 9. INVOICE VALIDATION
# ==================================================

def validate_invoice(details, duplicate=False, duplicate_id=None):

    reasons = []

    subtotal = details.get("subtotal", 0.0)
    total = details.get("total", 0.0)
    items = details.get("items", [])

    cgst = details.get("cgst", 0.0)
    sgst = details.get("sgst", 0.0)
    igst = details.get("igst", 0.0)
    tax = details.get("tax", 0.0)

    # ----------------------------------------------
    # BASIC FIELD VALIDATION
    # ----------------------------------------------

    if not details.get("vendor") or details["vendor"] == "Unknown Vendor":
        reasons.append("Vendor name could not be detected.")

    if not details.get("invoice_number"):
        reasons.append("Invoice number could not be detected.")

    if subtotal <= 0:
        reasons.append("Subtotal could not be detected.")

    if total <= 0:
        reasons.append("Invoice total could not be detected.")

    # ----------------------------------------------
    # TAX CALCULATION
    # ----------------------------------------------

    component_tax = cgst + sgst + igst

    if component_tax > 0:
        tax = component_tax

    # ----------------------------------------------
    # TOTAL VALIDATION
    # ----------------------------------------------

    expected_total = subtotal + tax

    if subtotal > 0 and total > 0:

        if abs(expected_total - total) > 1:

            reasons.append(
                f"Total mismatch: expected ₹{expected_total:.2f}, "
                f"but invoice shows ₹{total:.2f}."
            )

    # ----------------------------------------------
    # LINE ITEM VALIDATION
    # ----------------------------------------------

    if not items:

        reasons.append(
            "Line item details could not be detected."
        )

    else:

        item_total = sum(
            item.get("amount", 0.0)
            for item in items
        )

        # Support both tax-exclusive and tax-inclusive item amounts.
        matches_subtotal = (
            subtotal > 0
            and abs(item_total - subtotal) <= 1
        )

        matches_invoice_total = (
            total > 0
            and abs(item_total - total) <= 1
        )

        if not matches_subtotal and not matches_invoice_total:

            reasons.append(
                f"Line item total mismatch: extracted items total "
                f"₹{item_total:.2f}, but invoice subtotal is "
                f"₹{subtotal:.2f} and invoice total is ₹{total:.2f}."
            )

    # ----------------------------------------------
    # DUPLICATE VALIDATION
    # ----------------------------------------------

    if duplicate:

        reasons.append(
            f"Duplicate invoice detected. Existing record ID: {duplicate_id}."
        )

    # ----------------------------------------------
    # FINAL STATUS
    # ----------------------------------------------

    status = (
        "Safe to approve"
        if not reasons
        else "Needs human review"
    )

    return status, reasons




# ==================================================
# 10. DUPLICATE DETECTION
# ==================================================

def check_duplicate(file_hash, vendor, invoice_number):

    conn = get_db_connection()

    record = conn.execute("""
        SELECT id
        FROM invoices
        WHERE file_hash = ?
        ORDER BY id ASC
        LIMIT 1
    """, (file_hash,)).fetchone()

    if record:

        conn.close()

        return True, record["id"]

    if vendor and invoice_number:

        record = conn.execute("""
            SELECT id
            FROM invoices
            WHERE LOWER(TRIM(vendor)) = LOWER(TRIM(?))
            AND LOWER(TRIM(invoice_number)) = LOWER(TRIM(?))
            ORDER BY id ASC
            LIMIT 1
        """, (
            vendor,
            invoice_number
        )).fetchone()

        if record:

            conn.close()

            return True, record["id"]

    conn.close()

    return False, None


# ==================================================
# 11. SAVE INVOICE
# ==================================================

def save_invoice(
    filename,
    file_hash,
    details,
    status,
    reasons,
    duplicate=False,
    duplicate_id=None
):

    conn = get_db_connection()

    conn.execute("""
        INSERT INTO invoices (
            filename,
            file_hash,
            vendor,
            invoice_number,
            invoice_date,
            due_date,
            subtotal,
            tax,
            total,
            status,
            reasons,
            created_at,
            is_duplicate,
            duplicate_of
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        filename,
        file_hash,
        details["vendor"],
        details["invoice_number"],
        details["invoice_date"],
        details["due_date"],
        details["subtotal"],
        details["tax"],
        details["total"],
        status,
        "\n".join(reasons),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        1 if duplicate else 0,
        duplicate_id
    ))

    conn.commit()

    record_id = conn.execute(
        "SELECT last_insert_rowid()"
    ).fetchone()[0]

    conn.close()

    return record_id


# ==================================================
# 12. DASHBOARD SUMMARY
# ==================================================

def get_dashboard_summary():

    conn = get_db_connection()

    total = conn.execute("""
        SELECT COUNT(*)
        FROM invoices
    """).fetchone()[0]

    safe = conn.execute("""
        SELECT COUNT(*)
        FROM invoices
        WHERE status = 'Safe to approve'
        AND COALESCE(is_duplicate, 0) = 0
    """).fetchone()[0]

    duplicates = conn.execute("""
        SELECT COUNT(*)
        FROM invoices
        WHERE COALESCE(is_duplicate, 0) = 1
    """).fetchone()[0]

    # Remaining invoices require human review.
    review = total - safe - duplicates

    conn.close()

    return {
        "total": total,
        "safe": safe,
        "review": review,
        "duplicates": duplicates
    }

# ==================================================
# 13. INVOICE HISTORY
# ==================================================

def get_invoice_history():

    conn = get_db_connection()

    history = conn.execute("""
        SELECT *
        FROM invoices
        ORDER BY id DESC
        LIMIT 20
    """).fetchall()

    conn.close()

    return history


# ==================================================
# 14. HOME PAGE
# ==================================================

@app.route("/")
def home():

    summary = get_dashboard_summary()
    history = get_invoice_history()

    return render_template(
        "index.html",
        summary=summary,
        history=history,
        result=None,
        error=None
    )


# ==================================================
# 15. VERIFY INVOICE
# ==================================================

@app.route("/verify", methods=["POST"])
def verify():

    try:

        # Get uploaded invoice.
        uploaded_file = request.files.get("invoice")

        if not uploaded_file or uploaded_file.filename == "":
            return render_template(
                "index.html",
                summary=get_dashboard_summary(),
                history=get_invoice_history(),
                result=None,
                error="Please select an invoice file."
            )

        filename = secure_filename(uploaded_file.filename)

        # Validate file extension.
        allowed_extensions = {"pdf", "png", "jpg", "jpeg"}

        if "." not in filename or filename.rsplit(".", 1)[1].lower() not in allowed_extensions:
            return render_template(
                "index.html",
                summary=get_dashboard_summary(),
                history=get_invoice_history(),
                result=None,
                error="Unsupported file format. Please upload PDF, PNG, JPG or JPEG."
            )

        # Read uploaded file.
        file_bytes = uploaded_file.read()

        if not file_bytes:
            raise ValueError("Uploaded file is empty.")

        # Generate file hash.
        file_hash = hashlib.sha256(file_bytes).hexdigest()

        # Extract invoice text.
        extension = filename.rsplit(".", 1)[1].lower()

        extracted_text = extract_document_text(
            file_bytes,
            extension
        )

        # Extract invoice details.
        details = extract_invoice_details(extracted_text)

        # Check duplicate invoice.
        duplicate, duplicate_id = check_duplicate(
            file_hash,
            details["vendor"],
            details["invoice_number"]
        )

        # Validate invoice.
        status, reasons = validate_invoice(
            details,
            duplicate,
            duplicate_id
        )

        # Stop saving duplicate invoices.
        if duplicate:

            result = {
                "id": duplicate_id,
                "filename": filename,
                "details": details,
                "status": status,
                "reasons": reasons,
                "extracted_text": extracted_text,
                "duplicate": True,
                "duplicate_id": duplicate_id
            }

            return render_template(
                "index.html",
                summary=get_dashboard_summary(),
                history=get_invoice_history(),
                result=result,
                error=None
            )

        # Save only new invoices.
        record_id = save_invoice(
            filename,
            file_hash,
            details,
            status,
            reasons,
            False,
            None
        )

        # Save original file.
        save_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            f"{record_id}_{filename}"
        )

        with open(save_path, "wb") as uploaded_file:
            uploaded_file.write(file_bytes)

        # Prepare result.
        result = {
            "id": record_id,
            "filename": filename,
            "details": details,
            "status": status,
            "reasons": reasons,
            "extracted_text": extracted_text,
            "duplicate": False,
            "duplicate_id": None
        }

        return render_template(
            "index.html",
            summary=get_dashboard_summary(),
            history=get_invoice_history(),
            result=result,
            error=None
        )

    except Exception as error:

        app.logger.exception(
            "Invoice verification failed"
        )

        return render_template(
            "index.html",
            summary=get_dashboard_summary(),
            history=get_invoice_history(),
            result=None,
            error=f"Invoice processing failed: {str(error)}"
        )
# ==================================================
# 16. FILE SIZE ERROR HANDLING
# ==================================================

@app.errorhandler(413)
def file_too_large(error):

    return render_template(
        "index.html",
        summary=get_dashboard_summary(),
        history=get_invoice_history(),
        result=None,
        error="File is too large. Maximum allowed file size is 10 MB."
    ), 413

# ==================================================
# 17. RUN FLASK APPLICATION
# ==================================================

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
