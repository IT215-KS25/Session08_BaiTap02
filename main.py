from fastapi import FastAPI, status, HTTPException, Request, Query
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, field_validator
from typing import Any, Literal, Optional
from datetime import datetime, date
import re

app = FastAPI()

assets = [
    {"id": 1, "serial_number": "SN-MAC-01", "model": "MacBook Pro M3", "stock_available": 5, "status": "READY"},
    {"id": 2, "serial_number": "SN-DELL-02", "model": "Dell UltraSharp 27", "stock_available": 10, "status": "READY"},
    {"id": 3, "serial_number": "SN-THINK-03", "model": "ThinkPad X1 Carbon", "stock_available": 0, "status": "REPAIRING"}
]

allocations = [
    {
        "id": 1,
        "asset_id": 1,
        "employee_email": "dev.nguyen@company.com",
        "allocated_quantity": 1,
        "start_date": "2026-07-01",
        "duration_months": 12
    }
]

AssetStatus = Literal["READY", "ALLOCATED", "REPAIRING", "SCRAPPED"]
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


# =============== Schemas ===============
class AssetCreate(BaseModel):
    serial_number: str
    model: str
    stock_available: int
    status: AssetStatus

    @field_validator("serial_number")
    @classmethod
    def validate_serial_number(cls, value: str):
        value_stripped = value.strip()
        if not value_stripped:
            raise ValueError("serial_number không được để rỗng")
        return value_stripped

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str):
        value_stripped = value.strip()
        if not (2 <= len(value_stripped) <= 255):
            raise ValueError("model phải có độ dài từ 2 đến 255 ký tự")
        return value_stripped

    @field_validator("stock_available")
    @classmethod
    def validate_stock_available(cls, value: int):
        if value < 0:
            raise ValueError("stock_available phải lớn hơn hoặc bằng 0")
        return value


class AssetUpdate(AssetCreate):
    pass


class AllocationCreate(BaseModel):
    asset_id: int
    employee_email: str
    allocated_quantity: int
    start_date: date
    duration_months: int

    @field_validator("employee_email")
    @classmethod
    def validate_employee_email(cls, value: str):
        value_stripped = value.strip()
        if not EMAIL_REGEX.match(value_stripped):
            raise ValueError("employee_email không đúng định dạng email hợp lệ")
        return value_stripped

    @field_validator("allocated_quantity")
    @classmethod
    def validate_allocated_quantity(cls, value: int):
        if value <= 0:
            raise ValueError("allocated_quantity phải là số nguyên lớn hơn 0")
        return value

    @field_validator("duration_months")
    @classmethod
    def validate_duration_months(cls, value: int):
        if not (1 <= value <= 12):
            raise ValueError("duration_months phải nằm trong khoảng từ 1 đến 12 tháng")
        return value


class APIResponse(BaseModel):
    status: str
    message: str
    data: Any | None = None
    error: Any | None = None
    timestamp: str
    path: str


# ============== API Response helper ===============
def create_response(status_code, status, message, data=None, error=None, path=""):
    return JSONResponse(
        status_code=status_code,
        content={
            "status": status,
            "message": message,
            "data": data,
            "error": error,
            "timestamp": datetime.now().isoformat(),
            "path": path
        }
    )


# ============= Exception Handlers ==============
@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    return create_response(
        status_code=exc.status_code,
        status="fail",
        message=exc.detail,
        error=exc.detail,
        path=request.url.path
    )


@app.exception_handler(RequestValidationError)
def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(loc) for loc in e["loc"]), "message": e["msg"]}
        for e in exc.errors()
    ]
    return create_response(
        status_code=422,
        status="error",
        message="Dữ liệu không hợp lệ",
        error=errors,
        path=request.url.path
    )


# =============== Helpers ===============
def find_asset(asset_id: int):
    for asset in assets:
        if asset["id"] == asset_id:
            return asset
    return None


def next_id(items: list[dict]) -> int:
    return max((item["id"] for item in items), default=0) + 1


