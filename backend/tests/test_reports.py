import pytest
from app import models
from datetime import datetime

def test_cloth_tally_report_structure(client, db):
    # Setup test entities
    tailor = models.Tailor(name="Test Tailor 1", phone="123456", email="test@tailor.com")
    school_a = models.School(name="Test School Alpha")
    school_b = models.School(name="Test School Beta")
    product = models.Product(name="Uniform Shirt")
    db.add_all([tailor, school_a, school_b, product])
    db.commit()

    size = models.Size(product_id=product.id, label="M")
    db.add(size)
    db.commit()

    # Create an order on 2026-03-01
    order1 = models.Order(
        tailor_id=tailor.id,
        status="In Progress",
        created_at=datetime(2026, 3, 1, 10, 0, 0),
        slip_no="SLIP-001"
    )
    db.add(order1)
    db.commit()

    # Add line 1: School Alpha, 10 qty, 2.0 m/unit = 20.0 total req, 25.0 given cloth
    line1 = models.OrderLine(
        order_id=order1.id,
        product_id=product.id,
        size_id=size.id,
        school_id=school_a.id,
        fabric_width_inches=36,
        material_req_per_unit=2.0,
        unit="meters",
        quantity=10,
        total_material_req=20.0,
        given_cloth=25.0
    )
    # Add line 2: School Beta, 5 qty, 1.5 m/unit = 7.5 total req, 5.0 given cloth
    line2 = models.OrderLine(
        order_id=order1.id,
        product_id=product.id,
        size_id=size.id,
        school_id=school_b.id,
        fabric_width_inches=36,
        material_req_per_unit=1.5,
        unit="meters",
        quantity=5,
        total_material_req=7.5,
        given_cloth=5.0
    )
    db.add_all([line1, line2])
    db.commit()

    # Deliver 6 pieces for line 1
    delivery = models.Delivery(
        order_line_id=line1.id,
        quantity_delivered=6,
        date_delivered=datetime(2026, 3, 2, 10, 0, 0)
    )
    db.add(delivery)
    db.commit()

    # 1. Test overall report without filters
    response = client.get("/reports/cloth-tally")
    assert response.status_code == 200
    data = response.json()

    assert "overall_summary" in data
    assert "tailor_summaries" in data
    assert "school_details" in data
    assert "filters" in data

    # Find Test Tailor 1
    tailor_summary = next((t for t in data["tailor_summaries"] if t["tailor_id"] == tailor.id), None)
    assert tailor_summary is not None
    assert tailor_summary["tailor_name"] == "Test Tailor 1"
    assert tailor_summary["total_pieces_ordered"] >= 15
    assert tailor_summary["total_pieces_delivered"] >= 6
    assert tailor_summary["total_cloth_given"] >= 30.0
    assert tailor_summary["total_cloth_required"] >= 27.5
    assert "Test School Alpha" in tailor_summary["schools_involved"]
    assert "Test School Beta" in tailor_summary["schools_involved"]

    # 2. Test School Filter (School Alpha only)
    response_school = client.get(f"/reports/cloth-tally?school_id={school_a.id}")
    assert response_school.status_code == 200
    data_school = response_school.json()

    assert data_school["filters"]["school_id"] == school_a.id
    assert data_school["filters"]["school_name"] == "Test School Alpha"

    school_entry = next((s for s in data_school["school_details"] if s["school_id"] == school_a.id), None)
    assert school_entry is not None
    assert school_entry["total_pieces_ordered"] == 10
    assert school_entry["total_pieces_delivered"] == 6
    assert school_entry["total_pieces_pending"] == 4
    assert school_entry["total_cloth_given"] == 25.0
    assert school_entry["total_cloth_required"] == 20.0
    assert school_entry["cloth_balance"] == 5.0
    assert len(school_entry["items"]) == 1
    assert school_entry["items"][0]["quantity"] == 10
    assert school_entry["items"][0]["delivered_qty"] == 6

    # 3. Test Date Filter (Matching range)
    response_date = client.get("/reports/cloth-tally?start_date=2026-03-01&end_date=2026-03-05")
    assert response_date.status_code == 200
    data_date = response_date.json()
    assert any(t["tailor_id"] == tailor.id for t in data_date["tailor_summaries"])

    # 4. Test Date Filter (Non-matching range)
    response_nomatch = client.get("/reports/cloth-tally?start_date=2025-01-01&end_date=2025-01-31")
    assert response_nomatch.status_code == 200
    data_nomatch = response_nomatch.json()
    assert not any(t["tailor_id"] == tailor.id for t in data_nomatch["tailor_summaries"])

    # 5. Test Tailor Filter
    response_tailor = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}")
    assert response_tailor.status_code == 200
    data_tailor = response_tailor.json()
    assert len(data_tailor["tailor_summaries"]) == 1
    assert data_tailor["tailor_summaries"][0]["tailor_id"] == tailor.id

    # 6. Test PDF report download endpoint
    response_pdf = client.get("/reports/cloth-tally/pdf")
    assert response_pdf.status_code == 200
    assert response_pdf.headers["content-type"] == "application/pdf"
    assert "attachment; filename=" in response_pdf.headers.get("content-disposition", "")
    assert len(response_pdf.content) > 500
    assert response_pdf.content.startswith(b"%PDF")

    # 7. Test PDF report with filters (school, tailor, date range)
    response_pdf_filt = client.get(f"/reports/cloth-tally/pdf?school_id={school_a.id}&tailor_id={tailor.id}&start_date=2026-03-01&end_date=2026-03-05")
    assert response_pdf_filt.status_code == 200
    assert response_pdf_filt.headers["content-type"] == "application/pdf"
    assert len(response_pdf_filt.content) > 500
    assert response_pdf_filt.content.startswith(b"%PDF")

    # 8. Test PDF report with empty / non-matching results
    response_pdf_empty = client.get("/reports/cloth-tally/pdf?start_date=2020-01-01&end_date=2020-01-02")
    assert response_pdf_empty.status_code == 200
    assert response_pdf_empty.headers["content-type"] == "application/pdf"
    assert len(response_pdf_empty.content) > 500
    assert response_pdf_empty.content.startswith(b"%PDF")


def test_hashlib_compat_usedforsecurity_rejection():
    """Verify that hashlib_compat gracefully handles Python 3.8 / OpenSSL builds that reject usedforsecurity."""
    import hashlib
    from app import hashlib_compat

    # Force patch re-application
    hashlib_compat.apply_hashlib_compat_patch()

    # Calling with data and usedforsecurity=False should succeed and return a valid hash
    h1 = hashlib.md5(b"test data", usedforsecurity=False)
    assert h1.hexdigest() == "eb733a00c0c9d336e65691a37ab54293"

    # Calling without data (empty init) and usedforsecurity=False should also succeed
    h2 = hashlib.md5(usedforsecurity=False)
    h2.update(b"test data")
    assert h2.hexdigest() == "eb733a00c0c9d336e65691a37ab54293"

    # Calling sha1/sha256 with usedforsecurity=False
    h_sha = hashlib.sha1(b"test data", usedforsecurity=False)
    assert h_sha.hexdigest() == "f48dd853820860816c75d54d0f584dc863327a7c"

    # Invalid type should still raise TypeError even when usedforsecurity is passed
    with pytest.raises(TypeError):
        hashlib.md5(12345, usedforsecurity=False)

    # Test simulating an underlying function raising keyword argument rejection
    orig_fn = hashlib.md5
    calls_kw = []

    def mock_kw_broken(*args, **kwargs):
        calls_kw.append(kwargs.copy())
        if "usedforsecurity" in kwargs:
            raise TypeError("usedforsecurity is an invalid keyword argument for openssl_md5()")
        return orig_fn(*args, **kwargs)

    safe_fn_kw = hashlib_compat._make_safe(mock_kw_broken)
    result_kw = safe_fn_kw(b"test data", usedforsecurity=False)
    assert result_kw.hexdigest() == "eb733a00c0c9d336e65691a37ab54293"
    assert len(calls_kw) == 2

    # Test simulating C-level argument count error in Python 3.8
    calls_argcount = []

    def mock_argcount_broken(*args, **kwargs):
        calls_argcount.append(kwargs.copy())
        if "usedforsecurity" in kwargs:
            raise TypeError("openssl_md5() takes at most 1 argument (2 given)")
        return orig_fn(*args, **kwargs)

    safe_fn_argcount = hashlib_compat._make_safe(mock_argcount_broken)
    result_argcount = safe_fn_argcount(b"test data", usedforsecurity=False)
    assert result_argcount.hexdigest() == "eb733a00c0c9d336e65691a37ab54293"
    assert len(calls_argcount) == 2


def test_pdf_generation_under_simulated_python38_windows(client):
    """
    Simulates the exact runtime environment of a remote Windows machine running Python 3.8 / OpenSSL
    where hashlib.md5 raises TypeError when called with usedforsecurity=False.
    Verifies that the PDF endpoint succeeds and returns valid PDF binary data without crashing.
    """
    import hashlib
    from app import hashlib_compat

    real_md5 = hashlib.md5

    def broken_windows_py38_md5(*args, **kwargs):
        if "usedforsecurity" in kwargs:
            raise TypeError("usedforsecurity is an invalid keyword argument for openssl_md5()")
        return real_md5(*args, **kwargs)

    # Wrap the simulated broken function with our compatibility wrapper
    hashlib.md5 = hashlib_compat._make_safe(broken_windows_py38_md5)

    try:
        response = client.get("/reports/cloth-tally/pdf")
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.content.startswith(b"%PDF")
        assert len(response.content) > 500
    finally:
        # Restore real md5
        hashlib.md5 = real_md5
        hashlib_compat.apply_hashlib_compat_patch()


