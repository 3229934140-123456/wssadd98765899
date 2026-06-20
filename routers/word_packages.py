from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from database import get_db
from models import Customer, WordPackage, SensitiveWord
from schemas import (
    WordPackageCreate, WordPackageUpdate, WordPackageResponse,
    SensitiveWordCreate, SensitiveWordUpdate, SensitiveWordResponse,
    PackageType
)
from dependencies import get_current_customer

router = APIRouter(prefix="/word-packages", tags=["词库管理"])


@router.post("", response_model=WordPackageResponse, status_code=status.HTTP_201_CREATED)
def create_word_package(
    package_in: WordPackageCreate,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    if package_in.expires_at and package_in.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="过期时间不能早于当前时间"
        )
    
    package = WordPackage(
        customer_id=current_customer.id,
        name=package_in.name,
        package_type=package_in.package_type,
        notification_level=package_in.notification_level,
        weight_multiplier=package_in.weight_multiplier,
        is_enabled=package_in.is_enabled,
        description=package_in.description,
        expires_at=package_in.expires_at
    )
    
    if package_in.sensitive_words:
        for sw in package_in.sensitive_words:
            package.sensitive_words.append(SensitiveWord(**sw.model_dump()))
    
    db.add(package)
    db.commit()
    db.refresh(package)
    return package


@router.get("", response_model=List[WordPackageResponse])
def list_word_packages(
    package_type: Optional[PackageType] = Query(None, description="按词包类型筛选"),
    is_enabled: Optional[bool] = Query(None, description="按启用状态筛选"),
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    query = db.query(WordPackage).filter(WordPackage.customer_id == current_customer.id)
    
    if package_type:
        query = query.filter(WordPackage.package_type == package_type)
    if is_enabled is not None:
        query = query.filter(WordPackage.is_enabled == is_enabled)
    
    packages = query.order_by(WordPackage.created_at.desc()).all()
    
    now = datetime.utcnow()
    for pkg in packages:
        if pkg.expires_at and pkg.expires_at < now and pkg.is_enabled:
            pkg.is_enabled = False
    db.commit()
    
    return packages


@router.get("/{package_id}", response_model=WordPackageResponse)
def get_word_package(
    package_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    package = db.query(WordPackage).filter(
        WordPackage.id == package_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="词包不存在"
        )
    return package


@router.put("/{package_id}", response_model=WordPackageResponse)
def update_word_package(
    package_id: int,
    package_in: WordPackageUpdate,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    package = db.query(WordPackage).filter(
        WordPackage.id == package_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="词包不存在"
        )
    
    if package_in.expires_at and package_in.expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="过期时间不能早于当前时间"
        )
    
    update_data = package_in.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(package, field, value)
    
    db.commit()
    db.refresh(package)
    return package


@router.delete("/{package_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_word_package(
    package_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    package = db.query(WordPackage).filter(
        WordPackage.id == package_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="词包不存在"
        )
    db.delete(package)
    db.commit()
    return None


@router.post("/{package_id}/words", response_model=SensitiveWordResponse, status_code=status.HTTP_201_CREATED)
def add_sensitive_word(
    package_id: int,
    word_in: SensitiveWordCreate,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    package = db.query(WordPackage).filter(
        WordPackage.id == package_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="词包不存在"
        )
    
    existing = db.query(SensitiveWord).filter(
        SensitiveWord.word_package_id == package_id,
        SensitiveWord.word == word_in.word
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"敏感词 {word_in.word} 已存在于该词包中"
        )
    
    word = SensitiveWord(
        word_package_id=package_id,
        **word_in.model_dump()
    )
    db.add(word)
    db.commit()
    db.refresh(word)
    return word


@router.get("/{package_id}/words", response_model=List[SensitiveWordResponse])
def list_sensitive_words(
    package_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    package = db.query(WordPackage).filter(
        WordPackage.id == package_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="词包不存在"
        )
    
    words = db.query(SensitiveWord).filter(
        SensitiveWord.word_package_id == package_id
    ).order_by(SensitiveWord.created_at.desc()).all()
    return words


@router.put("/words/{word_id}", response_model=SensitiveWordResponse)
def update_sensitive_word(
    word_id: int,
    word_in: SensitiveWordUpdate,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    word = db.query(SensitiveWord).join(WordPackage).filter(
        SensitiveWord.id == word_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not word:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="敏感词不存在"
        )
    
    update_data = word_in.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(word, field, value)
    
    db.commit()
    db.refresh(word)
    return word


@router.delete("/words/{word_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sensitive_word(
    word_id: int,
    db: Session = Depends(get_db),
    current_customer: Customer = Depends(get_current_customer)
):
    word = db.query(SensitiveWord).join(WordPackage).filter(
        SensitiveWord.id == word_id,
        WordPackage.customer_id == current_customer.id
    ).first()
    if not word:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="敏感词不存在"
        )
    db.delete(word)
    db.commit()
    return None
