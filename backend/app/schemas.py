from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Literal
from datetime import datetime

# --- Master Data Schemas ---

class MaterialRuleBase(BaseModel):
    fabric_width_inches: Optional[int] = None
    length_required: float
    unit: str = "meters"

class MaterialRuleCreate(MaterialRuleBase):
    pass

class MaterialRule(MaterialRuleBase):
    id: int
    size_id: int

    model_config = ConfigDict(from_attributes=True)

class SizeBase(BaseModel):
    label: str
    order_index: int = 0
    is_active: bool = True

class SizeCreate(SizeBase):
    pass

class Size(SizeBase):
    id: int
    product_id: int
    material_rules: List[MaterialRule] = []

    model_config = ConfigDict(from_attributes=True)

class ProductBase(BaseModel):
    name: str
    category: str = "General"
    is_active: bool = True

class ProductCreate(ProductBase):
    pass

class Product(ProductBase):
    id: int
    sizes: List[Size] = []

    model_config = ConfigDict(from_attributes=True)

class TailorBase(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    is_active: bool = True

class TailorCreate(TailorBase):
    pass

class Tailor(TailorBase):
    id: int

    model_config = ConfigDict(from_attributes=True)

# --- School Schemas ---

class SchoolBase(BaseModel):
    name: str

class SchoolCreate(SchoolBase):
    pass

class School(SchoolBase):
    id: int

    model_config = ConfigDict(from_attributes=True)

# --- Delivery Schemas ---

class DeliveryCreate(BaseModel):
    quantity_delivered: int = Field(..., gt=0)
    date_delivered: Optional[datetime] = None

class Delivery(BaseModel):
    id: int
    order_line_id: int
    quantity_delivered: int
    date_delivered: datetime

    model_config = ConfigDict(from_attributes=True)

# --- Order Schemas ---

class OrderLineBase(BaseModel):
    product_id: int
    size_id: int
    school_id: Optional[int] = None
    fabric_width_inches: Optional[int] = None
    quantity: int = Field(..., gt=0)

class OrderLineCreate(OrderLineBase):
    rule_id: Optional[int] = None
    group_id: Optional[str] = None
    given_cloth: Optional[float] = None

class OrderLineUpdate(BaseModel):
    product_id: Optional[int] = None
    size_id: Optional[int] = None
    school_id: Optional[int] = None
    fabric_width_inches: Optional[int] = None
    quantity: Optional[int] = Field(None, gt=0)
    rule_id: Optional[int] = None
    given_cloth: Optional[float] = None

class OrderLine(OrderLineBase):
    id: int
    order_id: int
    product_name: str
    size_label: str
    school_name: Optional[str] = None
    material_req_per_unit: float
    unit: str
    total_material_req: float
    delivered_qty: int = 0 
    pending_qty: int = 0
    group_id: Optional[str] = None
    given_cloth: Optional[float] = None
    deliveries: List[Delivery] = []

    model_config = ConfigDict(from_attributes=True)

class OrderCreate(BaseModel):
    tailor_id: int
    # school_id: Optional[int] = None # REMOVED
    order_lines: List[OrderLineCreate]
    created_at: Optional[datetime] = None
    notes: Optional[str] = None
    slip_no: Optional[str] = None
    given_cloth: Optional[float] = None
    send_email: bool = False

class OrderUpdate(BaseModel):
    tailor_id: Optional[int] = None
    created_at: Optional[datetime] = None
    notes: Optional[str] = None
    slip_no: Optional[str] = None
    status: Optional[Literal["Pending", "In Progress", "Completed"]] = None

class Order(BaseModel):
    id: int
    tailor_id: int
    tailor_name: str
    # school_id: Optional[int] = None # REMOVED
    # school_name: Optional[str] = None # REMOVED
    status: str
    created_at: datetime
    notes: Optional[str] = None
    slip_no: Optional[str] = None
    given_cloth: Optional[float] = None
    order_lines: List[OrderLine] = []

    model_config = ConfigDict(from_attributes=True)

# --- Dashboard Schemas ---

class ProductStat(BaseModel):
    name: str
    quantity: int

class TailorStat(BaseModel):
    name: str
    order_count: int

class DashboardStats(BaseModel):
    active_orders: int
    material_issued: float
    material_work_done: float
    material_work_pending: float
    top_products: List[ProductStat]
    top_tailors: List[TailorStat]

# --- Admin Schemas ---

class AdminPasswordVerify(BaseModel):
    password: str

class AdminPasswordChange(BaseModel):
    current_password: str
    new_password: str