def test_cloth_tally_report_status_filter_and_pdf(client, db):
    tailor = models.Tailor(name="Status Filter Tailor")
    school = models.School(name="Status Filter School")
    product = models.Product(name="Status Filter Shirt")
    db.add_all([tailor, school, product])
    db.commit()

    size = models.Size(product_id=product.id, label="L")
    db.add(size)
    db.commit()

    # Order 1: In Progress (10 qty, 20.0 req, 22.0 given, 4 delivered)
    order_ip = models.Order(
        tailor_id=tailor.id,
        status="In Progress",
        created_at=datetime(2026, 4, 1, 10, 0, 0),
        slip_no="SLIP-IP"
    )
    # Order 2: Completed (5 qty, 10.0 req, 10.0 given, 5 delivered)
    order_comp = models.Order(
        tailor_id=tailor.id,
        status="Completed",
        created_at=datetime(2026, 4, 2, 10, 0, 0),
        slip_no="SLIP-COMP"
    )
    # Order 3: Pending (8 qty, 16.0 req, 16.0 given, 0 delivered)
    order_pend = models.Order(
        tailor_id=tailor.id,
        status="Pending",
        created_at=datetime(2026, 4, 3, 10, 0, 0),
        slip_no="SLIP-PEND"
    )
    db.add_all([order_ip, order_comp, order_pend])
    db.commit()

    line_ip = models.OrderLine(
        order_id=order_ip.id,
        product_id=product.id,
        size_id=size.id,
        school_id=school.id,
        fabric_width_inches=36,
        material_req_per_unit=2.0,
        unit="meters",
        quantity=10,
        total_material_req=20.0,
        given_cloth=22.0
    )
    line_comp = models.OrderLine(
        order_id=order_comp.id,
        product_id=product.id,
        size_id=size.id,
        school_id=school.id,
        fabric_width_inches=36,
        material_req_per_unit=2.0,
        unit="meters",
        quantity=5,
        total_material_req=10.0,
        given_cloth=10.0
    )
    line_pend = models.OrderLine(
        order_id=order_pend.id,
        product_id=product.id,
        size_id=size.id,
        school_id=school.id,
        fabric_width_inches=36,
        material_req_per_unit=2.0,
        unit="meters",
        quantity=8,
        total_material_req=16.0,
        given_cloth=16.0
    )
    db.add_all([line_ip, line_comp, line_pend])
    db.commit()

    db.add_all([
        models.Delivery(order_line_id=line_ip.id, quantity_delivered=4, date_delivered=datetime(2026, 4, 1, 15, 0, 0)),
        models.Delivery(order_line_id=line_comp.id, quantity_delivered=5, date_delivered=datetime(2026, 4, 2, 15, 0, 0)),
    ])
    db.commit()

    # 1. Filter by In Progress
    res_ip = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=In%20Progress")
    assert res_ip.status_code == 200
    data_ip = res_ip.json()
    assert data_ip["filters"]["status"] == "In Progress"
    assert data_ip["filters"]["status_label"] == "In Progress"
    assert data_ip["overall_summary"]["total_orders"] == 1
    assert data_ip["overall_summary"]["total_pieces_ordered"] == 10
    assert data_ip["overall_summary"]["total_pieces_delivered"] == 4
    assert data_ip["overall_summary"]["total_cloth_given"] == 22.0
    assert len(data_ip["school_details"]) == 1
    assert len(data_ip["school_details"][0]["items"]) == 1
    assert data_ip["school_details"][0]["items"][0]["order_status"] == "In Progress"

    # 2. Alias normalization (inprogress -> In Progress)
    res_alias = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=inprogress")
    assert res_alias.status_code == 200
    assert res_alias.json()["filters"]["status"] == "In Progress"
    assert res_alias.json()["overall_summary"]["total_orders"] == 1

    # 3. Filter by Completed
    res_comp = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=Completed")
    assert res_comp.status_code == 200
    data_comp = res_comp.json()
    assert data_comp["filters"]["status"] == "Completed"
    assert data_comp["overall_summary"]["total_orders"] == 1
    assert data_comp["overall_summary"]["total_pieces_ordered"] == 5
    assert data_comp["overall_summary"]["total_pieces_delivered"] == 5
    assert data_comp["overall_summary"]["total_cloth_given"] == 10.0
    assert data_comp["school_details"][0]["items"][0]["order_status"] == "Completed"

    # 4. Filter by Pending
    res_pend = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=Pending")
    assert res_pend.status_code == 200
    data_pend = res_pend.json()
    assert data_pend["filters"]["status"] == "Pending"
    assert data_pend["overall_summary"]["total_orders"] == 1
    assert data_pend["overall_summary"]["total_pieces_ordered"] == 8
    assert data_pend["overall_summary"]["total_pieces_delivered"] == 0

    # 5. All statuses (status=All)
    res_all = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=All")
    assert res_all.status_code == 200
    data_all = res_all.json()
    assert data_all["filters"]["status"] is None
    assert data_all["filters"]["status_label"] == "All Statuses"
    assert data_all["overall_summary"]["total_orders"] == 3

    # 6. PDF download with status filter
    res_pdf_ip = client.get(f"/reports/cloth-tally/pdf?tailor_id={tailor.id}&school_id={school.id}&status=In%20Progress")
    assert res_pdf_ip.status_code == 200
    assert res_pdf_ip.headers["content-type"] == "application/pdf"
    assert "_in_progress_" in res_pdf_ip.headers.get("content-disposition", "")
    assert res_pdf_ip.content.startswith(b"%PDF")

    res_pdf_comp = client.get(f"/reports/cloth-tally/pdf?tailor_id={tailor.id}&school_id={school.id}&status=Completed")
    assert res_pdf_comp.status_code == 200
    assert res_pdf_comp.headers["content-type"] == "application/pdf"
    assert "_completed_" in res_pdf_comp.headers.get("content-disposition", "")
    assert res_pdf_comp.content.startswith(b"%PDF")


