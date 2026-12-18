import asyncio
import io

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from app.main import MAX_CSV_UPLOAD_BYTES, read_csv_upload


def make_upload(filename: str, content: bytes) -> UploadFile:
    return UploadFile(filename=filename, file=io.BytesIO(content))


def test_csv_upload_rejects_payload_over_10_mib():
    upload = make_upload(
        "accounts.csv",
        b"name,arr,segment\\n" + (b"x" * MAX_CSV_UPLOAD_BYTES),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(read_csv_upload(upload))

    assert error.value.status_code == 413
    assert error.value.detail == "CSV file must be 10 MB or smaller"


def test_csv_upload_accepts_file_at_size_limit():
    content = b"x" * MAX_CSV_UPLOAD_BYTES
    upload = make_upload("accounts.csv", content)

    assert asyncio.run(read_csv_upload(upload)) == content


def test_csv_upload_extension_check_is_case_insensitive():
    content = b"name,arr,segment\\n"
    upload = make_upload("ACCOUNTS.CSV", content)

    assert asyncio.run(read_csv_upload(upload)) == content


def test_csv_upload_rejects_non_csv_filename():
    upload = make_upload("accounts.txt", b"name,arr,segment\\n")

    with pytest.raises(HTTPException) as error:
        asyncio.run(read_csv_upload(upload))

    assert error.value.status_code == 400


def test_csv_endpoint_preserves_payload_too_large_status():
    from app.main import ingest_csv

    upload = make_upload(
        "accounts.csv",
        b"name,arr,segment\\n" + (b"x" * MAX_CSV_UPLOAD_BYTES),
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(ingest_csv(upload, db=None))

    assert error.value.status_code == 413
    assert error.value.detail == "CSV file must be 10 MB or smaller"


def test_mock_data_endpoint_is_disabled_by_default(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "ENABLE_DEMO_DATA_ENDPOINT", False)

    with pytest.raises(HTTPException) as error:
        asyncio.run(main.generate_mock_data(db=None))

    assert error.value.status_code == 404
    assert error.value.detail == "Not found"
