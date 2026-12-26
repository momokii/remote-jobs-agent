"""Profile service tests: CRUD, encryption, criteria, resumes, validation."""

from __future__ import annotations

import pytest

from remote_jobs_agent.errors import NotFoundError, ValidationError
from remote_jobs_agent.services.profiles import (
    MAX_RESUME_BYTES,
    validate_delivery_config,
    validate_llm_settings,
    validate_profile_data,
    validate_schedule_config,
)


def test_profile_crud_archive_delete_and_isolation(env, owner, member) -> None:
    profiles = env.services.profiles
    first = profiles.create_profile(owner.id, name="Backend Go")
    second = profiles.create_profile(owner.id, name="Backend Go")
    assert first.slug == "backend-go"
    assert second.slug.startswith("backend-go-")
    assert [p.id for p in profiles.list_profiles(owner.id)] == [first.id, second.id]
    assert len(profiles.list_profiles(member.id)) == 0

    updated = profiles.update_profile(owner.id, first.id, name="Backend Go Updated")
    assert updated.name == "Backend Go Updated"
    profiles.archive_profile(owner.id, first.id)
    assert [p.id for p in profiles.list_profiles(owner.id)] == [second.id]
    assert len(profiles.list_profiles(owner.id, include_archived=True)) == 2
    profiles.archive_profile(owner.id, first.id, archived=False)
    assert len(profiles.list_profiles(owner.id)) == 2

    with pytest.raises(NotFoundError):
        profiles.get_profile(member.id, first.id)
    with pytest.raises(NotFoundError):
        profiles.update_profile(member.id, first.id, name="Hijack")
    profiles.delete_profile(owner.id, first.id)
    assert [p.id for p in profiles.list_profiles(owner.id)] == [second.id]


def test_profile_data_encrypted_and_missing_fields_stay_empty(env, owner) -> None:
    profile = env.services.profiles.create_profile(owner.id, name="Backend")
    data = env.services.profiles.set_profile_data(
        owner.id,
        profile.id,
        {
            "full_name": "Example Candidate",
            "email": "example@example.invalid",
            "phone": "",
            "location": "Example City",
            "links": ["https://example.invalid/portfolio"],
            "standard_answers": {"notice": "Two weeks"},
        },
    )
    assert data.profile_data["full_name"] == "Example Candidate"
    assert data.profile_data["work_authorization"] == ""
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT profile_data_ciphertext FROM profiles WHERE id = ?", (profile.id,)
        ).fetchone()
        assert row["profile_data_ciphertext"].startswith("v1:")
        assert "Example Candidate" not in row["profile_data_ciphertext"]
        assert "example@example.invalid" not in row["profile_data_ciphertext"]

    loaded = env.services.profiles.get_profile_data(owner.id, profile.id)
    assert loaded["full_name"] == "Example Candidate"
    assert loaded["standard_answers"] == {"notice": "Two weeks"}
    with pytest.raises(ValidationError):
        validate_profile_data({"email": "not-an-email"})
    with pytest.raises(ValidationError):
        validate_profile_data({"links": ["ftp://example.invalid"]})
    with pytest.raises(ValidationError):
        validate_profile_data({"standard_answers": {"a": 1}})
    with pytest.raises(NotFoundError):
        env.services.profiles.get_profile_data("wrong-account", profile.id)


def test_criteria_import_export_v1_and_v2(env, owner) -> None:
    profile = env.services.profiles.create_profile(owner.id, name="Backend")
    imported = env.services.profiles.import_criteria(
        owner.id,
        profile.id,
        {"version": 1, "skills_any": ["Go"], "limit": 10},
    )
    assert imported.criteria.skills_any == ("go",)
    exported = env.services.profiles.export_criteria(owner.id, profile.id)
    assert exported["version"] == 2
    v2 = env.services.profiles.import_criteria(
        owner.id,
        profile.id,
        {
            "version": 2,
            "salary_min": 100000,
            "salary_currency": "usd",
            "exclude_companies": ["Bad Co"],
        },
    )
    assert v2.criteria.salary_min == 100000
    assert v2.criteria.salary_currency == "USD"
    assert v2.criteria.exclude_companies == ("bad co",)
    with pytest.raises(ValidationError):
        env.services.profiles.import_criteria(owner.id, profile.id, "{bad json")


