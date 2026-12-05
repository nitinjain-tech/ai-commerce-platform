import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.core.security import hash_password
from app.domains.auth.models import Membership, User
from app.domains.tenants.models import Tenant


@pytest.mark.asyncio
async def test_persistent_media_upload_and_serve(
    client: AsyncClient,
    db_session: AsyncSession,
    seed_tenant: Tenant,
):
    admin = User(
        id=uuid.uuid4(),
        email="mediaadmin@example.com",
        password_hash=hash_password("AdminPass123!"),
        display_name="Media Admin",
        is_active=True,
        is_platform_admin=False,
    )
    db_session.add(admin)
    await db_session.flush()
    db_session.add(
        Membership(
            user_id=admin.id,
            tenant_id=seed_tenant.id,
            role="store_admin",
            is_active=True,
        )
    )
    await db_session.commit()

    token = create_access_token(
        user_id=admin.id,
        email=admin.email,
        is_platform_admin=False,
    )

    sample_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    upload_res = await client.post(
        f"/api/v1/admin/stores/{seed_tenant.slug}/storage/upload",
        files={"file": ("basket.png", sample_png, "image/png")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert upload_res.status_code == 200
    body = upload_res.json()
    assert body["url"].startswith("/api/v1/media/")

    get_res = await client.get(body["url"])
    assert get_res.status_code == 200
    assert get_res.headers["content-type"] == "image/png"
    assert get_res.content == sample_png
