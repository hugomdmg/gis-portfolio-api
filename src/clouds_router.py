
import time
import threading

from datetime import datetime, timedelta, timezone

import numpy as np
import requests

from rasterio.io import MemoryFile

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from config import settings


# ============================================================
# CREDENCIALES
# ============================================================

CLIENT_ID = settings.SENTINEL_CLIENT_ID
CLIENT_SECRET = settings.SENTINEL_CLIENT_SECRET


# ============================================================
# ROUTER
# ============================================================

router = APIRouter(
    prefix="/clouds",
    tags=["Clouds"]
)


# ============================================================
# CONFIGURACION
# ============================================================

TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu"
    "/auth/realms/CDSE/protocol/openid-connect/token"
)

PROCESS_URL = (
    "https://sh.dataspace.copernicus.eu/process/v1"
)

NODATA = -9999.0

# Cache de autenticacion
_token = None
_token_expiry = 0

_token_lock = threading.Lock()


# ============================================================
# EVALSCRIPT
# ============================================================

CLOUD_EVALSCRIPT = """
//VERSION=3

function setup() {

    return {
        input: [{
            bands: [
                "CLD",
                "dataMask"
            ]
        }],

        output: {
            id: "default",
            bands: 1,
            sampleType: "FLOAT32"
        }
    };
}

function evaluatePixel(sample) {

    if (sample.dataMask === 0) {
        return [-9999];
    }

    return [sample.CLD];
}
"""


# ============================================================
# 1. AUTENTICACION COPERNICUS
# ============================================================

def get_access_token():

    global _token, _token_expiry

    if not CLIENT_ID or not CLIENT_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Faltan las credenciales de Sentinel Hub."
        )

    # Reutilizar token mientras sea valido
    if _token and time.time() < _token_expiry:
        return _token

    with _token_lock:

        # Comprobar de nuevo despues de adquirir el lock
        if _token and time.time() < _token_expiry:
            return _token

        try:

            response = requests.post(
                TOKEN_URL,

                data={
                    "grant_type": "client_credentials",
                    "client_id": CLIENT_ID,
                    "client_secret": CLIENT_SECRET
                },

                timeout=30
            )

            response.raise_for_status()

            result = response.json()

            _token = result["access_token"]

            expires_in = result.get(
                "expires_in",
                300
            )

            # Renovar antes de la expiracion
            _token_expiry = (
                time.time() + max(30, expires_in - 60)
            )

            return _token

        except requests.RequestException as exc:

            raise HTTPException(
                status_code=502,
                detail=f"Error autenticando con Copernicus: {str(exc)}"
            )

        except (KeyError, ValueError):

            raise HTTPException(
                status_code=502,
                detail="Respuesta de autenticacion de Copernicus no valida."
            )


# ============================================================
# 2. SOLICITUD DE NUBOSIDAD A SENTINEL HUB
# ============================================================

def request_cloud_data(
    west,
    south,
    east,
    north,
    width,
    height,
    days_back
):

    global _token, _token_expiry

    token = get_access_token()

    now = datetime.now(timezone.utc)

    date_to = now.strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    date_from = (
        now - timedelta(days=days_back)
    ).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    payload = {

        "input": {

            "bounds": {

                "properties": {
                    "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
                },

                "bbox": [
                    west,
                    south,
                    east,
                    north
                ]
            },

            "data": [

                {
                    "type": "sentinel-2-l2a",

                    "dataFilter": {

                        "timeRange": {
                            "from": date_from,
                            "to": date_to
                        },

                        "mosaickingOrder": "mostRecent",

                        "maxCloudCoverage": 100
                    }
                }
            ]
        },

        "output": {

            "width": width,
            "height": height,

            "responses": [

                {
                    "identifier": "default",

                    "format": {
                        "type": "image/tiff"
                    }
                }
            ]
        },

        "evalscript": CLOUD_EVALSCRIPT
    }

    try:

        response = requests.post(

            PROCESS_URL,

            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "image/tiff"
            },

            json=payload,

            timeout=120
        )

        # Renovar token si ha expirado
        if response.status_code == 401:

            with _token_lock:
                _token = None
                _token_expiry = 0

            token = get_access_token()

            response = requests.post(

                PROCESS_URL,

                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "image/tiff"
                },

                json=payload,

                timeout=120
            )

        if not response.ok:

            detail = response.text[:2000]

            raise HTTPException(
                status_code=502,
                detail=(
                    f"Sentinel Hub: "
                    f"{response.status_code}: {detail}"
                )
            )

        return response.content

    except requests.Timeout:

        raise HTTPException(
            status_code=504,
            detail="Timeout consultando Sentinel Hub."
        )

    except requests.RequestException as exc:

        raise HTTPException(
            status_code=502,
            detail=f"Error consultando Sentinel Hub: {str(exc)}"
        )