def test_cloth_tally_report_multi_select_filters(client, db):
    t1 = models.Tailor(name="Multi Tailor 1")
    t2 = models.Tailor(name="Multi Tailor 2")
    t3 = models.Tailor(name="Multi Tailor 3")
    s1 = models.School(name="Multi School 1")
    s2 = models.School(name="Multi School 2")
    s3 = models.School(name="Multi School 3")
    product = models.Product(name="Multi Product")
    db.add_all([t1, t2, t3, s1, s2, s3, product])
    db.commit()

    size = models.Size(product_id=product.id, label="M")
    db.add(size)
    db.commit()

    o1 = models.Order(tailor_id=t1.id, status="Pending", created_at=datetime(2026, 5, 1, 10, 0, 0), slip_no="M-1")
    o2 = models.Order(tailor_id=t2.id, status="In Progress", created_at=datetime(2026, 5, 2, 10, 0, 0), slip_no="M-2")
    o3 = models.Order(tailor_id=t3.id, status="Completed", created_at=datetime(2026, 5, 3, 10, 0, 0), slip_no="M-3")
    db.add_all([o1, o2, o3])
    db.commit()

    l1 = models.OrderLine(order_id=o1.id, product_id=product.id, size_id=size.id, school_id=s1.id, material_req_per_unit=1.0, unit="meters", quantity=4, total_material_req=4.0, given_cloth=5.0)
    l2 = models.OrderLine(order_id=o2.id, product_id=product.id, size_id=size.id, school_id=s2.id, material_req_per_unit=1.0, unit="meters", quantity=6, total_material_req=6.0, given_cloth=7.0)
    l3 = models.OrderLine(order_id=o3.id, product_id=product.id, size_id=size.id, school_id=s3.id, material_req_per_unit=1.0, unit="meters", quantity=10, total_material_req=10.0, given_cloth=10.0)
    db.add_all([l1, l2, l3])
    db.commit()

    # 1. Multi-status: Pending + In Progress together
    res_status = client.get(
        f"/reports/cloth-tally?tailor_id={t1.id}&tailor_id={t2.id}&tailor_id={t3.id}&status=Pending&status=In%20Progress"
    )
    assert res_status.status_code == 200
    data_st = res_status.json()
    assert data_st["filters"]["statuses"] == ["Pending", "In Progress"]
    assert data_st["filters"]["status_label"] == "Pending, In Progress"
    assert data_st["overall_summary"]["total_orders"] == 2
    assert data_st["overall_summary"]["total_pieces_ordered"] == 10
    assert data_st["overall_summary"]["total_cloth_given"] == 12.0

    # 2. Multi-school + multi-tailor
    res_multi = client.get(
        f"/reports/cloth-tally?school_id={s1.id}&school_id={s3.id}&tailor_id={t1.id}&tailor_id={t3.id}"
    )
    assert res_multi.status_code == 200
    data_m = res_multi.json()
    assert data_m["filters"]["school_ids"] == [s1.id, s3.id]
    assert data_m["filters"]["school_name"] == "Multi School 1, Multi School 3"
    assert data_m["filters"]["tailor_ids"] == [t1.id, t3.id]
    assert data_m["filters"]["tailor_name"] == "Multi Tailor 1, Multi Tailor 3"
    assert data_m["overall_summary"]["total_orders"] == 2
    assert data_m["overall_summary"]["total_pieces_ordered"] == 14

    # 3. Multi-select PDF export
    res_pdf = client.get(
        f"/reports/cloth-tally/pdf?school_id={s1.id}&school_id={s2.id}&tailor_id={t1.id}&tailor_id={t2.id}&status=Pending&status=In%20Progress"
    )
    assert res_pdf.status_code == 200
    assert res_pdf.headers["content-type"] == "application/pdf"
    disp = res_pdf.headers.get("content-disposition", "")
    assert "2_schools" in disp
    assert "pending_in_progress" in disp
    assert res_pdf.content.startswith(b"%PDF")