# =============== Assets ==================
@app.get("/assets", tags=["Assets"], status_code=status.HTTP_200_OK)
def get_assets(
    request: Request,
    keyword: Optional[str] = Query(default=None),
    status_filter: Optional[AssetStatus] = Query(default=None, alias="status"),
    min_stock: Optional[int] = Query(default=None),
):
    result = assets

    if keyword:
        keyword_lower = keyword.lower()
        result = [
            a for a in result
            if keyword_lower in a["serial_number"].lower() or keyword_lower in a["model"].lower()
        ]

    if status_filter:
        result = [a for a in result if a["status"] == status_filter]

    if min_stock is not None:
        result = [a for a in result if a["stock_available"] >= min_stock]

    return create_response(
        status_code=status.HTTP_200_OK,
        status="success",
        message="Lấy danh mục tài sản thiết bị thành công",
        data=result,
        path=request.url.path
    )


@app.get("/assets/{asset_id}", tags=["Assets"], status_code=status.HTTP_200_OK)
def get_asset_by_id(asset_id: int, request: Request):
    asset = find_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    return create_response(
        status_code=status.HTTP_200_OK,
        status="success",
        message="Lấy thông tin tài sản thiết bị thành công",
        data=asset,
        path=request.url.path
    )


@app.post("/assets", tags=["Assets"], status_code=status.HTTP_201_CREATED)
def create_asset(payload: AssetCreate, request: Request):
    if any(a["serial_number"].lower() == payload.serial_number.lower() for a in assets):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Serial number '{payload.serial_number}' đã tồn tại"
        )

    new_asset = {
        "id": next_id(assets),
        "serial_number": payload.serial_number,
        "model": payload.model,
        "stock_available": payload.stock_available,
        "status": payload.status,
    }
    assets.append(new_asset)

    return create_response(
        status_code=status.HTTP_201_CREATED,
        status="success",
        message="Khai báo tài sản thiết bị thành công",
        data=new_asset,
        path=request.url.path
    )


@app.put("/assets/{asset_id}", tags=["Assets"], status_code=status.HTTP_200_OK)
def update_asset(asset_id: int, payload: AssetUpdate, request: Request):
    asset = find_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    if any(a["serial_number"].lower() == payload.serial_number.lower() and a["id"] != asset_id for a in assets):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Serial number '{payload.serial_number}' đã tồn tại"
        )

    asset["serial_number"] = payload.serial_number
    asset["model"] = payload.model
    asset["stock_available"] = payload.stock_available
    asset["status"] = payload.status

    return create_response(
        status_code=status.HTTP_200_OK,
        status="success",
        message="Cập nhật tài sản thiết bị thành công",
        data=asset,
        path=request.url.path
    )


@app.delete("/assets/{asset_id}", tags=["Assets"], status_code=status.HTTP_200_OK)
def delete_asset(asset_id: int, request: Request):
    asset = find_asset(asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    assets.remove(asset)

    return create_response(
        status_code=status.HTTP_200_OK,
        status="success",
        message="Xóa tài sản thiết bị thành công",
        data=None,
        path=request.url.path
    )


# =============== Allocations ==================
@app.get("/allocations", tags=["Allocations"], status_code=status.HTTP_200_OK)
def get_allocations(request: Request):
    return create_response(
        status_code=status.HTTP_200_OK,
        status="success",
        message="Lấy danh sách lịch sử cấp phát thành công",
        data=allocations,
        path=request.url.path
    )


@app.post("/allocations", tags=["Allocations"], status_code=status.HTTP_201_CREATED)
def create_allocation(payload: AllocationCreate, request: Request):
    asset = find_asset(payload.asset_id)
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    if asset["status"] != "READY":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Thiết bị hiện không ở trạng thái READY"
        )

    if payload.allocated_quantity > asset["stock_available"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Số lượng cấp phát vượt quá tồn kho khả dụng của thiết bị"
        )

    new_allocation = {
        "id": next_id(allocations),
        "asset_id": payload.asset_id,
        "employee_email": payload.employee_email,
        "allocated_quantity": payload.allocated_quantity,
        "start_date": payload.start_date.isoformat(),
        "duration_months": payload.duration_months,
    }
    allocations.append(new_allocation)

    return create_response(
        status_code=status.HTTP_201_CREATED,
        status="success",
        message="Đăng ký cấp phát thiết bị thành công",
        data=new_allocation,
        path=request.url.path
    )