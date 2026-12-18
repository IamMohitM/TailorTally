# client = TestClient(app) - Removed
# Used fixture instead

def test_order_creation_and_consistency(client):
    """
    Test 1: Order Creation & Data Consistency
    - Create order with valid data
    - Verify response structure
    - Verify calculated fields (total_material_req, pending_qty)
    - Verify default values (delivered_qty = 0)
    """
    # 1. Setup Data
    tailors = client.get("/master-data/tailors").json()
    assert len(tailors) > 0, "No tailors found in master data"
    tailor_id = tailors[0]["id"]

    products = client.get("/master-data/products").json()
    assert len(products) > 0, "No products found in master data"
    product = products[0]
    product_id = product["id"]
    
    assert len(product["sizes"]) > 0, "No sizes found for product"
    size = product["sizes"][0]
    size_id = size["id"]

    # Get rule for expected material calc
    rules = client.get(f"/master-data/sizes/{size_id}/rules").json()
    # If rules exist, use the first one, else we accept default (which might be 0 or handle logic)
    # Looking at logic, rules might be optional or auto-picked? 
    # Let's pick a rule if available to be precise
    rule_id = rules[0]["id"] if rules else None
    exp_material_per_unit = rules[0]["length_required"] if rules else 0

    qty = 5
    payload = {
        "tailor_id": tailor_id,
        "notes": "TestSuite Order",
        "order_lines": [
            {
                "product_id": product_id,
                "size_id": size_id,
                "quantity": qty,
                "rule_id": rule_id
            }
        ]
    }

    # 2. Create Order
    response = client.post("/orders/", json=payload)
    assert response.status_code == 200, f"Order creation failed: {response.text}"
    order = response.json()
    
    # 3. Verify Consistency
    assert order["tailor_id"] == tailor_id
    line = order["order_lines"][0]
    
    assert line["quantity"] == qty
    assert line["pending_qty"] == qty, "Pending quantity should equal initial quantity"
    assert line["delivered_qty"] == 0, "Delivered quantity should start at 0"
    
    # Verify Material Calculation (if rule logic applies)
    if rule_id:
        assert line["material_req_per_unit"] == exp_material_per_unit
        assert line["total_material_req"] == exp_material_per_unit * qty

def test_invalid_tailor(client):
    """Test creating order with non-existent tailor ID (should fail)"""
    payload = {
        "tailor_id": 99999, 
        "order_lines": []
    }
    response = client.post("/orders/", json=payload)
    assert response.status_code != 200

def test_negative_quantity(client):
    """Test creating order with negative quantity (should fail validation)"""
    # Get valid IDs first
    resp_tailors = client.get("/master-data/tailors")
    assert resp_tailors.status_code == 200
    tailor_id = resp_tailors.json()[0]["id"]
    
    resp_products = client.get("/master-data/products")
    assert resp_products.status_code == 200
    product = resp_products.json()[0]
    
    payload = {
        "tailor_id": tailor_id,
        "order_lines": [
            {
                "product_id": product["id"],
                "size_id": product["sizes"][0]["id"],
                "quantity": -5
            }
        ]
    }
    response = client.post("/orders/", json=payload)
    assert response.status_code != 200

def test_security_edit_protection(client):
    """
    Test 3: Security - Edit Protection
    - Edit without password -> 401
    - Edit with wrong password -> 401
    - Edit with correct password -> 200
    """
    # Setup: Create an order to edit
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()
    
    create_payload = {
        "tailor_id": tailors[0]["id"],
        "order_lines": [{"product_id": products[0]["id"], "size_id": products[0]["sizes"][0]["id"], "quantity": 10}]
    }
    order = client.post("/orders/", json=create_payload).json()
    line_id = order["order_lines"][0]["id"]
    
    # Password (assuming 'admin' from seed)
    password = "admin"
    update_data = {"quantity": 20}

    # 1. No Password
    resp = client.put(f"/orders/lines/{line_id}", json=update_data)
    assert resp.status_code == 401, "Should require password"

    # 2. Wrong Password
    resp = client.put(f"/orders/lines/{line_id}", json=update_data, headers={"X-Admin-Password": "wrong"})
    assert resp.status_code == 401, "Should reject wrong password"

    # 3. Correct Password
    resp = client.put(f"/orders/lines/{line_id}", json=update_data, headers={"X-Admin-Password": password})
    assert resp.status_code == 200, "Should match password"
    updated_line = resp.json()
    assert updated_line["quantity"] == 20
    assert updated_line["pending_qty"] == 20 # Logic check: update pending if no delivery

