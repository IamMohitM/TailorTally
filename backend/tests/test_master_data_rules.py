from io import BytesIO


def test_direct_rule_mutation_endpoints_disabled(client):
    """Material rules cannot be created, updated, or deleted via direct endpoints."""
    products = client.get("/master-data/products").json()
    assert len(products) > 0
    size = next(s for p in products for s in p["sizes"] if s["material_rules"])
    size_id = size["id"]
    rule_id = size["material_rules"][0]["id"]

    # GET remains available for reading rules
    get_resp = client.get(f"/master-data/sizes/{size_id}/rules")
    assert get_resp.status_code == 200

    # POST /sizes/{size_id}/rules is not allowed (only GET exists)
    post_resp = client.post(
        f"/master-data/sizes/{size_id}/rules",
        json={"fabric_width_inches": 36, "length_required": 2.5, "unit": "meters"},
    )
    assert post_resp.status_code == 405

    # PUT and DELETE /rules/{rule_id} are removed
    put_resp = client.put(
        f"/master-data/rules/{rule_id}",
        json={"fabric_width_inches": 36, "length_required": 2.5, "unit": "meters"},
    )
    assert put_resp.status_code == 404

    delete_resp = client.delete(f"/master-data/rules/{rule_id}")
    assert delete_resp.status_code == 404


def test_rules_updated_via_csv_upload(client):
    """Material rules are created and updated via CSV/Excel upload."""
    csv_initial = (
        "Product Name,Category,Size Label,Size Order Index,Fabric Width (Inches),Length Required,Unit\n"
        "Test Coat,Outerwear,M,1,36,2.1,meters\n"
    ).encode("utf-8")

    resp = client.post(
        "/master-data/upload",
        files={"file": ("rules.csv", BytesIO(csv_initial), "text/csv")},
    )
    assert resp.status_code == 200
    assert resp.json()["stats"]["rules_created"] == 1

    csv_update = (
        "Product Name,Category,Size Label,Size Order Index,Fabric Width (Inches),Length Required,Unit\n"
        "Test Coat,Outerwear,M,1,36,2.4,meters\n"
    ).encode("utf-8")

    resp = client.post(
        "/master-data/upload",
        files={"file": ("rules.csv", BytesIO(csv_update), "text/csv")},
    )
    assert resp.status_code == 200
    assert resp.json()["stats"]["rules_updated"] == 1

    products = client.get("/master-data/products").json()
    coat = next(p for p in products if p["name"] == "Test Coat")
    assert coat["sizes"][0]["material_rules"][0]["length_required"] == 2.4


def test_update_tailor_persists_changes(client):
    """PUT /master-data/tailors/{id} commits changes and handles duplicate names cleanly."""
    tailors = client.get("/master-data/tailors").json()
    assert len(tailors) >= 2
    target = tailors[0]
    other = tailors[1]

    update_resp = client.put(
        f"/master-data/tailors/{target['id']}",
        json={
            "name": target["name"],
            "phone": "9876543210",
            "email": "tailor@example.com",
            "is_active": True,
        },
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["email"] == "tailor@example.com"
    assert update_resp.json()["phone"] == "9876543210"

    # Re-fetch from DB to verify commit actually happened
    refreshed = client.get("/master-data/tailors").json()
    saved = next(t for t in refreshed if t["id"] == target["id"])
    assert saved["email"] == "tailor@example.com"
    assert saved["phone"] == "9876543210"

    # Duplicate name should return 400 with a descriptive message, not 500
    dup_resp = client.put(
        f"/master-data/tailors/{target['id']}",
        json={"name": other["name"], "phone": "9876543210", "email": "tailor@example.com"},
    )
    assert dup_resp.status_code == 400
    assert "already exists" in dup_resp.json()["detail"].lower()


def test_csv_upload_skips_blank_and_nan_rows_and_accepts_uppercase_ext(client):
    """CSV upload ignores blank/NaN/negative rows and supports uppercase file extensions."""
    csv_data = (
        "Product Name,Category,Size Label,Size Order Index,Fabric Width (Inches),Length Required,Unit\n"
        "Clean Tunic,Uniform,30,1,36,1.8,meters\n"
        ",,,,,,meters\n"
        "Missing Length,Uniform,32,2,36,,meters\n"
        "Negative Length,Uniform,34,3,36,-1.5,meters\n"
    ).encode("utf-8")

    resp = client.post(
        "/master-data/upload",
        files={"file": ("MASTER_DATA.CSV", BytesIO(csv_data), "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    stats = resp.json()["stats"]
    assert stats["products_created"] == 1
    assert stats["rules_created"] == 1
    assert stats["rows_skipped"] == 3

    products = client.get("/master-data/products").json()
    names = [p["name"] for p in products]
    assert "Clean Tunic" in names
    assert "nan" not in [n.lower() for n in names]
    assert "Missing Length" not in names
    assert "Negative Length" not in names


def test_duplicate_product_tailor_and_delete_in_use_size_return_400(client):
    """Duplicate product/tailor names and deleting an in-use size return HTTP 400 (not 500)."""
    products = client.get("/master-data/products").json()
    tailors = client.get("/master-data/tailors").json()
    existing_product = products[0]
    existing_tailor = tailors[0]

    dup_prod = client.post("/master-data/products", json={"name": existing_product["name"], "category": "General"})
    assert dup_prod.status_code == 400
    assert "already exists" in dup_prod.json()["detail"].lower()

    dup_tailor = client.post("/master-data/tailors", json={"name": existing_tailor["name"]})
    assert dup_tailor.status_code == 400
    assert "already exists" in dup_tailor.json()["detail"].lower()

    # Use a size in an order, then attempt to delete that size
    used_size = existing_product["sizes"][0]
    order_resp = client.post(
        "/orders/",
        json={
            "tailor_id": existing_tailor["id"],
            "order_lines": [
                {"product_id": existing_product["id"], "size_id": used_size["id"], "quantity": 2}
            ],
        },
    )
    assert order_resp.status_code == 200

    del_size = client.delete(f"/master-data/sizes/{used_size['id']}")
    assert del_size.status_code == 400
    assert "existing orders" in del_size.json()["detail"].lower()