def test_cloth_tally_product_group_subtotals_and_cloth_in_hand(client, db):
    """Verify per-product subtotals and cloth_in_hand (Given - Used) across multi-size orders."""
    tailor = models.Tailor(name="Subtotal Tailor")
    school = models.School(name="Subtotal School")
    shirt = models.Product(name="Subtotal Half Shirt")
    db.add_all([tailor, school, shirt])
    db.commit()

    sz30 = models.Size(product_id=shirt.id, label="30", order_index=1)
    sz40 = models.Size(product_id=shirt.id, label="40", order_index=2)
    db.add_all([sz30, sz40])
    db.commit()

    order = models.Order(
        tailor_id=tailor.id,
        status="In Progress",
        created_at=datetime(2026, 7, 13, 10, 0, 0),
        slip_no="387"
    )
    db.add(order)
    db.commit()

    # Given cloth entered once on first size line (38.0 m total for both sizes)
    l1 = models.OrderLine(
        order_id=order.id,
        product_id=shirt.id,
        size_id=sz30.id,
        school_id=school.id,
        fabric_width_inches=36,
        material_req_per_unit=1.15,
        unit="meters",
        quantity=20,
        total_material_req=23.0,
        given_cloth=38.0
    )
    l2 = models.OrderLine(
        order_id=order.id,
        product_id=shirt.id,
        size_id=sz40.id,
        school_id=school.id,
        fabric_width_inches=36,
        material_req_per_unit=1.5,
        unit="meters",
        quantity=10,
        total_material_req=15.0,
        given_cloth=None
    )
    db.add_all([l1, l2])
    db.commit()

    # Deliver all 20 of size 30 (23.0 m used) and 8 of size 40 (12.0 m used -> 2 pending = 3.0 m in hand)
    db.add_all([
        models.Delivery(order_line_id=l1.id, quantity_delivered=20, date_delivered=datetime(2026, 7, 14, 10, 0, 0)),
        models.Delivery(order_line_id=l2.id, quantity_delivered=8, date_delivered=datetime(2026, 7, 14, 11, 0, 0)),
    ])
    db.commit()

    res = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&school_id={school.id}")
    assert res.status_code == 200
    data = res.json()

    assert data["overall_summary"]["total_cloth_given"] == 38.0
    assert data["overall_summary"]["total_cloth_required"] == 38.0
    assert data["overall_summary"]["total_cloth_used"] == 35.0
    assert data["overall_summary"]["net_cloth_in_hand"] == 3.0

    assert len(data["all_product_groups"]) == 1
    grp = data["all_product_groups"][0]
    assert grp["product_name"] == "Subtotal Half Shirt"
    assert grp["total_pieces_ordered"] == 30
    assert grp["total_pieces_delivered"] == 28
    assert grp["total_cloth_given"] == 38.0
    assert grp["total_cloth_required"] == 38.0
    assert grp["total_cloth_used"] == 35.0
    assert grp["cloth_in_hand"] == 3.0
    assert len(grp["items"]) == 2
    assert grp["items"][0]["size_label"] == "30"
    assert grp["items"][0]["cloth_used"] == 23.0
    assert grp["items"][1]["size_label"] == "40"
    assert grp["items"][1]["cloth_used"] == 12.0

    # Compact PDF should also build cleanly with multi-size product subtotals
    res_pdf = client.get(f"/reports/cloth-tally/pdf?tailor_id={tailor.id}&school_id={school.id}")
    assert res_pdf.status_code == 200
    assert res_pdf.content.startswith(b"%PDF")
    assert len(res_pdf.content) > 500


def test_filter_endpoints_alphabetical_order(client, db):
    """Verify schools, tailors, and products endpoints return case-insensitive alphabetical order."""
    db.add_all([
        models.Tailor(name="zebra AlphaTest Tailor"),
        models.Tailor(name="Alpha AlphaTest Tailor"),
        models.Tailor(name="munninder AlphaTest Tailor"),
        models.School(name="zeta AlphaTest School"),
        models.School(name="Apex AlphaTest School"),
        models.School(name="elite AlphaTest School"),
        models.Product(name="zipper AlphaTest Jacket"),
        models.Product(name="Box AlphaTest Skirt"),
        models.Product(name="half AlphaTest Pant"),
    ])
    db.commit()

    tailors = client.get("/master-data/tailors").json()
    tailor_names = [t["name"] for t in tailors]
    assert tailor_names == sorted(tailor_names, key=lambda n: n.lower())

    schools = client.get("/schools/").json()
    school_names = [s["name"] for s in schools]
    assert school_names == sorted(school_names, key=lambda n: n.lower())

    products = client.get("/master-data/products").json()
    product_names = [p["name"] for p in products]
    assert product_names == sorted(product_names, key=lambda n: n.lower())