def test_security_delete_protection(client):
    """
    Test 4: Security - Delete Protection
    - Delete without password -> 401
    - Delete with wrong password -> 401
    - Delete with correct password -> 200
    """
    # Setup: Create an order to delete
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()
    
    create_payload = {
        "tailor_id": tailors[0]["id"],
        "order_lines": [{"product_id": products[0]["id"], "size_id": products[0]["sizes"][0]["id"], "quantity": 10}]
    }
    order = client.post("/orders/", json=create_payload).json()
    line_id = order["order_lines"][0]["id"]
    
    password = "admin"

    # 1. No Password
    resp = client.delete(f"/orders/lines/{line_id}")
    assert resp.status_code == 401, "Should require password"

    # 2. Wrong Password
    resp = client.delete(f"/orders/lines/{line_id}", headers={"X-Admin-Password": "wrong"})
    assert resp.status_code == 401, "Should reject wrong password"

    # 3. Correct Password
    resp = client.delete(f"/orders/lines/{line_id}", headers={"X-Admin-Password": password})
    assert resp.status_code == 200, "Should allow delete with password"
    
    # Verify deletion
    # Assuming GET /orders/{id} returns the order, check lines?
    # Or fetch key again
    # If the endpoint truly deletes the line, fetching the order might show it empty or it might be cascade deleted?
    # Simpler check: accessing the line directly via an endpoint if it existed, or check order lines count.
    
    # Refetch order
    refetch = client.get(f"/orders/{order['id']}")
    if refetch.status_code == 200:
        # If order still exists, check lines
        curr_lines = refetch.json()["order_lines"]
        assert len(curr_lines) == 0, "Line should be deleted"

def test_delete_delivery(client):
    """
    Test 5: Delete Delivery
    - Delete without password -> 401
    - Delete with wrong password -> 401
    - Delete with correct password -> 200
    - Verify delivery is gone and quantities/status are updated
    """
    # Setup: Create an order to delete
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()
    
    create_payload = {
        "tailor_id": tailors[0]["id"],
        "order_lines": [{"product_id": products[0]["id"], "size_id": products[0]["sizes"][0]["id"], "quantity": 10}]
    }
    order = client.post("/orders/", json=create_payload).json()
    line_id = order["order_lines"][0]["id"]

    # Record delivery
    delivery_payload = {"quantity_delivered": 5}
    delivery_resp = client.post(f"/orders/lines/{line_id}/deliveries", json=delivery_payload)
    assert delivery_resp.status_code == 200
    delivery_id = delivery_resp.json()["id"]

    password = "admin"

    # 1. No Password
    resp = client.delete(f"/orders/deliveries/{delivery_id}")
    assert resp.status_code == 401

    # 2. Wrong Password
    resp = client.delete(f"/orders/deliveries/{delivery_id}", headers={"X-Admin-Password": "wrong"})
    assert resp.status_code == 401

    # 3. Correct Password
    resp = client.delete(f"/orders/deliveries/{delivery_id}", headers={"X-Admin-Password": password})
    assert resp.status_code == 200
    
    # 4. Verify Refetch
    refetch = client.get(f"/orders/{order['id']}").json()
    refetch_line = refetch["order_lines"][0]
    assert len(refetch_line["deliveries"]) == 0
    assert refetch_line["pending_qty"] == 10
    assert refetch_line["delivered_qty"] == 0
    assert refetch["status"] == "Pending"

