from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session, joinedload, selectinload
from typing import Optional, List, Dict, Any, Union, Tuple
from datetime import datetime, timezone
import io
import re

from .. import hashlib_compat  # noqa: F401
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from xml.sax.saxutils import escape as xml_escape

from .. import models
from ..database import get_db

router = APIRouter(
    prefix="/reports",
    tags=["reports"]
)

def _sanitize_filename_part(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", (value or "").strip().lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "item"


def parse_datetime_param(dt_str: Optional[str], is_end_of_day: bool = False) -> Optional[datetime]:
    if not dt_str:
        return None
    dt_str = dt_str.strip()
    if not dt_str:
        return None
    try:
        if "T" in dt_str:
            clean_str = dt_str.replace("Z", "+00:00")
            parsed = datetime.fromisoformat(clean_str)
            if parsed.tzinfo is not None:
                parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
        # Expect YYYY-MM-DD
        dt = datetime.strptime(dt_str, "%Y-%m-%d")
        if is_end_of_day:
            return dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt
    except Exception:
        return None

def normalize_status_param(status: Optional[str]) -> Optional[str]:
    if not status:
        return None
    cleaned = status.strip()
    if not cleaned or cleaned.lower() == "all":
        return None
    lowered = " ".join(cleaned.lower().replace("_", " ").replace("-", " ").split())
    status_map = {
        "pending": "Pending",
        "in progress": "In Progress",
        "inprogress": "In Progress",
        "completed": "Completed",
    }
    return status_map.get(lowered, cleaned)

def normalize_int_list(values: Optional[Union[int, List[int]]]) -> List[int]:
    if values is None:
        return []
    raw = [values] if isinstance(values, int) else list(values)
    result: List[int] = []
    seen = set()
    for val in raw:
        if val is None or val in seen:
            continue
        seen.add(val)
        result.append(val)
    return result

def normalize_status_list(statuses: Optional[Union[str, List[str]]]) -> List[str]:
    if not statuses:
        return []
    raw_items = [statuses] if isinstance(statuses, str) else list(statuses)
    result: List[str] = []
    seen = set()
    for item in raw_items:
        if not item:
            continue
        for part in str(item).split(","):
            norm = normalize_status_param(part)
            if norm and norm not in seen:
                seen.add(norm)
                result.append(norm)
    return result

def derive_line_status(
    qty: int,
    del_qty: int,
    order_status: Optional[str],
    order_has_any_delivery: bool
) -> str:
    """Derive per-line status while preserving manual order-level status overrides when no deliveries exist."""
    if order_status == "Completed":
        return "Completed"
    if qty > 0 and del_qty >= qty:
        return "Completed"
    if del_qty > 0:
        return "In Progress"
    if not order_has_any_delivery and order_status == "In Progress":
        return "In Progress"
    return "Pending"


def derive_group_status(line_statuses: List[str]) -> str:
    """Derive product-group status from its constituent size-line statuses."""
    if not line_statuses:
        return "Pending"
    if all(st == "Completed" for st in line_statuses):
        return "Completed"
    if any(st in ("In Progress", "Completed") for st in line_statuses):
        return "In Progress"
    return "Pending"


def _build_product_groups(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group order line items by (order_id, school_id, product_id, unit) for accurate per-product subtotals."""
    groups_map: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
    group_order: List[Tuple[Any, ...]] = []

    for it in items:
        key = (it["order_id"], it["school_id"], it["product_id"], it["unit"])
        if key not in groups_map:
            group_order.append(key)
            groups_map[key] = {
                "group_key": f"{it['order_id']}-{it['school_id']}-{it['product_id']}-{it['unit']}",
                "order_id": it["order_id"],
                "slip_no": it["slip_no"],
                "order_date": it["order_date"],
                "order_status": it["order_status"],
                "group_status": it.get("group_status") or it.get("line_status") or it["order_status"],
                "tailor_id": it["tailor_id"],
                "tailor_name": it["tailor_name"],
                "school_id": it["school_id"],
                "school_name": it["school_name"],
                "product_id": it["product_id"],
                "product_name": it["product_name"],
                "unit": it["unit"],
                "total_pieces_ordered": 0,
                "total_pieces_delivered": 0,
                "total_pieces_pending": 0,
                "has_given_cloth": False,
                "total_cloth_given": 0.0,
                "total_cloth_required": 0.0,
                "total_cloth_used": 0.0,
                "total_cloth_pending": 0.0,
                "items": []
            }

        grp = groups_map[key]
        grp["total_pieces_ordered"] += it["quantity"]
        grp["total_pieces_delivered"] += it["delivered_qty"]
        grp["total_pieces_pending"] += it["pending_qty"]
        if it["given_cloth"] is not None:
            grp["has_given_cloth"] = True
            grp["total_cloth_given"] += it["given_cloth"]
        grp["total_cloth_required"] += it["total_material_req"]
        grp["total_cloth_used"] += it["cloth_used"]
        grp["total_cloth_pending"] += it["cloth_pending"]
        grp["items"].append(it)

    result: List[Dict[str, Any]] = []
    for key in group_order:
        grp = groups_map[key]
        grp["items"].sort(key=lambda x: (x.get("size_order_index", 0), x.get("size_id", 0), x.get("line_id", 0)))
        grp["group_status"] = derive_group_status([
            x.get("line_status") or x.get("order_status") or "Pending"
            for x in grp["items"]
        ])
        given = round(grp["total_cloth_given"], 2)
        required = round(grp["total_cloth_required"], 2)
        used = round(grp["total_cloth_used"], 2)
        pending = round(grp["total_cloth_pending"], 2)
        grp["total_cloth_given"] = given
        grp["total_cloth_required"] = required
        grp["total_cloth_used"] = used
        grp["total_cloth_pending"] = pending
        grp["cloth_balance"] = round(given - required, 2)
        grp["cloth_in_hand"] = round(given - used, 2)
        result.append(grp)

    return result


def calculate_cloth_tally_data(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    school_id: Optional[Union[int, List[int]]] = None,
    tailor_id: Optional[Union[int, List[int]]] = None,
    product_id: Optional[Union[int, List[int]]] = None,
    status: Optional[Union[str, List[str]]] = None
) -> Dict[str, Any]:
    start_dt = parse_datetime_param(start_date, is_end_of_day=False)
    end_dt = parse_datetime_param(end_date, is_end_of_day=True)
    school_ids = normalize_int_list(school_id)
    tailor_ids = normalize_int_list(tailor_id)
    product_ids = normalize_int_list(product_id)
    statuses = normalize_status_list(status)

    orders_query = db.query(models.Order).options(
        joinedload(models.Order.tailor),
        selectinload(models.Order.order_lines).joinedload(models.OrderLine.product),
        selectinload(models.Order.order_lines).joinedload(models.OrderLine.size),
        selectinload(models.Order.order_lines).joinedload(models.OrderLine.school),
        selectinload(models.Order.order_lines).selectinload(models.OrderLine.deliveries),
    )

    if start_dt:
        orders_query = orders_query.filter(models.Order.created_at >= start_dt)
    if end_dt:
        orders_query = orders_query.filter(models.Order.created_at <= end_dt)
    if tailor_ids:
        orders_query = orders_query.filter(models.Order.tailor_id.in_(tailor_ids))

    orders = orders_query.order_by(models.Order.created_at.desc(), models.Order.id.desc()).all()

    selected_school_name = "All Schools"
    if school_ids:
        school_objs = db.query(models.School).filter(models.School.id.in_(school_ids)).all()
        school_names = sorted([s.name for s in school_objs if s.name], key=lambda n: n.lower())
        if school_names:
            selected_school_name = ", ".join(school_names)

    selected_tailor_name = "All Tailors"
    if tailor_ids:
        tailor_objs = db.query(models.Tailor).filter(models.Tailor.id.in_(tailor_ids)).all()
        tailor_names = sorted([t.name for t in tailor_objs if t.name], key=lambda n: n.lower())
        if tailor_names:
            selected_tailor_name = ", ".join(tailor_names)

    selected_product_name = "All Products"
    if product_ids:
        product_objs = db.query(models.Product).filter(models.Product.id.in_(product_ids)).all()
        product_names = sorted([p.name for p in product_objs if p.name], key=lambda n: n.lower())
        if product_names:
            selected_product_name = ", ".join(product_names)

    filtered_orders_map = {}
    tailor_map: Dict[int, Dict[str, Any]] = {}
    school_map: Dict[Any, Dict[str, Any]] = {}

    total_pieces_ordered = 0
    total_pieces_delivered = 0
    total_pieces_pending = 0
    total_cloth_given = 0.0
    total_cloth_required = 0.0
    total_cloth_used = 0.0
    total_cloth_pending = 0.0

    for order in orders:
        line_del_map: Dict[int, int] = {}
        order_has_any_delivery = False
        for ol in order.order_lines:
            d_qty = sum((d.quantity_delivered or 0) for d in ol.deliveries)
            line_del_map[ol.id] = d_qty
            if d_qty > 0:
                order_has_any_delivery = True

        # Filter by school_id and product_id first, then group by product group to compute & filter by group_status
        candidate_groups: Dict[Tuple[Any, ...], List[Tuple[Any, int, str]]] = {}
        candidate_group_order: List[Tuple[Any, ...]] = []

        for line in order.order_lines:
            if school_ids and line.school_id not in school_ids:
                continue
            if product_ids and line.product_id not in product_ids:
                continue
            del_qty = line_del_map.get(line.id, 0)
            l_status = derive_line_status(line.quantity or 0, del_qty, order.status, order_has_any_delivery)
            g_key = (line.school_id, line.product_id, line.unit or "meters")
            if g_key not in candidate_groups:
                candidate_group_order.append(g_key)
                candidate_groups[g_key] = []
            candidate_groups[g_key].append((line, del_qty, l_status))

        matching_line_tuples: List[Tuple[Any, int, str, str]] = []
        for g_key in candidate_group_order:
            g_entries = candidate_groups[g_key]
            g_status = derive_group_status([entry[2] for entry in g_entries])
            if statuses and g_status not in statuses:
                continue
            for line_obj, del_qty, l_status in g_entries:
                matching_line_tuples.append((line_obj, del_qty, l_status, g_status))

        if not matching_line_tuples:
            continue

        filtered_orders_map[order.id] = order

        tailor = order.tailor
        tid = tailor.id if tailor else 0
        tname = tailor.name if tailor else "Unknown Tailor"

        if tid not in tailor_map:
            tailor_map[tid] = {
                "tailor_id": tid,
                "tailor_name": tname,
                "phone": tailor.phone if tailor else None,
                "email": tailor.email if tailor else None,
                "orders_count": 0,
                "order_ids": set(),
                "schools_involved": set(),
                "total_pieces_ordered": 0,
                "total_pieces_delivered": 0,
                "total_pieces_pending": 0,
                "total_cloth_given": 0.0,
                "total_cloth_required": 0.0,
                "total_cloth_used": 0.0,
                "total_cloth_pending": 0.0,
                "orders": []
            }

        tailor_entry = tailor_map[tid]
        tailor_entry["order_ids"].add(order.id)

        order_pieces_ordered = 0
        order_pieces_delivered = 0
        order_pieces_pending = 0
        order_cloth_given = 0.0
        order_cloth_required = 0.0
        order_cloth_used = 0.0
        order_schools = set()

        for line, del_qty, line_status, group_status in matching_line_tuples:
            qty = line.quantity or 0
            pend_qty = max(0, qty - del_qty)
            mat_rate = line.material_req_per_unit or 0.0
            line_tot_req = line.total_material_req if line.total_material_req is not None else (qty * mat_rate)
            line_used = del_qty * mat_rate
            line_pend = pend_qty * mat_rate
            line_given = float(line.given_cloth) if line.given_cloth is not None else 0.0

            line_unit = (line.unit or "meters").strip().lower()
            is_fabric_meters = line_unit == "meters"
            s_id = line.school_id
            s_name = line.school.name if line.school else "General / Unassigned"

            order_pieces_ordered += qty
            order_pieces_delivered += del_qty
            order_pieces_pending += pend_qty
            if is_fabric_meters:
                order_cloth_given += line_given
                order_cloth_required += line_tot_req
                order_cloth_used += line_used
            order_schools.add(s_name)

            tailor_entry["schools_involved"].add(s_name)
            tailor_entry["total_pieces_ordered"] += qty
            tailor_entry["total_pieces_delivered"] += del_qty
            tailor_entry["total_pieces_pending"] += pend_qty
            if is_fabric_meters:
                tailor_entry["total_cloth_given"] += line_given
                tailor_entry["total_cloth_required"] += line_tot_req
                tailor_entry["total_cloth_used"] += line_used
                tailor_entry["total_cloth_pending"] += line_pend

            total_pieces_ordered += qty
            total_pieces_delivered += del_qty
            total_pieces_pending += pend_qty
            if is_fabric_meters:
                total_cloth_given += line_given
                total_cloth_required += line_tot_req
                total_cloth_used += line_used
                total_cloth_pending += line_pend

            if s_id not in school_map:
                school_map[s_id] = {
                    "school_id": s_id,
                    "school_name": s_name,
                    "order_ids": set(),
                    "total_pieces_ordered": 0,
                    "total_pieces_delivered": 0,
                    "total_pieces_pending": 0,
                    "total_cloth_given": 0.0,
                    "total_cloth_required": 0.0,
                    "total_cloth_used": 0.0,
                    "total_cloth_pending": 0.0,
                    "tailors_involved": set(),
                    "items": []
                }

            s_entry = school_map[s_id]
            s_entry["order_ids"].add(order.id)
            s_entry["tailors_involved"].add(tname)
            s_entry["total_pieces_ordered"] += qty
            s_entry["total_pieces_delivered"] += del_qty
            s_entry["total_pieces_pending"] += pend_qty
            if is_fabric_meters:
                s_entry["total_cloth_given"] += line_given
                s_entry["total_cloth_required"] += line_tot_req
                s_entry["total_cloth_used"] += line_used
                s_entry["total_cloth_pending"] += line_pend

            balance = round(line_given - line_tot_req, 2) if line.given_cloth is not None else None
            cloth_in_hand = round(line_given - line_used, 2) if line.given_cloth is not None else None

            s_entry["items"].append({
                "line_id": line.id,
                "order_id": order.id,
                "slip_no": order.slip_no or "",
                "order_date": order.created_at.strftime("%Y-%m-%d") if order.created_at else "-",
                "order_status": order.status,
                "line_status": line_status,
                "group_status": group_status,
                "tailor_id": tid,
                "tailor_name": tname,
                "school_id": s_id,
                "school_name": s_name,
                "product_id": line.product_id,
                "product_name": line.product.name if line.product else f"Product #{line.product_id}",
                "size_id": line.size_id,
                "size_label": line.size.label if line.size else f"Size #{line.size_id}",
                "size_order_index": line.size.order_index if line.size and line.size.order_index is not None else 0,
                "fabric_width_inches": line.fabric_width_inches,
                "quantity": qty,
                "delivered_qty": del_qty,
                "pending_qty": pend_qty,
                "material_req_per_unit": round(mat_rate, 2),
                "unit": line.unit or "meters",
                "total_material_req": round(line_tot_req, 2),
                "cloth_used": round(line_used, 2),
                "cloth_pending": round(line_pend, 2),
                "given_cloth": round(line_given, 2) if line.given_cloth is not None else None,
                "balance": balance,
                "cloth_in_hand": cloth_in_hand,
                "group_id": line.group_id
            })

        tailor_entry["orders"].append({
            "order_id": order.id,
            "slip_no": order.slip_no or "-",
            "created_at": order.created_at.strftime("%Y-%m-%d") if order.created_at else "-",
            "status": order.status,
            "notes": order.notes or "",
            "pieces_ordered": order_pieces_ordered,
            "pieces_delivered": order_pieces_delivered,
            "pieces_pending": order_pieces_pending,
            "cloth_given": round(order_cloth_given, 2),
            "cloth_required": round(order_cloth_required, 2),
            "cloth_used": round(order_cloth_used, 2),
            "cloth_in_hand": round(order_cloth_given - order_cloth_used, 2),
            "schools": sorted(list(order_schools), key=lambda s: s.lower())
        })

    tailor_summaries = []
    for t_id, data in sorted(tailor_map.items(), key=lambda x: (x[1]["tailor_name"] or "").lower()):
        ord_count = len(data["order_ids"])
        tot_ord = data["total_pieces_ordered"]
        tot_del = data["total_pieces_delivered"]
        comp_pct = round((tot_del / tot_ord * 100), 1) if tot_ord > 0 else 0.0
        given = round(data["total_cloth_given"], 2)
        required = round(data["total_cloth_required"], 2)
        used = round(data["total_cloth_used"], 2)
        pending = round(data["total_cloth_pending"], 2)

        tailor_summaries.append({
            "tailor_id": data["tailor_id"],
            "tailor_name": data["tailor_name"],
            "phone": data["phone"],
            "email": data["email"],
            "orders_count": ord_count,
            "schools_involved": sorted(list(data["schools_involved"]), key=lambda s: s.lower()),
            "total_pieces_ordered": tot_ord,
            "total_pieces_delivered": tot_del,
            "total_pieces_pending": data["total_pieces_pending"],
            "completion_percentage": comp_pct,
            "total_cloth_given": given,
            "total_cloth_required": required,
            "total_cloth_used": used,
            "total_cloth_pending": pending,
            "cloth_balance": round(given - required, 2),
            "cloth_in_hand": round(given - used, 2),
            "orders": sorted(data["orders"], key=lambda o: o["order_id"], reverse=True)
        })

    school_details = []
    all_product_groups: List[Dict[str, Any]] = []
    for s_id, s_data in sorted(
        school_map.items(),
        key=lambda x: (x[1]["school_name"] == "General / Unassigned", (x[1]["school_name"] or "").lower())
    ):
        given = round(s_data["total_cloth_given"], 2)
        required = round(s_data["total_cloth_required"], 2)
        used = round(s_data["total_cloth_used"], 2)
        pending = round(s_data["total_cloth_pending"], 2)
        prod_groups = _build_product_groups(s_data["items"])
        all_product_groups.extend(prod_groups)

        school_details.append({
            "school_id": s_data["school_id"],
            "school_name": s_data["school_name"],
            "total_orders": len(s_data["order_ids"]),
            "total_pieces_ordered": s_data["total_pieces_ordered"],
            "total_pieces_delivered": s_data["total_pieces_delivered"],
            "total_pieces_pending": s_data["total_pieces_pending"],
            "total_cloth_given": given,
            "total_cloth_required": required,
            "total_cloth_used": used,
            "total_cloth_pending": pending,
            "cloth_balance": round(given - required, 2),
            "cloth_in_hand": round(given - used, 2),
            "tailors_involved": sorted(list(s_data["tailors_involved"]), key=lambda s: s.lower()),
            "items": s_data["items"],
            "product_groups": prod_groups
        })

    overall_summary = {
        "total_orders": len(filtered_orders_map),
        "total_pieces_ordered": total_pieces_ordered,
        "total_pieces_delivered": total_pieces_delivered,
        "total_pieces_pending": total_pieces_pending,
        "total_cloth_given": round(total_cloth_given, 2),
        "total_cloth_required": round(total_cloth_required, 2),
        "total_cloth_used": round(total_cloth_used, 2),
        "total_cloth_pending": round(total_cloth_pending, 2),
        "net_cloth_balance": round(total_cloth_given - total_cloth_required, 2),
        "net_cloth_in_hand": round(total_cloth_given - total_cloth_used, 2),
        "active_tailors_count": len(tailor_summaries),
        "active_schools_count": len([s for s in school_details if s["school_name"] != "General / Unassigned"])
    }

    return {
        "filters": {
            "start_date": start_date,
            "end_date": end_date,
            "school_id": school_ids[0] if len(school_ids) == 1 else None,
            "school_ids": school_ids,
            "school_name": selected_school_name,
            "tailor_id": tailor_ids[0] if len(tailor_ids) == 1 else None,
            "tailor_ids": tailor_ids,
            "tailor_name": selected_tailor_name,
            "product_id": product_ids[0] if len(product_ids) == 1 else None,
            "product_ids": product_ids,
            "product_name": selected_product_name,
            "status": statuses[0] if len(statuses) == 1 else None,
            "statuses": statuses,
            "status_label": ", ".join(statuses) if statuses else "All Statuses"
        },
        "overall_summary": overall_summary,
        "tailor_summaries": tailor_summaries,
        "school_details": school_details,
        "all_product_groups": all_product_groups
    }

@router.get("/cloth-tally")
def get_cloth_tally_report(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    school_id: Optional[List[int]] = Query(None, description="Filter by one or more school IDs"),
    tailor_id: Optional[List[int]] = Query(None, description="Filter by one or more tailor IDs"),
    product_id: Optional[List[int]] = Query(None, description="Filter by one or more product IDs"),
    status: Optional[List[str]] = Query(None, description="Filter by one or more statuses (Pending, In Progress, Completed)"),
    db: Session = Depends(get_db)
):
    return calculate_cloth_tally_data(db, start_date, end_date, school_id, tailor_id, product_id, status)

@router.get("/cloth-tally/pdf")
def get_cloth_tally_pdf(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD or ISO)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD or ISO)"),
    school_id: Optional[List[int]] = Query(None, description="Filter by one or more school IDs"),
    tailor_id: Optional[List[int]] = Query(None, description="Filter by one or more tailor IDs"),
    product_id: Optional[List[int]] = Query(None, description="Filter by one or more product IDs"),
    status: Optional[List[str]] = Query(None, description="Filter by one or more statuses (Pending, In Progress, Completed)"),
    db: Session = Depends(get_db)
):
    data = calculate_cloth_tally_data(db, start_date, end_date, school_id, tailor_id, product_id, status)

    filters = data["filters"]
    overall = data["overall_summary"]
    tailors = data["tailor_summaries"]
    product_groups = data["all_product_groups"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        rightMargin=14,
        leftMargin=14,
        topMargin=14,
        bottomMargin=14
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontSize=12,
        leading=14,
        textColor=colors.HexColor('#0f172a'),
        spaceAfter=1
    )
    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontSize=7,
        leading=9,
        textColor=colors.HexColor('#475569'),
        spaceAfter=6
    )
    h2_style = ParagraphStyle(
        'H2Title',
        parent=styles['Heading2'],
        fontSize=9,
        leading=11,
        textColor=colors.HexColor('#1e293b'),
        spaceBefore=5,
        spaceAfter=3
    )
    cell_style = ParagraphStyle(
        'CellText',
        parent=styles['Normal'],
        fontSize=7,
        leading=8.5,
        textColor=colors.HexColor('#0f172a')
    )
    cell_bold_style = ParagraphStyle(
        'CellBoldText',
        parent=cell_style,
        fontName='Helvetica-Bold'
    )

    def fmt_unit(unit: Optional[str]) -> str:
        u = (unit or "meters").strip().lower()
        return "m" if u == "meters" else u

    def fmt_signed_m(val: float, unit: str = "meters") -> str:
        suffix = fmt_unit(unit)
        return f"+{val:.2f} {suffix}" if val >= 0 else f"{val:.2f} {suffix}"

    story = []

    # Compact Title & Metadata
    story.append(Paragraph('<b>Tailor Tally — Cloth Allocation &amp; Orders Report</b>', title_style))
    period_str = f"{filters['start_date'] or 'Earliest'} to {filters['end_date'] or 'Latest'}" if (filters['start_date'] or filters['end_date']) else "All Historical Orders"
    meta_text = (
        f"<b>Generated:</b> {datetime.utcnow().strftime('%d/%m/%Y %H:%M UTC')} | "
        f"<b>Period:</b> {xml_escape(period_str)} | "
        f"<b>School:</b> {xml_escape(filters['school_name'])} | "
        f"<b>Tailor:</b> {xml_escape(filters['tailor_name'])} | "
        f"<b>Product:</b> {xml_escape(filters['product_name'])} | "
        f"<b>Status:</b> {xml_escape(filters['status_label'])}"
    )
    story.append(Paragraph(meta_text, meta_style))

    # 1. Tailor Orders & Material Summary Table
    story.append(Paragraph('<b>1. Tailor Orders &amp; Material Summary</b>', h2_style))

    t_header = ['Tailor Name', 'Orders', 'Cloth Given', 'Req. (Ord)', 'Used (Del)', 'In Hand', 'Garments (Del/Ord)', 'Completion']
    t_rows = [t_header]

    for t in tailors:
        t_rows.append([
            Paragraph(xml_escape(t['tailor_name']), cell_style),
            str(t['orders_count']),
            f"{t['total_cloth_given']:.2f} m",
            f"{t['total_cloth_required']:.2f} m",
            f"{t['total_cloth_used']:.2f} m",
            fmt_signed_m(t['cloth_in_hand']),
            f"{t['total_pieces_delivered']} / {t['total_pieces_ordered']}",
            f"{t['completion_percentage']:.1f}%"
        ])

    comp_all = f"{(overall['total_pieces_delivered'] / overall['total_pieces_ordered'] * 100):.1f}%" if overall['total_pieces_ordered'] > 0 else "0.0%"
    t_rows.append([
        'Total',
        str(overall['total_orders']),
        f"{overall['total_cloth_given']:.2f} m",
        f"{overall['total_cloth_required']:.2f} m",
        f"{overall['total_cloth_used']:.2f} m",
        fmt_signed_m(overall['net_cloth_in_hand']),
        f"{overall['total_pieces_delivered']} / {overall['total_pieces_ordered']}",
        comp_all
    ])

    t_table = Table(t_rows, colWidths=[170, 52, 92, 92, 92, 92, 130, 74], repeatRows=1)
    t_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 7.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
        ('ALIGN', (2, 0), (5, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e2e8f0')),
    ]))
    story.append(t_table)
    story.append(Spacer(1, 6))

    # 2. Single Compact Table for All Order Allocations (with School column & per-product subtotals)
    story.append(Paragraph('<b>2. Detailed Allocations (All Orders)</b>', h2_style))

    if not product_groups:
        story.append(Paragraph('<i>No order items found matching the filter criteria.</i>', meta_style))
    else:
        s_header = ['School', 'Order', 'Date', 'Tailor', 'Product & Size', 'Qty (Del/Ord)', 'Given', 'Req. (Ord)', 'Used (Del)', 'In Hand', 'Status']
        s_rows: List[List[Any]] = [s_header]
        subtotal_row_indices: List[int] = []

        for grp in product_groups:
            grp_unit = grp.get("unit") or "meters"
            grp_u_lbl = fmt_unit(grp_unit)
            for it in grp["items"]:
                it_u_lbl = fmt_unit(it.get("unit"))
                order_lbl = f"#{it['order_id']}"
                if it['slip_no']:
                    order_lbl += f" ({it['slip_no']})"
                w_str = f" ({it['fabric_width_inches']}\")" if it['fabric_width_inches'] else ""
                prod_size = f"{it['product_name']} - {it['size_label']}{w_str}"
                qty_str = f"{it['delivered_qty']} / {it['quantity']}"
                given_str = f"{it['given_cloth']:.2f} {it_u_lbl}" if it['given_cloth'] is not None else "-"
                req_str = f"{it['total_material_req']:.2f} {it_u_lbl}"
                used_str = f"{it['cloth_used']:.2f} {it_u_lbl}"
                in_hand_str = "-"

                s_rows.append([
                    Paragraph(xml_escape(it['school_name']), cell_style),
                    order_lbl,
                    it['order_date'],
                    Paragraph(xml_escape(it['tailor_name']), cell_style),
                    Paragraph(xml_escape(prod_size), cell_style),
                    qty_str,
                    given_str,
                    req_str,
                    used_str,
                    in_hand_str,
                    it.get('line_status') or it['order_status']
                ])

            sub_idx = len(s_rows)
            subtotal_row_indices.append(sub_idx)
            sub_label = f"Subtotal: {grp['product_name']} (#{grp['order_id']})"
            s_rows.append([
                '',
                '',
                '',
                '',
                Paragraph(xml_escape(sub_label), cell_bold_style),
                f"{grp['total_pieces_delivered']} / {grp['total_pieces_ordered']}",
                f"{grp['total_cloth_given']:.2f} {grp_u_lbl}" if grp['has_given_cloth'] else '-',
                f"{grp['total_cloth_required']:.2f} {grp_u_lbl}",
                f"{grp['total_cloth_used']:.2f} {grp_u_lbl}",
                fmt_signed_m(grp['cloth_in_hand'], grp_unit) if grp['has_given_cloth'] else '-',
                ''
            ])

        # Grand Total Row
        s_rows.append([
            'Grand Total',
            '',
            '',
            '',
            '',
            f"{overall['total_pieces_delivered']} / {overall['total_pieces_ordered']}",
            f"{overall['total_cloth_given']:.2f} m",
            f"{overall['total_cloth_required']:.2f} m",
            f"{overall['total_cloth_used']:.2f} m",
            fmt_signed_m(overall['net_cloth_in_hand']),
            ''
        ])

        table_style_cmds: List[Any] = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (5, 0), (5, -1), 'CENTER'),
            ('ALIGN', (6, 0), (9, -1), 'RIGHT'),
            ('ALIGN', (10, 0), (10, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#cbd5e1')),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e2e8f0')),
        ]
        for r_idx in subtotal_row_indices:
            table_style_cmds.append(('BACKGROUND', (0, r_idx), (-1, r_idx), colors.HexColor('#f8fafc')))
            table_style_cmds.append(('FONTNAME', (0, r_idx), (-1, r_idx), 'Helvetica-Bold'))
            table_style_cmds.append(('LINEABOVE', (0, r_idx), (-1, r_idx), 0.6, colors.HexColor('#94a3b8')))

        s_table = Table(
            s_rows,
            colWidths=[82, 66, 52, 72, 158, 58, 62, 62, 62, 64, 56],
            repeatRows=1
        )
        s_table.setStyle(TableStyle(table_style_cmds))
        story.append(s_table)

    doc.build(story)
    pdf_bytes = buf.getvalue()

    if len(filters['school_ids']) == 1:
        school_slug = _sanitize_filename_part(filters['school_name'])
    elif len(filters['school_ids']) > 1:
        school_slug = f"{len(filters['school_ids'])}_schools"
    else:
        school_slug = "all_schools"

    if len(filters['product_ids']) == 1:
        product_slug = "_" + _sanitize_filename_part(filters['product_name'])
    elif len(filters['product_ids']) > 1:
        product_slug = f"_{len(filters['product_ids'])}_products"
    else:
        product_slug = ""

    start_slug = _sanitize_filename_part(filters['start_date']) if filters['start_date'] else 'earliest'
    end_slug = _sanitize_filename_part(filters['end_date']) if filters['end_date'] else 'latest'
    date_slug = f"{start_slug}_to_{end_slug}"
    if filters['statuses']:
        status_slug = "_".join(_sanitize_filename_part(s) for s in filters['statuses'])
        filename = f"cloth_tally_report_{school_slug}{product_slug}_{status_slug}_{date_slug}.pdf"
    else:
        filename = f"cloth_tally_report_{school_slug}{product_slug}_{date_slug}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )
