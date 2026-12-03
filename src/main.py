from contextlib import closing
from pathlib import Path

import psycopg2
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from psycopg2.extras import RealDictCursor

from config import settings
from .importer import import_raster

BASE_DIR = Path(__file__).resolve().parent.parent
RASTER_PATH = BASE_DIR / "data" / "world.tif"
SQL_DIR = Path(__file__).resolve().parent / "sql"
TABLE = "public.mapa_raster"
DB = dict(host=settings.DB_HOST, port=settings.DB_PORT, database=settings.DB_NAME,
          user=settings.DB_USER, password=settings.DB_PASSWORD)
LOD = {0: (30, 30), 1: (10, 30), 2: (2, 60)}  # nivel -> (grados por tesela, píxeles por lado)

app = FastAPI(title=settings.APP_NAME)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


def query(name, params=None, one=False):
    try:
        with closing(psycopg2.connect(**DB)) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute((SQL_DIR / f"{name}.sql").read_text(), params)
            return cur.fetchone() if one else cur.fetchall()
    except psycopg2.Error as e:
        raise HTTPException(500, f"Error consultando PostGIS: {e}")


def terrain_grid(min_lon, min_lat, max_lon, max_lat, width, height, **extra):
    bounds = dict(min_lon=min_lon, min_lat=min_lat, max_lon=max_lon, max_lat=max_lat)
    elevations = [[None] * width for _ in range(height)]
    for r in query("grid", {**bounds, "width": width, "height": height}):
        elevations[r["row_idx"]][r["col_idx"]] = r["elevation"]
    return {**extra, "crs": "EPSG:4326", "bounds": bounds,
            "width": width, "height": height, "elevations": elevations}


def tile_grid(size, x, y, width, height, **extra):
    if not (0 <= x < 360 // size and 0 <= y < 120 // size):
        raise HTTPException(400, "tile_x / tile_y fuera de rango")
    lon, lat = -180 + x * size, -60 + y * size
    return terrain_grid(lon, lat, lon + size, lat + size, width, height,
                        tile_x=x, tile_y=y, **extra)


@app.get("/")
def root():
    return {"app": settings.APP_NAME}


@app.post("/rasters/import")
def post_import_raster():
    if not RASTER_PATH.is_file():
        raise HTTPException(404, f"No se encuentra el raster: {RASTER_PATH}")
    import_raster(RASTER_PATH, TABLE, DB, SQL_DIR / "cleanup.sql")
    return {"message": "Raster importado y optimizado correctamente", "file": RASTER_PATH.name,
            "table": TABLE, "srid": 4326, "nodata_value": 0, "tile_size": "256x256"}


@app.get("/rasters")
def get_rasters():
    return {"message": "Información del raster", "raster": query("raster_info", one=True)}


@app.get("/terrain/download")
def download_terrain():
    if not RASTER_PATH.is_file():
        raise HTTPException(404, "No se encuentra el archivo GeoTIFF original")
    return FileResponse(str(RASTER_PATH), media_type="image/tiff", filename="world.tif")


@app.get("/terrain/grid")
def get_terrain_grid(
    min_lon: float = Query(-180, ge=-180, le=180), min_lat: float = Query(-60, ge=-90, le=90),
    max_lon: float = Query(180, ge=-180, le=180), max_lat: float = Query(60, ge=-90, le=90),
    width: int = Query(360, ge=2, le=512), height: int = Query(120, ge=2, le=512),
):
    if min_lon >= max_lon or min_lat >= max_lat:
        raise HTTPException(400, "Los límites geográficos no son válidos")
    return terrain_grid(min_lon, min_lat, max_lon, max_lat, width, height)


@app.get("/terrain/tile/{tile_x}/{tile_y}")
def get_terrain_tile(tile_x: int, tile_y: int, width: int = Query(30, ge=2, le=256),
                     height: int = Query(30, ge=2, le=256)):
    return tile_grid(10, tile_x, tile_y, width, height)


@app.get("/terrain/lod/{level}/{tile_x}/{tile_y}")
def get_terrain_lod_tile(level: int, tile_x: int, tile_y: int):
    if level not in LOD:
        raise HTTPException(400, "Nivel LOD no válido")
    size, res = LOD[level]
    return tile_grid(size, tile_x, tile_y, res, res, level=level, tile_size_degrees=size)