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