def test_resume_upload_replace_delete_encrypted(env, owner) -> None:
    profiles = env.services.profiles
    profile = profiles.create_profile(owner.id, name="Backend")
    pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n" + b"x" * 200
    info = profiles.upload_resume(
        owner.id, profile.id, filename="resume.pdf", content_type="application/pdf", data=pdf
    )
    assert info.size_bytes == len(pdf)
    assert profiles.get_resume_bytes(owner.id, profile.id) == pdf
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT storage_path FROM profile_resumes WHERE id = ?", (info.id,)
        ).fetchone()
    path = env.settings.data_dir / row["storage_path"]
    assert path.exists()
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_bytes().startswith(b"RJA1")
    assert pdf not in path.read_bytes()
    with pytest.raises(NotFoundError):
        profiles.get_resume_bytes("wrong-account", profile.id)

    # Replace removes old file.
    pdf2 = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n" + b"y" * 50
    info2 = profiles.upload_resume(
        owner.id, profile.id, filename="resume2.pdf", content_type="application/pdf", data=pdf2
    )
    assert not path.exists()
    assert profiles.get_resume_bytes(owner.id, profile.id) == pdf2
    assert profiles.get_resume_info(owner.id, profile.id).id == info2.id

    profiles.delete_resume(owner.id, profile.id)
    assert profiles.get_resume_info(owner.id, profile.id) is None
    with pytest.raises(NotFoundError):
        profiles.get_resume_bytes(owner.id, profile.id)

    with pytest.raises(ValidationError):
        profiles.upload_resume(
            owner.id, profile.id, filename="x.pdf", content_type="application/pdf", data=b"notpdf"
        )
    with pytest.raises(ValidationError):
        profiles.upload_resume(
            owner.id,
            profile.id,
            filename="x.exe",
            content_type="application/octet-stream",
            data=b"x",
        )
    with pytest.raises(ValidationError):
        profiles.upload_resume(
            owner.id,
            profile.id,
            filename="big.pdf",
            content_type="application/pdf",
            data=b"%PDF-" + b"x" * (MAX_RESUME_BYTES + 1),
        )


def test_delete_profile_removes_resume_files(env, owner) -> None:
    profiles = env.services.profiles
    profile = profiles.create_profile(owner.id, name="Backend")
    profiles.upload_resume(
        owner.id,
        profile.id,
        filename="resume.pdf",
        content_type="application/pdf",
        data=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n",
    )
    with env.services.db.connect() as conn:
        row = conn.execute("SELECT storage_path FROM profile_resumes").fetchone()
    path = env.settings.data_dir / row["storage_path"]
    assert path.exists()
    profiles.delete_profile(owner.id, profile.id)
    assert not path.exists()
    with pytest.raises(NotFoundError):
        profiles.get_profile(owner.id, profile.id)


def test_settings_validation_and_seed_demo(env, owner) -> None:
    assert validate_llm_settings({}) == {
        "enabled": False,
        "allow_profile_data": False,
        "ranking_enabled": False,
        "max_tokens_per_call": 3000,
    }
    with pytest.raises(ValidationError):
        validate_llm_settings({"allow_profile_data": True})
    with pytest.raises(ValidationError):
        validate_llm_settings({"enabled": True, "unknown": 1})
    with pytest.raises(ValidationError):
        validate_llm_settings({"enabled": True, "max_calls_per_run": 0})
    with pytest.raises(ValidationError):
        validate_llm_settings({"enabled": True, "max_tokens_per_call": 100})
    assert (
        validate_llm_settings({"enabled": True, "max_tokens_per_call": 2000})["max_tokens_per_call"]
        == 2000
    )
    assert validate_schedule_config({"mode": "manual"}) == {"mode": "manual"}
    assert (
        validate_schedule_config(
            {"mode": "daily", "time": "09:30", "timezone": "Asia/Jakarta", "enabled": True}
        )["timezone"]
        == "Asia/Jakarta"
    )
    with pytest.raises(ValidationError):
        validate_schedule_config({"mode": "daily", "time": "25:00", "timezone": "UTC"})
    with pytest.raises(ValidationError):
        validate_schedule_config({"mode": "interval", "interval_minutes": 5, "timezone": "UTC"})
    with pytest.raises(ValidationError):
        validate_schedule_config(
            {"mode": "weekly", "time": "09:00", "weekday": 9, "timezone": "UTC"}
        )
    with pytest.raises(ValidationError):
        validate_schedule_config({"mode": "daily", "time": "09:00", "timezone": "Mars/Olympus"})
    assert validate_delivery_config({"email_enabled": True})["email_enabled"] is True
    with pytest.raises(ValidationError):
        validate_delivery_config({"in_app": False})

    profiles = env.services.profiles
    seeded = profiles.seed_demo(owner.id)
    assert len(seeded) == 2
    assert all(p.name.startswith("Example ") for p in seeded)
    again = profiles.seed_demo(owner.id)
    assert [p.id for p in again] == [p.id for p in seeded]
    assert profiles.get_profile_data(owner.id, seeded[0].id)["email"].endswith("@example.invalid")
