from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import asyncio
from datetime import datetime

from config import settings
from database import engine, Base, SessionLocal
from models import AlertTask
from schemas import AlertStatus
from dispatcher import AlertDispatcher

from routers import customers, word_packages, alert_rules, alerts, monitor, channels

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)


async def dispatch_worker():
    while True:
        try:
            db = SessionLocal()
            dispatcher = AlertDispatcher(db)
            await dispatcher.dispatch_all()
            db.close()
        except Exception as e:
            logger.error(f"分发任务异常: {str(e)}")
        await asyncio.sleep(settings.ALERT_QUEUE_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"启动 {settings.PROJECT_NAME} v{settings.PROJECT_VERSION}")
    task = asyncio.create_task(dispatch_worker())
    logger.info(f"告警分发调度器已启动，间隔 {settings.ALERT_QUEUE_INTERVAL} 秒")
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        logger.info("告警分发调度器已停止")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.PROJECT_VERSION,
    description="面向舆情服务商的后端告警服务，提供统一的敏感词命中通知能力",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logger(request: Request, call_next):
    start_time = datetime.utcnow()
    response = await call_next(request)
    process_time = (datetime.utcnow() - start_time).total_seconds() * 1000
    logger.info(
        f"{request.method} {request.url.path} "
        f"status={response.status_code} "
        f"duration={process_time:.2f}ms"
    )
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"未处理的异常: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": "服务器内部错误",
            "message": str(exc)
        }
    )


@app.get("/health", tags=["系统"])
async def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.PROJECT_VERSION,
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/", tags=["系统"])
async def root():
    return {
        "name": settings.PROJECT_NAME,
        "version": settings.PROJECT_VERSION,
        "description": "面向舆情服务商的后端告警服务",
        "docs": "/docs",
        "api_prefix": settings.API_V1_PREFIX
    }


api_prefix = settings.API_V1_PREFIX
app.include_router(customers.router, prefix=api_prefix)
app.include_router(word_packages.router, prefix=api_prefix)
app.include_router(alert_rules.router, prefix=api_prefix)
app.include_router(alerts.router, prefix=api_prefix)
app.include_router(monitor.router, prefix=api_prefix)
app.include_router(channels.router, prefix=api_prefix)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
