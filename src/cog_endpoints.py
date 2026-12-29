
import os
from pathlib import Path

import numpy as np
import rasterio

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from rio_tiler.io import COGReader

from rasterio.windows import from_bounds, Window
from rasterio.enums import Resampling
from rasterio.warp import transform_bounds


router = APIRouter(prefix="/terrain/cog", tags=["COG Terrain"])

BASE_DIR = Path(__file__).resolve().parent.parent

COG_PATH = Path(
    os.getenv(
        "COG_PATH",
        str(BASE_DIR / "data" / "world_global_cog_EPSG4326.tif")
    )
)

NODATA = -9999.0


def check_cog():
    if not COG_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"COG no encontrado: {COG_PATH}"
        )


def response_grid(grid, width, height):
    return Response(
        content=np.asarray(grid, dtype="<f4").tobytes(order="C"),
        media_type="application/octet-stream",
        headers={
            "X-Grid-Width": str(width),
            "X-Grid-Height": str(height),
            "X-NoData": str(NODATA),
            "X-Dtype": "float32",
        },
    )


# ============================================================
# 1. GRID DE ELEVACIONES
# ============================================================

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
    Devuelve una matriz float32 en binario.

    - Coordenadas de entrada EPSG:4326.
    - Conserva las dimensiones solicitadas.
    - Rellena zonas fuera de la cobertura con NoData.
    - Utiliza automáticamente los overviews del COG.
    """

    if west >= east or south >= north:
        raise HTTPException(
            status_code=400,
            detail="Los límites geográficos no son válidos."
        )

    try:
        with rasterio.open(COG_PATH) as src:

            if src.crs is None:
                raise HTTPException(
                    status_code=500,
                    detail="El COG no tiene un CRS definido."
                )

            if src.crs.to_epsg() == 4326:
                bounds = (west, south, east, north)
            else:
                bounds = transform_bounds(
                    "EPSG:4326",
                    src.crs,
                    west,
                    south,
                    east,
                    north,
                    densify_pts=21
                )

            window = from_bounds(
                *bounds,
                transform=src.transform
            )

            grid = np.full(
                (height, width),
                NODATA,
                dtype="<f4"
            )

            raster_window = Window(
                0,
                0,
                src.width,
                src.height
            )

            # Comprobar intersección antes de leer.
            col_min = max(window.col_off, raster_window.col_off)
            row_min = max(window.row_off, raster_window.row_off)

            col_max = min(
                window.col_off + window.width,
                raster_window.col_off + raster_window.width
            )

            row_max = min(
                window.row_off + window.height,
                raster_window.row_off + raster_window.height
            )

            if col_max <= col_min or row_max <= row_min:
                return response_grid(grid, width, height)

            intersection = Window(
                col_min,
                row_min,
                col_max - col_min,
                row_max - row_min
            )

            # Posición de la intersección en la cuadrícula de salida.
            col_start = max(
                0,
                int(np.floor(
                    (col_min - window.col_off)
                    / window.width * width
                ))
            )

            row_start = max(
                0,
                int(np.floor(
                    (row_min - window.row_off)
                    / window.height * height
                ))
            )

            col_end = min(
                width,
                int(np.ceil(
                    (col_max - window.col_off)
                    / window.width * width
                ))
            )

            row_end = min(
                height,
                int(np.ceil(
                    (row_max - window.row_off)
                    / window.height * height
                ))
            )

            if col_end > col_start and row_end > row_start:

                out_width = col_end - col_start
                out_height = row_end - row_start

                data = src.read(
                    1,
                    window=intersection,
                    out_shape=(out_height, out_width),
                    masked=True,
                    resampling=Resampling.bilinear
                )

                values = np.asarray(
                    data.filled(NODATA),
                    dtype="<f4"
                )

                grid[
                    row_start:row_end,
                    col_start:col_end
                ] = values

            return response_grid(grid, width, height)

    except HTTPException:
        raise

    except Exception as exc:
        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=f"Error leyendo el COG: {type(exc).__name__}: {str(exc)}"
        )


# ============================================================
# 2. METADATOS
# ============================================================

# @router.get("/metadata")
# def cog_metadata():
#     check_cog()

#     try:
#         with rasterio.open(COG_PATH) as ds:
#             return {
#                 "file": COG_PATH.name,
#                 "width": ds.width,
#                 "height": ds.height,
#                 "bands": ds.count,
#                 "crs": str(ds.crs),
#                 "bounds": {
#                     "left": ds.bounds.left,
#                     "bottom": ds.bounds.bottom,
#                     "right": ds.bounds.right,
#                     "top": ds.bounds.top,
#                 },
#                 "resolution": ds.res,
#                 "nodata": ds.nodata,
#                 "dtype": ds.dtypes[0],
#                 "overviews": ds.overviews(1),
#             }

#     except Exception as exc:
#         raise HTTPException(
#             status_code=500,
#             detail=str(exc)
#         )


# # ============================================================
# # 3. TESSELAS XYZ
# # ============================================================

# @router.get("/tiles/{z}/{x}/{y}.png")
# def cog_tile(z: int, x: int, y: int):
#     check_cog()

#     if not 0 <= z <= 24:
#         raise HTTPException(
#             status_code=400,
#             detail="Zoom no válido"
#         )

#     limit = 2 ** z

#     if not (0 <= x < limit and 0 <= y < limit):
#         raise HTTPException(
#             status_code=400,
#             detail="Coordenadas XYZ no válidas"
#         )

#     try:
#         with COGReader(str(COG_PATH)) as cog:
#             tile = cog.tile(
#                 x,
#                 y,
#                 z,
#                 tilesize=256
#             )

#             content = tile.render(
#                 img_format="PNG"
#             )

#         return Response(
#             content=content,
#             media_type="image/png",
#             headers={
#                 "Cache-Control": "public, max-age=86400"
#             },
#         )

#     except Exception as exc:
#         raise HTTPException(
#             status_code=500,
#             detail=str(exc)
#         )


# # ============================================================
# # 4. ELEVACIÓN DE UN PUNTO
# # ============================================================

# @router.get("/elevation")
# def cog_elevation(
#     lon: float = Query(..., ge=-180, le=180),
#     lat: float = Query(..., ge=-90, le=90)
# ):
#     check_cog()

#     try:
#         with COGReader(str(COG_PATH)) as cog:
#             result = cog.point(lon, lat)
#             value = result.data[0, 0, 0]

#             elevation = (
#                 None
#                 if np.ma.is_masked(value)
#                 else float(value)
#             )

#         return {
#             "longitude": lon,
#             "latitude": lat,
#             "elevation": elevation,
#             "unit": "meters",
#         }

#     except Exception as exc:
#         raise HTTPException(
#             status_code=500,
#             detail=str(exc)
#         )


# # ============================================================
# # 5. ESTADÍSTICAS
# # ============================================================

# @router.get("/statistics")
# def cog_statistics():
#     check_cog()

#     try:
#         with rasterio.open(COG_PATH) as ds:

#             height = min(ds.height, 2048)
#             width = min(ds.width, 4096)

#             data = ds.read(
#                 1,
#                 out_shape=(height, width),
#                 masked=True,
#                 resampling=Resampling.average,
#             )

#             values = data.compressed()

#             if values.size == 0:
#                 raise HTTPException(
#                     status_code=404,
#                     detail="No hay datos válidos"
#                 )

#             return {
#                 "method": "sampled",
#                 "valid_samples": int(values.size),
#                 "minimum": float(np.min(values)),
#                 "maximum": float(np.max(values)),
#                 "mean": float(np.mean(values)),
#                 "median": float(np.median(values)),
#                 "percentile_25": float(
#                     np.percentile(values, 25)
#                 ),
#                 "percentile_75": float(
#                     np.percentile(values, 75)
#                 ),
#                 "unit": "meters",
#             }

#     except HTTPException:
#         raise

#     except Exception as exc:
#         raise HTTPException(
#             status_code=500,
#             detail=str(exc)
#         )
