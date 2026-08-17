from contextlib import asynccontextmanager
import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    status,
)
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    generate_latest,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import (
    Base,
    engine,
    get_database_session,
)
from app.logging_config import configure_logging
from app.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_IN_PROGRESS,
    HTTP_REQUESTS_TOTAL,
)
from app.models import Order, Product
from app.routers.incidents import (
    router as incidents_router,
)
from app.schemas import (
    OrderCreate,
    OrderResponse,
    ProductCreate,
    ProductResponse,
)


configure_logging()
logger = logging.getLogger("aegisops.api")

STATIC_DIRECTORY = (
    Path(__file__).resolve().parent / "static"
)


@asynccontextmanager
async def lifespan(application: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="AegisOps Demo Service",
    description=(
        "A sample service monitored by the "
        "AegisOps platform."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(incidents_router)

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIRECTORY),
    name="static",
)


@app.get(
    "/console",
    include_in_schema=False,
)
def incident_console():
    return FileResponse(
        STATIC_DIRECTORY / "index.html"
    )
@app.middleware("http")
async def observe_requests(request: Request, call_next):
    request_id = request.headers.get(
        "X-Request-ID",
        str(uuid4()),
    )

    method = request.method
    status_code = 500
    start_time = perf_counter()

    active_requests = HTTP_REQUESTS_IN_PROGRESS.labels(
        method=method,
    )
    active_requests.inc()

    try:
        response = await call_next(request)
        status_code = response.status_code

        duration_seconds = perf_counter() - start_time
        duration_ms = round(duration_seconds * 1000, 2)

        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)

        response.headers["X-Request-ID"] = request_id

        logger.info(
            "Request completed",
            extra={
                "event": "request_completed",
                "request_id": request_id,
                "method": method,
                "path": path,
                "status_code": status_code,
                "duration_ms": duration_ms,
            },
        )

        return response

    except Exception:
        duration_seconds = perf_counter() - start_time
        duration_ms = round(duration_seconds * 1000, 2)

        logger.exception(
            "Request failed",
            extra={
                "event": "request_failed",
                "request_id": request_id,
                "method": method,
                "path": request.url.path,
                "status_code": status_code,
                "duration_ms": duration_ms,
            },
        )

        raise

    finally:
        duration_seconds = perf_counter() - start_time

        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)

        active_requests.dec()

        HTTP_REQUESTS_TOTAL.labels(
            method=method,
            path=path,
            status_code=str(status_code),
        ).inc()

        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=method,
            path=path,
        ).observe(duration_seconds)

@app.get("/")
def read_root():
    return {
        "service": "AegisOps Demo Service",
        "status": "running",
    }


@app.get("/health")
def health_check(
    database_session: Session = Depends(get_database_session),
):
    database_session.execute(text("SELECT 1"))

    return {
        "status": "healthy",
        "database": "connected",
    }

@app.get("/health/live")
def liveness_check():
    return {
        "status": "alive",
    }


@app.get("/health/ready")
def readiness_check(
    database_session: Session = Depends(get_database_session),
):
    database_session.execute(text("SELECT 1"))

    return {
        "status": "ready",
        "database": "connected",
    }

@app.get(
    "/metrics",
    include_in_schema=False,
)
def metrics():
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )
@app.post(
    "/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    product_data: ProductCreate,
    database_session: Session = Depends(get_database_session),
):
    product = Product(
        name=product_data.name,
        price=product_data.price,
    )

    database_session.add(product)
    database_session.commit()
    database_session.refresh(product)

    return product


@app.get(
    "/products",
    response_model=list[ProductResponse],
)
def list_products(
    database_session: Session = Depends(get_database_session),
):
    query = select(Product).order_by(Product.id)
    products = database_session.scalars(query).all()

    return products


@app.post(
    "/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    order_data: OrderCreate,
    database_session: Session = Depends(get_database_session),
):
    product = database_session.get(
        Product,
        order_data.product_id,
    )

    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found",
        )

    order = Order(
        product_id=order_data.product_id,
        quantity=order_data.quantity,
        status="created",
    )

    database_session.add(order)
    database_session.commit()
    database_session.refresh(order)

    return order


@app.get(
    "/orders",
    response_model=list[OrderResponse],
)
def list_orders(
    database_session: Session = Depends(get_database_session),
):
    query = select(Order).order_by(Order.id)
    orders = database_session.scalars(query).all()

    return orders