def test_order_refresh_master_data(client, db):
    """
    Test 6: Refresh Master Data Estimates
    - Create an order using a size rule
    - Update the rule's length_required directly in the DB to simulate master data changes
    - Call POST /orders/{id}/refresh
    - Verify that order line calculations (material_req_per_unit and total_material_req) are updated
    """
    from app import models

    # 1. Setup: get tailor, product, size, and rule
    tailors = client.get("/master-data/tailors").json()
    tailor_id = tailors[0]["id"]
    
    products = client.get("/master-data/products").json()
    product = products[0]
    size = product["sizes"][0]
    size_id = size["id"]
    
    rules = client.get(f"/master-data/sizes/{size_id}/rules").json()
    assert len(rules) > 0, "Need at least one rule for size"
    rule_id = rules[0]["id"]
    original_length = rules[0]["length_required"]
    
    # 2. Create order
    qty = 10
    payload = {
        "tailor_id": tailor_id,
        "order_lines": [
            {
                "product_id": product["id"],
                "size_id": size_id,
                "quantity": qty,
                "rule_id": rule_id
            }
        ]
    }
    
    response = client.post("/orders/", json=payload)
    assert response.status_code == 200
    order = response.json()
    order_id = order["id"]
    
    line = order["order_lines"][0]
    assert line["material_req_per_unit"] == original_length
    assert line["total_material_req"] == original_length * qty
    
    # 3. Modify rule directly in database to simulate admin updating master data
    new_length = original_length + 0.5
    db_rule = db.query(models.MaterialRule).filter(models.MaterialRule.id == rule_id).first()
    db_rule.length_required = new_length
    db.commit()
    
    # 4. Refresh order estimates from master data
    refresh_response = client.post(f"/orders/{order_id}/refresh")
    assert refresh_response.status_code == 200
    refreshed_order = refresh_response.json()
    
    # 5. Verify updated calculations
    refreshed_line = refreshed_order["order_lines"][0]
    assert refreshed_line["material_req_per_unit"] == new_length
    assert refreshed_line["total_material_req"] == new_length * qty


def test_create_order_atomic_rollback_on_invalid_line(client):
    """If any order line fails rule lookup, no orphaned empty order is committed."""
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()
    tailor_id = tailors[0]["id"]
    product = products[0]
    valid_size = product["sizes"][0]

    # Create a new size with NO material rules
    no_rule_size = client.post(
        f"/master-data/products/{product['id']}/sizes",
        json={"label": "NO_RULE_SIZE", "order_index": 999},
    ).json()

    orders_before = len(client.get("/orders/").json())

    resp = client.post(
        "/orders/",
        json={
            "tailor_id": tailor_id,
            "order_lines": [
                {"product_id": product["id"], "size_id": valid_size["id"], "quantity": 5},
                {"product_id": product["id"], "size_id": no_rule_size["id"], "quantity": 3},
            ],
        },
    )
    assert resp.status_code == 400
    assert "NO_RULE_SIZE" in resp.json()["detail"]

    orders_after = len(client.get("/orders/").json())
    assert orders_after == orders_before, "Orphaned order was committed despite line failure"


