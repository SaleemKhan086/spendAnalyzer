from services.merchant_normalize import normalize_merchant_description


def test_upi_debit_narration():
    raw = "UPI/DR/112233445566/iZerodha//zerodha.example/"
    assert normalize_merchant_description(raw) == "Zerodha"


def test_upi_with_merchant_name():
    raw = "UPI/DR/998877665544/Deccan w/AIRP/deccanwoodsandt/"
    result = normalize_merchant_description(raw)
    assert "Deccan" in result


def test_ach_slash_form():
    raw = "ACH/ZERODHA BROKING LTD/32868"
    assert normalize_merchant_description(raw) == "Zerodha"


def test_ach_space_form():
    raw = "ACH C- ZERODHA BROKING LTD"
    assert normalize_merchant_description(raw) == "Zerodha"


def test_atm_withdrawal():
    raw = "ATW-416021XXXXXX1234-S1ACTX40-SAMPLE CITY"
    assert "ATM Withdrawal" in normalize_merchant_description(raw)


def test_sms_charge():
    raw = "SMS CHRG FOR:01-01-2026to31-03-2026"
    assert normalize_merchant_description(raw) == "SMS Charges"


def test_gpay_paid_prefix():
    raw = "Paid to ZerodhaBrokingLtd"
    assert normalize_merchant_description(raw, source="gpay") == "Zerodha"


def test_interest_paid():
    raw = "INTEREST PAID TILL 31-MAR-2026"
    assert normalize_merchant_description(raw) == "Interest Paid"