def test_cloth_tally_product_filter_and_line_group_statuses(client, db):
    """
    Mirrors multi-product Order #89:
    - Pant: 2 sizes, both 10/10 delivered -> line_status Completed, group_status Completed
    - Skirt: 2 sizes, both 0/10 delivered -> line_status Pending, group_status Pending
    - Shirt: size 18 is 10/10 (given_cloth=30.0 on first line), size 20 is 4/10, size 22 is 0/10
      -> line_statuses Completed / In Progress / Pending, group_status In Progress (given_cloth preserved!)
    Overall order.status is In Progress.
    """
    tailor = models.Tailor(name="Munninder Test")
    school = models.School(name="Elite Test")
    pant = models.Product(name="Half Elastic Pant Test")
    skirt = models.Product(name="Box Model Skirt Test")
    shirt = models.Product(name="Half Shirt Test")
    db.add_all([tailor, school, pant, skirt, shirt])
    db.commit()

    p24 = models.Size(product_id=pant.id, label="24", order_index=1)
    p26 = models.Size(product_id=pant.id, label="26", order_index=2)
    sk16 = models.Size(product_id=skirt.id, label="16", order_index=1)
    sk18 = models.Size(product_id=skirt.id, label="18", order_index=2)
    sh18 = models.Size(product_id=shirt.id, label="18", order_index=1)
    sh20 = models.Size(product_id=shirt.id, label="20", order_index=2)
    sh22 = models.Size(product_id=shirt.id, label="22", order_index=3)
    db.add_all([p24, p26, sk16, sk18, sh18, sh20, sh22])
    db.commit()

    order = models.Order(
        tailor_id=tailor.id,
        status="In Progress",
        created_at=datetime(2026, 5, 27, 10, 0, 0),
        slip_no="080"
    )
    db.add(order)
    db.commit()

    # Pant lines (given_cloth = 15.0 on first line)
    l_p24 = models.OrderLine(order_id=order.id, product_id=pant.id, size_id=p24.id, school_id=school.id, fabric_width_inches=60, material_req_per_unit=0.7, unit="meters", quantity=10, total_material_req=7.0, given_cloth=15.0)
    l_p26 = models.OrderLine(order_id=order.id, product_id=pant.id, size_id=p26.id, school_id=school.id, fabric_width_inches=60, material_req_per_unit=0.8, unit="meters", quantity=10, total_material_req=8.0, given_cloth=None)

    # Skirt lines (0 delivered, given_cloth = 18.0 on first line)
    l_sk16 = models.OrderLine(order_id=order.id, product_id=skirt.id, size_id=sk16.id, school_id=school.id, fabric_width_inches=60, material_req_per_unit=0.8, unit="meters", quantity=10, total_material_req=8.0, given_cloth=18.0)
    l_sk18 = models.OrderLine(order_id=order.id, product_id=skirt.id, size_id=sk18.id, school_id=school.id, fabric_width_inches=60, material_req_per_unit=1.0, unit="meters", quantity=10, total_material_req=10.0, given_cloth=None)

    # Shirt lines (mixed deliveries, given_cloth = 30.0 on first completed size line)
    l_sh18 = models.OrderLine(order_id=order.id, product_id=shirt.id, size_id=sh18.id, school_id=school.id, fabric_width_inches=36, material_req_per_unit=1.0, unit="meters", quantity=10, total_material_req=10.0, given_cloth=30.0)
    l_sh20 = models.OrderLine(order_id=order.id, product_id=shirt.id, size_id=sh20.id, school_id=school.id, fabric_width_inches=36, material_req_per_unit=1.0, unit="meters", quantity=10, total_material_req=10.0, given_cloth=None)
    l_sh22 = models.OrderLine(order_id=order.id, product_id=shirt.id, size_id=sh22.id, school_id=school.id, fabric_width_inches=36, material_req_per_unit=1.0, unit="meters", quantity=10, total_material_req=10.0, given_cloth=None)

    db.add_all([l_p24, l_p26, l_sk16, l_sk18, l_sh18, l_sh20, l_sh22])
    db.commit()

    db.add_all([
        models.Delivery(order_line_id=l_p24.id, quantity_delivered=10, date_delivered=datetime(2026, 5, 28, 10, 0, 0)),
        models.Delivery(order_line_id=l_p26.id, quantity_delivered=10, date_delivered=datetime(2026, 5, 28, 10, 0, 0)),
        models.Delivery(order_line_id=l_sh18.id, quantity_delivered=10, date_delivered=datetime(2026, 5, 28, 10, 0, 0)),
        models.Delivery(order_line_id=l_sh20.id, quantity_delivered=4, date_delivered=datetime(2026, 5, 28, 10, 0, 0)),
    ])
    db.commit()

    # 1. Unfiltered status check: verify per-line statuses and group statuses inside an In Progress order
    res_all = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}")
    assert res_all.status_code == 200
    groups = {g["product_id"]: g for g in res_all.json()["all_product_groups"]}

    assert groups[pant.id]["group_status"] == "Completed"
    assert [it["line_status"] for it in groups[pant.id]["items"]] == ["Completed", "Completed"]

    assert groups[skirt.id]["group_status"] == "Pending"
    assert [it["line_status"] for it in groups[skirt.id]["items"]] == ["Pending", "Pending"]

    assert groups[shirt.id]["group_status"] == "In Progress"
    assert [it["line_status"] for it in groups[shirt.id]["items"]] == ["Completed", "In Progress", "Pending"]

    # 2. Filter by Status = Pending + In Progress (excludes Completed Pant group, keeps Skirt & Shirt with full given_cloth)
    res_open = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=Pending&status=In%20Progress")
    assert res_open.status_code == 200
    open_data = res_open.json()
    open_groups = {g["product_id"]: g for g in open_data["all_product_groups"]}
    assert pant.id not in open_groups
    assert skirt.id in open_groups
    assert shirt.id in open_groups
    assert open_groups[skirt.id]["total_cloth_given"] == 18.0
    assert open_groups[shirt.id]["total_cloth_given"] == 30.0
    assert open_data["overall_summary"]["total_cloth_given"] == 48.0

    # 3. Filter by Status = Completed (finds Completed Pant group inside In Progress order)
    res_done = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&status=Completed")
    assert res_done.status_code == 200
    done_groups = {g["product_id"]: g for g in res_done.json()["all_product_groups"]}
    assert list(done_groups.keys()) == [pant.id]
    assert done_groups[pant.id]["total_pieces_delivered"] == 20

    # 4. Filter by Product (single and multiple) + PDF export
    res_prod = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}&product_id={skirt.id}&product_id={pant.id}")
    assert res_prod.status_code == 200
    prod_data = res_prod.json()
    assert prod_data["filters"]["product_ids"] == [skirt.id, pant.id]
    assert prod_data["filters"]["product_name"] == "Box Model Skirt Test, Half Elastic Pant Test"
    assert prod_data["overall_summary"]["total_pieces_ordered"] == 40
    assert prod_data["overall_summary"]["total_cloth_given"] == 33.0

    res_prod_pdf = client.get(f"/reports/cloth-tally/pdf?tailor_id={tailor.id}&product_id={skirt.id}")
    assert res_prod_pdf.status_code == 200
    assert res_prod_pdf.content.startswith(b"%PDF")
    assert "box_model_skirt_test" in res_prod_pdf.headers.get("content-disposition", "")