def test_order_status_recalculates_on_line_edit_and_delete(client):
    """Editing line quantity or deleting a line keeps parent order status accurate."""
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()
    tailor_id = tailors[0]["id"]
    product = products[0]
    size1 = product["sizes"][0]
    size2 = product["sizes"][1]

    # 1. Single-line order: deliver 10/10 -> Completed
    order = client.post(
        "/orders/",
        json={
            "tailor_id": tailor_id,
            "order_lines": [{"product_id": product["id"], "size_id": size1["id"], "quantity": 10}],
        },
    ).json()
    order_id = order["id"]
    line_id = order["order_lines"][0]["id"]

    assert client.post(
        f"/orders/lines/{line_id}/deliveries",
        json={"quantity_delivered": 10},
    ).status_code == 200
    assert client.get(f"/orders/{order_id}").json()["status"] == "Completed"

    # Increase quantity to 15 -> should revert to In Progress
    assert client.put(
        f"/orders/lines/{line_id}",
        json={"quantity": 15},
        headers={"X-Admin-Password": "admin"},
    ).status_code == 200
    assert client.get(f"/orders/{order_id}").json()["status"] == "In Progress"

    # Reduce quantity back to 10 -> should return to Completed
    assert client.put(
        f"/orders/lines/{line_id}",
        json={"quantity": 10},
        headers={"X-Admin-Password": "admin"},
    ).status_code == 200
    assert client.get(f"/orders/{order_id}").json()["status"] == "Completed"

    # 2. Two-line order: complete line 1 (In Progress), then delete incomplete line 2 -> Completed
    order2 = client.post(
        "/orders/",
        json={
            "tailor_id": tailor_id,
            "order_lines": [
                {"product_id": product["id"], "size_id": size1["id"], "quantity": 5},
                {"product_id": product["id"], "size_id": size2["id"], "quantity": 5},
            ],
        },
    ).json()
    line2_1 = order2["order_lines"][0]["id"]
    line2_2 = order2["order_lines"][1]["id"]

    assert client.post(
        f"/orders/lines/{line2_1}/deliveries",
        json={"quantity_delivered": 5},
    ).status_code == 200
    assert client.get(f"/orders/{order2['id']}").json()["status"] == "In Progress"

    assert client.delete(
        f"/orders/lines/{line2_2}",
        headers={"X-Admin-Password": "admin"},
    ).status_code == 200
    assert client.get(f"/orders/{order2['id']}").json()["status"] == "Completed"


def test_delivery_rejects_zero_and_negative_quantity(client):
    """POST /orders/lines/{id}/deliveries rejects zero or negative quantities."""
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()

    order = client.post(
        "/orders/",
        json={
            "tailor_id": tailors[0]["id"],
            "order_lines": [
                {"product_id": products[0]["id"], "size_id": products[0]["sizes"][0]["id"], "quantity": 10}
            ],
        },
    ).json()
    line_id = order["order_lines"][0]["id"]

    zero_resp = client.post(f"/orders/lines/{line_id}/deliveries", json={"quantity_delivered": 0})
    assert zero_resp.status_code == 422

    neg_resp = client.post(f"/orders/lines/{line_id}/deliveries", json={"quantity_delivered": -3})
    assert neg_resp.status_code == 422


def test_order_validation_mismatched_size_invalid_status_and_tailor(client):
    """Order creation/update rejects mismatched product/size, invalid status, and unknown tailor."""
    tailors = client.get("/master-data/tailors").json()
    products = client.get("/master-data/products").json()
    assert len(products) >= 2
    p1, p2 = products[0], products[1]

    # Size from p2 paired with p1 should return 400 with clear message
    bad_pair = client.post(
        "/orders/",
        json={
            "tailor_id": tailors[0]["id"],
            "order_lines": [
                {"product_id": p1["id"], "size_id": p2["sizes"][0]["id"], "quantity": 2}
            ],
        },
    )
    assert bad_pair.status_code == 400
    assert "does not belong" in bad_pair.json()["detail"].lower()

    # Create valid order to test PUT /orders/{id} validation
    order = client.post(
        "/orders/",
        json={
            "tailor_id": tailors[0]["id"],
            "order_lines": [
                {"product_id": p1["id"], "size_id": p1["sizes"][0]["id"], "quantity": 2}
            ],
        },
    ).json()

    # Invalid status -> 422
    bad_status = client.put(
        f"/orders/{order['id']}",
        json={"status": "Cancelled"},
        headers={"X-Admin-Password": "admin"},
    )
    assert bad_status.status_code == 422

    # Non-existent tailor_id -> 400 (not 500)
    bad_tailor = client.put(
        f"/orders/{order['id']}",
        json={"tailor_id": 999999},
        headers={"X-Admin-Password": "admin"},
    )
    assert bad_tailor.status_code == 400
    assert "tailor" in bad_tailor.json()["detail"].lower()


