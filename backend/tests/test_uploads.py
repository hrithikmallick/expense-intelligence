from app.documents.pdf import parse_pdf_statement
from tests.conftest import register, requires_db


def build_pdf(lines: list[str]) -> bytes:
    """Minimal single-page PDF so the real pdfplumber path can be exercised."""
    ops = ["BT", "/F1 11 Tf", "50 740 Td", "14 TL"]
    for line in lines:
        ops += [f"({line}) Tj", "T*"]
    ops.append("ET")
    stream = "\n".join(ops).encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % index + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        start,
    )
    return bytes(out)


STATEMENT = build_pdf(
    [
        "HDFC BANK CREDIT CARD STATEMENT",
        "2026-08-02 SWIGGY INSTAMART 1450.00",
        "2026-08-04 AMZN Mktp IN 2399.50",
    ]
)


def test_pdf_parser_reads_real_pdf_text():
    rows = parse_pdf_statement(STATEMENT, "statement.pdf")
    assert [row["merchant"] for row in rows] == ["Swiggy", "Amazon"]
    assert str(rows[0]["amount"]) == "1450.00"
    assert rows[0]["category"] == "Food and Dining"
    assert rows[0]["transaction_date"].isoformat() == "2026-08-02"


def test_pdf_parser_reads_card_table_with_dr_cr_amounts():
    rows = parse_pdf_statement(
        build_pdf(
            [
                "DATE TRANSACTION DETAILS MERCHANT CATEGORY AMOUNT (Rs.) CASHBACK EARNED",
                "18/06/2026 SPOTIFYINDIA,MUMBAI MISCELLANEOUS 149.00 Dr 0.00 Cr",
                "30/06/2026 FLIPKART INTERNET PR,BENGALURU DEPT STORES 584.00 Cr 29.00 Dr",
            ]
        ),
        "axis.pdf",
    )
    assert len(rows) == 2
    assert rows[0]["merchant_raw"] == "SPOTIFYINDIA,MUMBAI"
    assert rows[0]["direction"] == "debit"
    assert rows[1]["amount"].to_eng_string() == "584.00"
    assert rows[1]["direction"] == "credit"


def test_pdf_parser_skips_statement_summary_number_rows():
    rows = parse_pdf_statement(
        build_pdf(["23/06/2026 22/07/2026 599.00 285.00 314.00 Dr"]),
        "axis-summary.pdf",
    )
    assert rows == []


def test_pdf_parser_skips_lines_that_are_not_transactions():
    rows = parse_pdf_statement(build_pdf(["STATEMENT SUMMARY", "Total due later"]), "x.pdf")
    assert rows == []


@requires_db
def test_pdf_upload_imports_real_transactions(client, account):
    register(client, account)
    response = client.post(
        "/uploads/statements",
        files={"file": ("statement.pdf", STATEMENT, "application/pdf")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["records_imported"] == 2
    assert payload["document"]["processing_status"] == "completed"

    merchants = [txn["merchant"] for txn in client.get("/transactions").json()]
    assert "Swiggy" in merchants and "Amazon" in merchants


@requires_db
def test_pdf_upload_links_transactions_to_the_document(client, account):
    register(client, account)
    document = client.post(
        "/uploads/statements",
        files={"file": ("statement.pdf", STATEMENT, "application/pdf")},
    ).json()["document"]
    sources = {txn["source"] for txn in client.get("/transactions").json()}
    assert document["id"] in sources


@requires_db
def test_unreadable_pdf_is_a_clear_400_not_a_500(client, account):
    register(client, account)
    response = client.post(
        "/uploads/statements",
        files={"file": ("broken.pdf", b"this is not a pdf at all", "application/pdf")},
    )
    assert response.status_code == 400
    assert "could not be read" in response.json()["detail"]


@requires_db
def test_binary_csv_is_a_clear_400_not_a_500(client, account):
    register(client, account)
    response = client.post(
        "/uploads/statements",
        files={"file": ("statement.csv", b"\xff\xfe\x00\x01binary", "text/csv")},
    )
    assert response.status_code == 400
    assert "could not be read" in response.json()["detail"]


@requires_db
def test_failed_upload_marks_the_job_and_document_failed(client, account):
    register(client, account)
    client.post(
        "/uploads/statements",
        files={"file": ("broken.pdf", b"not a pdf", "application/pdf")},
    )
    job = client.get("/ingestion-jobs").json()[0]
    assert job["filename"] == "broken.pdf"
    assert job["status"] == "failed"


@requires_db
def test_pdf_with_no_transaction_rows_reports_zero(client, account):
    register(client, account)
    response = client.post(
        "/uploads/statements",
        files={"file": ("empty.pdf", build_pdf(["NOTHING HERE"]), "application/pdf")},
    )
    assert response.status_code == 200
    assert response.json()["records_imported"] == 0


@requires_db
def test_unsupported_upload_rejected(client, account):
    register(client, account)
    response = client.post(
        "/uploads/statements",
        files={"file": ("statement.xlsx", b"xlsx", "application/vnd.ms-excel")},
    )
    assert response.status_code == 400