def test_dashboard_and_reports_do_not_mix_grams_with_meters(client, db):
    """Non-meter items (e.g. Sports items in grams) must not inflate fabric meter totals."""
    tailor = db.query(models.Tailor).first()
    school = db.query(models.School).first()

    # Find a fabric (meters) product and a sports (grams) product
    fabric_rule = db.query(models.MaterialRule).filter(models.MaterialRule.unit == "meters").first()
    grams_rule = db.query(models.MaterialRule).filter(models.MaterialRule.unit == "grams").first()
    assert fabric_rule is not None and grams_rule is not None

    fabric_size = db.query(models.Size).filter(models.Size.id == fabric_rule.size_id).first()
    grams_size = db.query(models.Size).filter(models.Size.id == grams_rule.size_id).first()

    # Create an order with 2 fabric pieces (meters) and 2 sports pieces (grams)
    res = client.post(
        "/orders/",
        json={
            "tailor_id": tailor.id,
            "order_lines": [
                {
                    "product_id": fabric_size.product_id,
                    "size_id": fabric_size.id,
                    "school_id": school.id,
                    "rule_id": fabric_rule.id,
                    "quantity": 2,
                    "given_cloth": 5.0,
                },
                {
                    "product_id": grams_size.product_id,
                    "size_id": grams_size.id,
                    "school_id": school.id,
                    "rule_id": grams_rule.id,
                    "quantity": 2,
                    "given_cloth": 500.0,
                },
            ],
        },
    )
    assert res.status_code == 200, res.text

    expected_fabric_req = round(fabric_rule.length_required * 2, 2)

    # Dashboard meter totals should only count the fabric line, not 400+ grams
    dash = client.get("/dashboard/stats").json()
    assert dash["material_issued"] == expected_fabric_req

    # Cloth tally summary should count all 4 pieces, but only 5.0m given & fabric_req meters
    report = client.get(f"/reports/cloth-tally?tailor_id={tailor.id}").json()
    overall = report["overall_summary"]
    assert overall["total_pieces_ordered"] == 4
    assert overall["total_cloth_given"] == 5.0
    assert overall["total_cloth_required"] == expected_fabric_req

    # PDF generation should succeed cleanly with mixed-unit product groups
    pdf_res = client.get(f"/reports/cloth-tally/pdf?tailor_id={tailor.id}")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")


