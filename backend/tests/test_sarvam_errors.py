"""Sarvam account errors (no credits / bad key) are clear and not retried."""

from app.services.sarvam_tts import SarvamAccountError, sarvam_error


def test_no_credits_is_account_error():
    body = '{"error":{"message":"No credits available.","code":"insufficient_quota_error"}}'
    e = sarvam_error(402, body)
    assert isinstance(e, SarvamAccountError) and "top up" in str(e)
    assert isinstance(sarvam_error(429, "insufficient_quota"), SarvamAccountError)


def test_bad_key_and_other_errors():
    assert isinstance(sarvam_error(403, "forbidden"), SarvamAccountError)
    e = sarvam_error(500, "boom")
    assert not isinstance(e, SarvamAccountError) and "(500)" in str(e)