# ============================================================
# 3. ENDPOINT DE NUBOSIDAD
# ============================================================

@router.get("/grid")
def get_cloud_grid(

    west: float = Query(..., ge=-180, le=180),

    south: float = Query(..., ge=-90, le=90),

    east: float = Query(..., ge=-180, le=180),

    north: float = Query(..., ge=-90, le=90),

    width: int = Query(256, ge=2, le=1024),

    height: int = Query(256, ge=2, le=1024),

    days_back: int = Query(15, ge=1, le=60)

):

    """
    Devuelve una matriz Float32 de probabilidad de nubes.

    Entrada:
        EPSG:4326 / CRS84

    Salida:
        Float32 binario little-endian.

    Valores:
        0     = probabilidad minima de nube
        100   = probabilidad maxima de nube
        -9999 = NoData
    """
    print("\n========== CLOUD GRID ENDPOINT ==========")
    print(f"West: {west}")
    print(f"South: {south}")
    print(f"East: {east}")
    print(f"North: {north}")
    print(f"Width: {width}")
    print(f"Height: {height}")
    print(f"Days back: {days_back}")
    print("=========================================\n")

    # Validar limites geograficos
    if west >= east or south >= north:

        raise HTTPException(
            status_code=400,
            detail="Los limites geograficos no son validos."
        )

    # Consultar Sentinel Hub
    geotiff_data = request_cloud_data(

        west=west,
        south=south,
        east=east,
        north=north,

        width=width,
        height=height,

        days_back=days_back
    )

    # Leer GeoTIFF desde memoria
    try:

        with MemoryFile(geotiff_data) as memfile:

            with memfile.open() as src:

                if src.count < 1:

                    raise HTTPException(
                        status_code=502,
                        detail="El GeoTIFF no contiene bandas."
                    )

                data = src.read(1)

                if data.shape != (height, width):

                    raise HTTPException(
                        status_code=502,
                        detail="Dimensiones inesperadas en el raster."
                    )

                # Convertir a Float32 little-endian
                grid = np.asarray(
                    data,
                    dtype="<f4"
                ).copy()

                # Detectar NoData explicito del Evalscript
                grid[data == NODATA] = NODATA

                # Detectar NoData del GeoTIFF
                if src.nodata is not None:

                    grid[data == src.nodata] = NODATA

                # Eliminar NaN e infinitos
                grid[
                    ~np.isfinite(grid)
                ] = NODATA

                # Limitar valores validos a 0-100
                valid = grid != NODATA

                grid[valid] = np.clip(
                    grid[valid],
                    0,
                    100
                )

    except HTTPException:
        raise

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail=f"Error leyendo GeoTIFF de nubes: {str(exc)}"
        )

    # Respuesta binaria
    return Response(

        content=grid.tobytes(order="C"),

        media_type="application/octet-stream",

        headers={

            "X-Grid-Width": str(width),

            "X-Grid-Height": str(height),

            "X-NoData": str(NODATA),

            "X-Dtype": "float32",

            "X-Byte-Order": "little-endian",

            "X-Cloud-Units": "percent",

            "X-Cloud-Source": "Sentinel-2-L2A-CLD"
        }
    )
