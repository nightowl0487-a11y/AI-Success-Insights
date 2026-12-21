import asyncio
import io

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine, select
from sqlalchemy.pool import StaticPool

from app.main import MAX_CSV_UPLOAD_BYTES, read_csv_upload


def make_upload(filename: str, content: bytes) -> UploadFile:
    return UploadFile(filename=filename, file=io.BytesIO(content))


def test_csv_upload_rejects_payload_over_10_mib():
    upload = make_upload(
        "accounts.csv",
        b"name,arr,segment\n" + (b"x" * MAX_CSV_UPLOAD_BYTES),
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
    content = b"name,arr,segment\n"
    upload = make_upload("ACCOUNTS.CSV", content)

    assert asyncio.run(read_csv_upload(upload)) == content


def test_csv_upload_rejects_non_csv_filename():
    upload = make_upload("accounts.txt", b"name,arr,segment\n")

    with pytest.raises(HTTPException) as error:
        asyncio.run(read_csv_upload(upload))

    assert error.value.status_code == 400


def test_csv_endpoint_preserves_payload_too_large_status():
    from app.main import ingest_csv

    upload = make_upload(
        "accounts.csv",
        b"name,arr,segment\n" + (b"x" * MAX_CSV_UPLOAD_BYTES),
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



def test_csv_account_changes_roll_back_when_snapshot_fails(monkeypatch):
    from app import main, models
    from app.database import get_db

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)

    def override_get_db():
        with Session(test_engine) as session:
            yield session

    def fail_snapshot(*args, **kwargs):
        raise RuntimeError("simulated snapshot failure")

    monkeypatch.setattr(main.health_scoring, "save_health_snapshot", fail_snapshot)
    main.app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(main.app) as client:
            response = client.post(
                "/ingest/csv",
                files={
                    "file": (
                        "accounts.csv",
                        b"name,arr,segment,date,logins\nAcme,1000,SMB,2026-01-01,5\n",
                        "text/csv",
                    )
                },
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["accounts_created"] == 0
        assert payload["accounts_updated"] == 0
        assert payload["metrics_created"] == 0
        assert len(payload["errors"]) == 1

        with Session(test_engine) as session:
            assert session.exec(select(models.Account)).all() == []
            assert session.exec(select(models.AccountMetricsDaily)).all() == []
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        test_engine.dispose()


def test_csv_account_failure_does_not_block_later_accounts(monkeypatch):
    from app import main, models
    from app.database import get_db

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)

    def override_get_db():
        with Session(test_engine) as session:
            yield session

    save_snapshot = main.health_scoring.save_health_snapshot

    def fail_one_account(session, account, **kwargs):
        if account.name == "Broken":
            raise RuntimeError("simulated account-specific snapshot failure")
        return save_snapshot(session, account, **kwargs)

    monkeypatch.setattr(main.health_scoring, "save_health_snapshot", fail_one_account)
    main.app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(main.app) as client:
            response = client.post(
                "/ingest/csv",
                files={
                    "file": (
                        "accounts.csv",
                        (
                            b"name,arr,segment,date,logins\n"
                            b"Broken,1000,SMB,2026-01-01,5\n"
                            b"Healthy,2000,Enterprise,2026-01-01,8\n"
                        ),
                        "text/csv",
                    )
                },
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["accounts_created"] == 1
        assert payload["accounts_updated"] == 0
        assert payload["metrics_created"] == 1
        assert len(payload["errors"]) == 1
        assert "Broken" in payload["errors"][0]

        with Session(test_engine) as session:
            accounts = session.exec(select(models.Account)).all()
            metrics = session.exec(select(models.AccountMetricsDaily)).all()
            snapshots = session.exec(select(models.HealthSnapshot)).all()

            assert [account.name for account in accounts] == ["Healthy"]
            assert len(metrics) == 1
            assert metrics[0].account_id == accounts[0].id
            assert len(snapshots) == 1
            assert snapshots[0].account_id == accounts[0].id
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        test_engine.dispose()


def test_existing_account_update_rolls_back_when_snapshot_fails(monkeypatch):
    from app import main, models
    from app.database import get_db

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)

    with Session(test_engine) as session:
        session.add(models.Account(
            name="Acme",
            arr=1000,
            segment=models.SegmentEnum.SMB,
        ))
        session.commit()

    def override_get_db():
        with Session(test_engine) as session:
            yield session

    def fail_snapshot(*args, **kwargs):
        raise RuntimeError("simulated snapshot failure")

    monkeypatch.setattr(main.health_scoring, "save_health_snapshot", fail_snapshot)
    main.app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(main.app) as client:
            response = client.post(
                "/ingest/csv",
                files={
                    "file": (
                        "accounts.csv",
                        b"name,arr,segment,date,logins\nAcme,2500,Enterprise,2026-01-02,9\n",
                        "text/csv",
                    )
                },
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["accounts_created"] == 0
        assert payload["accounts_updated"] == 0
        assert payload["metrics_created"] == 0
        assert len(payload["errors"]) == 1

        with Session(test_engine) as session:
            account = session.exec(
                select(models.Account).where(models.Account.name == "Acme")
            ).one()
            assert account.arr == 1000
            assert account.segment == models.SegmentEnum.SMB
            assert session.exec(select(models.AccountMetricsDaily)).all() == []
            assert session.exec(select(models.HealthSnapshot)).all() == []
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        test_engine.dispose()


def test_mock_data_endpoint_stays_disabled_in_production_even_when_flag_is_set(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "ENABLE_DEMO_DATA_ENDPOINT", True)
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(HTTPException) as error:
        asyncio.run(main.generate_mock_data(db=None))

    assert error.value.status_code == 404
    assert error.value.detail == "Not found"


def test_mock_data_endpoint_requires_explicit_local_environment(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "ENABLE_DEMO_DATA_ENDPOINT", True)
    monkeypatch.setenv("APP_ENV", "development")
    assert main.demo_data_endpoint_enabled()

    monkeypatch.setenv("APP_ENV", "production")
    assert not main.demo_data_endpoint_enabled()



@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("True", True),
        ("False", False),
        (" true ", True),
        (" false ", False),
        ("yes", True),
        ("no", False),
        ("1", True),
        ("0", False),
        (True, True),
        (False, False),
        (1, True),
        (0, False),
    ],
)
def test_csv_boolean_parser_handles_explicit_values(value, expected):
    from app.main import parse_csv_bool

    assert parse_csv_bool(value) is expected


@pytest.mark.parametrize("value", [None, float("nan")])
def test_csv_boolean_parser_uses_default_for_blank_values(value):
    from app.main import parse_csv_bool

    assert parse_csv_bool(value) is False


def test_csv_boolean_parser_rejects_ambiguous_values():
    from app.main import parse_csv_bool

    with pytest.raises(ValueError, match="onboarding_phase must be a boolean"):
        parse_csv_bool("sometimes")