def test_pdf_filename_sanitizes_windows_illegal_chars_and_iso_z_dates(client, db):
    """PDF filenames strip Windows-illegal chars and ISO Z dates compare cleanly against naive UTC."""
    from app.routers.reports import parse_datetime_param

    # ISO Z date parses to naive UTC datetime
    parsed = parse_datetime_param("2026-06-15T10:30:00Z")
    assert parsed is not None
    assert parsed.tzinfo is None
    assert parsed.year == 2026 and parsed.month == 6 and parsed.day == 15

    # School with quotes/colons/question marks/slashes
    special_school = models.School(name='St. Mary\'s "A/B": Primary?')
    db.add(special_school)
    db.commit()
    db.refresh(special_school)

    pdf_res = client.get(
        f"/reports/cloth-tally/pdf?school_id={special_school.id}&start_date=2026-01-01T00:00:00Z"
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    disp = pdf_res.headers.get("content-disposition", "")
    assert 'filename="' in disp
    filename = disp.split('filename="', 1)[1].rstrip('"')
    for forbidden in ['"', ':', '?', '*', '<', '>', '|', '\\', '/']:
        assert forbidden not in filename, f"Forbidden Windows char {forbidden!r} in {filename!r}"


def test_update_schema_is_non_destructive_and_idempotent(tmp_path):
    """Running update_schema.py on an older shop SQLite DB preserves all rows, adds columns/indexes, and is idempotent."""
    import sqlite3
    from scripts.update_schema import update_database_schema

    legacy_db = str(tmp_path / "legacy_shop.db")
    conn = sqlite3.connect(legacy_db)
    cur = conn.cursor()
    # Create legacy schema missing tailors.email, orders.slip_no, orders.given_cloth, order_lines.group_id, etc.
    cur.executescript(
        """
        CREATE TABLE products (id INTEGER PRIMARY KEY, name VARCHAR, category VARCHAR, is_active BOOLEAN);
        CREATE TABLE sizes (id INTEGER PRIMARY KEY, product_id INTEGER, label VARCHAR, order_index INTEGER, is_active BOOLEAN);
        CREATE TABLE material_rules (id INTEGER PRIMARY KEY, size_id INTEGER, fabric_width_inches INTEGER, length_required FLOAT, unit VARCHAR);
        CREATE TABLE tailors (id INTEGER PRIMARY KEY, name VARCHAR, phone VARCHAR, is_active BOOLEAN);
        CREATE TABLE schools (id INTEGER PRIMARY KEY, name VARCHAR);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, tailor_id INTEGER, status VARCHAR, created_at DATETIME, notes VARCHAR);
        CREATE TABLE order_lines (id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, size_id INTEGER, fabric_width_inches INTEGER, material_req_per_unit FLOAT, unit VARCHAR, quantity INTEGER, total_material_req FLOAT);
        CREATE TABLE deliveries (id INTEGER PRIMARY KEY, order_line_id INTEGER, quantity_delivered INTEGER, date_delivered DATETIME);

        INSERT INTO tailors (id, name, phone, is_active) VALUES (1, 'Ramesh', '9999999999', 1);
        INSERT INTO orders (id, tailor_id, status, notes) VALUES (10, 1, 'Pending', 'Shop real order');
        """
    )
    conn.commit()
    conn.close()

    # Run twice to guarantee idempotency
    assert update_database_schema(legacy_db) is True
    assert update_database_schema(legacy_db) is True

    conn = sqlite3.connect(legacy_db)
    cur = conn.cursor()

    # Integrity check
    assert cur.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    # Existing shop data 100% preserved
    assert cur.execute("SELECT name, phone FROM tailors WHERE id = 1").fetchone() == ("Ramesh", "9999999999")
    assert cur.execute("SELECT status, notes FROM orders WHERE id = 10").fetchone() == ("Pending", "Shop real order")

    # New columns exist
    tailor_cols = {row[1] for row in cur.execute("PRAGMA table_info(tailors)").fetchall()}
    order_cols = {row[1] for row in cur.execute("PRAGMA table_info(orders)").fetchall()}
    line_cols = {row[1] for row in cur.execute("PRAGMA table_info(order_lines)").fetchall()}
    assert "email" in tailor_cols
    assert {"slip_no", "given_cloth"}.issubset(order_cols)
    assert {"given_cloth", "school_id", "group_id"}.issubset(line_cols)

    # Performance indexes exist
    indexes = {row[1] for row in cur.execute("SELECT type, name FROM sqlite_master WHERE type='index'").fetchall()}
    assert "ix_orders_tailor_id" in indexes
    assert "ix_order_lines_order_id" in indexes
    assert "ix_deliveries_order_line_id" in indexes
    conn.close()
