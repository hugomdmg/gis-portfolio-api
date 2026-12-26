import os
from pathlib import Path

import numpy as np
import rasterio

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from rio_tiler.io import COGReader


from rasterio.windows import from_bounds
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds

router = APIRouter(prefix="/terrain/cog", tags=["COG Terrain"])

BASE_DIR = Path(__file__).resolve().parent.parent

COG_PATH = Path(os.getenv("COG_PATH", str(BASE_DIR / "data" / "world_global_cog_EPSG4326.tif")))


def check_cog():
    if not COG_PATH.is_file():
        raise HTTPException(status_code=404, detail=f"COG no encontrado: {COG_PATH}")


@router.get("/grid")
def get_elevation_grid(
    west: float = Query(..., ge=-180, le=180),
    south: float = Query(..., ge=-90, le=90),
    east: float = Query(..., ge=-180, le=180),
    north: float = Query(..., ge=-90, le=90),
    width: int = Query(256, ge=2, le=1024),
    height: int = Query(256, ge=2, le=1024),
):
    """
    Devuelve una matriz de elevaciones float32 en binario.
    Las coordenadas de entrada están en EPSG:4326.
    """

    if west >= east or south >= north:
        raise HTTPException(
            status_code=400, detail="Los límites geográficos no son válidos."
        )

    try:
        with rasterio.open(COG_PATH) as src:

            if src.crs is None:
                raise HTTPException(
                    status_code=500, detail="El COG no tiene un CRS definido."
                )

            # Convertir los límites desde EPSG:4326 al CRS del COG.
            if src.crs.to_epsg() == 4326:
                bounds = (west, south, east, north)
            else:
                bounds = transform_bounds(
                    "EPSG:4326", src.crs, west, south, east, north, densify_pts=21
                )

            window = from_bounds(*bounds, transform=src.transform)

            # Leer únicamente la ventana solicitada y reducirla
            # o ampliarla a la resolución requerida.
            data = src.read(
                1,
                window=window,
                out_shape=(height, width),
                masked=True,
                resampling=Resampling.bilinear,
                boundless=True,
                fill_value=src.nodata if src.nodata is not None else -9999,
            )

            nodata = -9999.0

            # Convertir a float32 y conservar NoData con un valor conocido.
            grid = np.asarray(data.filled(nodata), dtype="<f4")

            # Orden de filas: norte a sur, adecuado para la malla.
            payload = grid.tobytes(order="C")

            return Response(
                content=payload,
                media_type="application/octet-stream",
                headers={
                    "X-Grid-Width": str(width),
                    "X-Grid-Height": str(height),
                    "X-NoData": str(nodata),
                    "X-Dtype": "float32",
                },
            )

    except Exception as exc:
        import traceback

        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=f"Error leyendo el COG: {type(exc).__name__}: {str(exc)}"
        )


# 1. METADATOS
@router.get("/metadata")
def cog_metadata():
    check_cog()

    try:
        with rasterio.open(COG_PATH) as ds:
            return {
                "file": COG_PATH.name,
                "width": ds.width,
                "height": ds.height,
                "bands": ds.count,
                "crs": str(ds.crs),
                "bounds": {
                    "left": ds.bounds.left,
                    "bottom": ds.bounds.bottom,
                    "right": ds.bounds.right,
                    "top": ds.bounds.top,
                },
                "resolution": ds.res,
                "nodata": ds.nodata,
                "dtype": ds.dtypes[0],
                "overviews": ds.overviews(1),
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# 2. TESSELAS XYZ
@router.get("/tiles/{z}/{x}/{y}.png")
def cog_tile(z: int, x: int, y: int):
    check_cog()

    if not 0 <= z <= 24:
        raise HTTPException(400, "Zoom no válido")

    limit = 2**z

    if not (0 <= x < limit and 0 <= y < limit):
        raise HTTPException(400, "Coordenadas XYZ no válidas")

    try:
        with COGReader(str(COG_PATH)) as cog:
            tile = cog.tile(x, y, z, tilesize=256)
            content = tile.render(img_format="PNG")

        return Response(
            content=content,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# 3. ELEVACIÓN DE UN PUNTO
@router.get("/elevation")
def cog_elevation(
    lon: float = Query(..., ge=-180, le=180), lat: float = Query(..., ge=-90, le=90)
):
    check_cog()

    try:
        with COGReader(str(COG_PATH)) as cog:
            result = cog.point(lon, lat)
            value = result.data[0, 0, 0]

            elevation = None if np.ma.is_masked(value) else float(value)

        return {
            "longitude": lon,
            "latitude": lat,
            "elevation": elevation,
            "unit": "meters",
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# 4. ESTADÍSTICAS
@router.get("/statistics")
def cog_statistics():
    check_cog()

    try:
        with rasterio.open(COG_PATH) as ds:
            height = min(ds.height, 2048)
            width = min(ds.width, 4096)

            data = ds.read(
                1,
                out_shape=(height, width),
                masked=True,
                resampling=rasterio.enums.Resampling.average,
            )

            values = data.compressed()

            if values.size == 0:
                raise HTTPException(status_code=404, detail="No hay datos válidos")

            return {
                "method": "sampled",
                "valid_samples": int(values.size),
                "minimum": float(np.min(values)),
                "maximum": float(np.max(values)),
                "mean": float(np.mean(values)),
                "median": float(np.median(values)),
                "percentile_25": float(np.percentile(values, 25)),
                "percentile_75": float(np.percentile(values, 75)),
                "unit": "meters",
            }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
