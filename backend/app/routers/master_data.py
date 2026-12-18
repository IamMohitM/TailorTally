from fastapi import APIRouter, Depends, HTTPException
from io import BytesIO
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import List
from .. import models, schemas
from ..database import get_db
from fastapi import UploadFile, File
from ..utils.import_utils import process_master_data_file

router = APIRouter(
    prefix="/master-data",
    tags=["master-data"]
)

# --- Products ---

@router.get("/products", response_model=List[schemas.Product])
def read_products(skip: int = 0, limit: int = 1000, db: Session = Depends(get_db)):
    products = (
        db.query(models.Product)
        .order_by(func.lower(models.Product.name), models.Product.id)
        .offset(skip)
        .limit(limit)
        .all()
    )
    return products

@router.post("/products", response_model=schemas.Product)
def create_product(product: schemas.ProductCreate, db: Session = Depends(get_db)):
    db_product = models.Product(**product.dict())
    db.add(db_product)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"A product named '{product.name}' already exists. Please choose a different name."
        )
    db.refresh(db_product)
    return db_product

@router.put("/products/{product_id}", response_model=schemas.Product)
def update_product(product_id: int, product: schemas.ProductCreate, db: Session = Depends(get_db)):
    db_product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    for key, value in product.dict().items():
        setattr(db_product, key, value)
    
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"A product named '{product.name}' already exists. Please choose a different name."
        )
    db.refresh(db_product)
    return db_product

@router.delete("/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    db_product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not db_product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    try:
        db.delete(db_product)
        db.commit()
    except Exception as e:
        db.rollback()
        # Check for integrity error (foreign key constraint)
        # Note: Exception type might vary based on DB driver, but generic catch is safe for now to prevent crash
        if "integrity" in str(e).lower() or "constraint" in str(e).lower():
             raise HTTPException(status_code=400, detail="Cannot delete product because it is used in existing orders.")
        raise HTTPException(status_code=500, detail=str(e))
    
    return {"message": "Product deleted successfully"}


# --- Sizes ---

@router.post("/products/{product_id}/sizes", response_model=schemas.Size)
def create_size(product_id: int, size: schemas.SizeCreate, db: Session = Depends(get_db)):
    # Check if product exists
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    db_size = models.Size(**size.dict(), product_id=product_id)
    db.add(db_size)
    db.commit()
    db.refresh(db_size)
    return db_size

@router.put("/sizes/{size_id}", response_model=schemas.Size)
def update_size(size_id: int, size: schemas.SizeCreate, db: Session = Depends(get_db)):
    db_size = db.query(models.Size).filter(models.Size.id == size_id).first()
    if not db_size:
        raise HTTPException(status_code=404, detail="Size not found")
    
    for key, value in size.dict().items():
        setattr(db_size, key, value)
    
    db.commit()
    db.refresh(db_size)
    return db_size

@router.delete("/sizes/{size_id}")
def delete_size(size_id: int, db: Session = Depends(get_db)):
    db_size = db.query(models.Size).filter(models.Size.id == size_id).first()
    if not db_size:
        raise HTTPException(status_code=404, detail="Size not found")
    
    try:
        db.delete(db_size)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Cannot delete this size because it is already used in existing orders."
        )
    except Exception as e:
        db.rollback()
        if "integrity" in str(e).lower() or "constraint" in str(e).lower():
            raise HTTPException(
                status_code=400,
                detail="Cannot delete this size because it is already used in existing orders."
            )
        raise HTTPException(status_code=500, detail=str(e))
    
    return {"message": "Size deleted successfully"}


# --- Material Rules ---

@router.get("/sizes/{size_id}/rules", response_model=List[schemas.MaterialRule])
def read_material_rules(size_id: int, db: Session = Depends(get_db)):
    rules = db.query(models.MaterialRule).filter(models.MaterialRule.size_id == size_id).all()
    return rules

# --- Tailors ---

@router.get("/tailors", response_model=List[schemas.Tailor])
def read_tailors(db: Session = Depends(get_db)):
    return (
        db.query(models.Tailor)
        .order_by(func.lower(models.Tailor.name), models.Tailor.id)
        .all()
    )

@router.post("/tailors", response_model=schemas.Tailor)
def create_tailor(tailor: schemas.TailorCreate, db: Session = Depends(get_db)):
    db_tailor = models.Tailor(**tailor.dict())
    db.add(db_tailor)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"A tailor named '{tailor.name}' already exists. Please choose a different name."
        )
    db.refresh(db_tailor)
    return db_tailor

@router.put("/tailors/{tailor_id}", response_model=schemas.Tailor)
def update_tailor(tailor_id: int, tailor: schemas.TailorCreate, db: Session = Depends(get_db)):
    db_tailor = db.query(models.Tailor).filter(models.Tailor.id == tailor_id).first()
    if not db_tailor:
        raise HTTPException(status_code=404, detail="Tailor not found")
    
    for key, value in tailor.dict().items():
        setattr(db_tailor, key, value)
    
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"A tailor named '{tailor.name}' already exists. Please choose a different name."
        )
    db.refresh(db_tailor)
    return db_tailor

@router.post("/upload")
async def upload_master_data(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        contents = await file.read()
        file_obj = BytesIO(contents)
        # Pass the file-like object directly to the utility
        stats = process_master_data_file(file_obj, db, file.filename)
        return {"message": "Import successful", "stats": stats}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")
