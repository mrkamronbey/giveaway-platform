import pytest

from app.utils.phone import PhoneValidationError, mask_phone, normalize_phone


@pytest.mark.parametrize(
    "raw",
    [
        "+998901234567",
        "+998 90 123 45 67",
        "998901234567",
        "901234567",
        "(90) 123-45-67",
        "00998901234567",
        "8901234567",
        " +998-90-123-45-67 ",
    ],
)
def test_uzbek_formats_normalize_to_e164(raw):
    assert normalize_phone(raw).e164 == "+998901234567"


def test_telegram_contact_without_plus():
    assert normalize_phone("998935554433").e164 == "+998935554433"


@pytest.mark.parametrize(
    "raw,code",
    [
        ("", "empty"),
        (None, "empty"),
        ("abc", "invalid_characters"),
        ("+99890123456", "invalid_length"),  # 11 digits
        ("+9989012345678", "invalid_length"),  # 13 digits
        ("+998001234567", "invalid_operator"),
        ("12345", "invalid_length"),
        ("+998 90 123 45 6a", "invalid_characters"),
    ],
)
def test_invalid_numbers(raw, code):
    with pytest.raises(PhoneValidationError) as exc:
        normalize_phone(raw)
    assert str(exc.value) == code


def test_foreign_numbers_with_plus():
    assert normalize_phone("+1 (415) 555-2671").e164 == "+14155552671"
    assert normalize_phone("+7 912 345 67 89").e164 == "+79123456789"


def test_mask_phone():
    assert mask_phone("+998901234567") == "+9989******67"
    assert mask_phone(None) is None
