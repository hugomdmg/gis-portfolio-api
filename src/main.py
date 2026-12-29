
import json
from contextlib import closing
from pathlib import Path

import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from psycopg2.extras import RealDictCursor

from config import settings
from .cog_endpoints import router as cog_router
from .clouds_router import router as clouds_router


# CONFIGURATION

BASE_DIR = Path(__file__).resolve().parent.parent

RASTER_PATH = BASE_DIR / "data" / "world.tif"
TERRAIN_DIR = BASE_DIR / "data" / "terrain"
SQL_DIR = Path(__file__).resolve().parent / "sql"

TABLE = "public.mapa_raster"

DB = {
    "host": settings.DB_HOST,
    "port": settings.DB_PORT,
    "database": settings.DB_NAME,
    "user": settings.DB_USER,
    "password": settings.DB_PASSWORD,
}

LOD = {
    1: {"resolution": 30, "max_x": 36, "max_y": 12},
    2: {"resolution": 24, "max_x": 180, "max_y": 60},
}


# APP

app = FastAPI(title=settings.APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Grid-Width",
        "X-Grid-Height",
        "X-NoData",
        "X-Dtype",
        "X-Byte-Order",
        "X-Cloud-Units",
        "X-Cloud-Source",
    ],
)


# ROUTERS

app.include_router(cog_router)
app.include_router(clouds_router)


# DATABASE

def query(name, one=False):
    path = SQL_DIR / f"{name}.sql"

    if not path.is_file():
        raise HTTPException(500, f"SQL no encontrado: {path}")

    try:
        with closing(psycopg2.connect(**DB)) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(path.read_text())
                return cur.fetchone() if one else cur.fetchall()

    except psycopg2.Error as e:
        raise HTTPException(500, f"Error PostGIS: {e}")


# BINARY TILES

def get_tile_path(level, x, y):
    config = LOD.get(level)

    if not config or not (
        0 <= x < config["max_x"]
        and 0 <= y < config["max_y"]
    ):
        raise HTTPException(404, "Tesela fuera de rango")

    path = TERRAIN_DIR / f"lod{level}" / f"{x}_{y}.bin"

    if not path.is_file():
        raise HTTPException(404, "Tesela no encontrada")

    expected = config["resolution"] ** 2 * 2

    if path.stat().st_size != expected:
        raise HTTPException(500, "Tamaño de tesela incorrecto")

    return path


# ROUTES

@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "status": "online"
    }


@app.post("/rasters/import")
def post_import_raster():
    from .importer import import_raster

    if not RASTER_PATH.is_file():
        raise HTTPException(
            404,
            f"Raster no encontrado: {RASTER_PATH}"
        )

    return import_raster(
        RASTER_PATH,
        TABLE,
        DB,
        SQL_DIR / "cleanup.sql"
    )


@app.get("/rasters")
def get_rasters():
    return query("raster_info", one=True)


@app.get("/terrain/bin/metadata")
def get_terrain_metadata():
    path = TERRAIN_DIR / "metadata.json"

    if not path.is_file():
        raise HTTPException(404, "Metadata no disponible")

    try:
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    except (OSError, json.JSONDecodeError) as e:
        raise HTTPException(
            500,
            f"Error leyendo metadata: {e}"
        )


@app.get("/terrain/bin/{level}/{x}/{y}")
def get_terrain_tile(level: int, x: int, y: int):
    path = get_tile_path(level, x, y)

    return FileResponse(
        path,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "public, max-age=86400"
        },
    )
