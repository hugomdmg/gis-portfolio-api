import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from fastapi import HTTPException

NODATA = -32768

LOD_CONFIG = {
    1: {"tile_size": 10, "resolution": 30},
    2: {"tile_size": 2, "resolution": 24}
}

def run(cmd, env, stdout=subprocess.PIPE):
    try:
        result = subprocess.run(cmd, stdout=stdout, stderr=subprocess.PIPE, text=True, env=env)
        if result.returncode:
            raise HTTPException(500, {"message": f"Error ejecutando {cmd[0]}", "stderr": result.stderr})
    except FileNotFoundError as e:
        raise HTTPException(500, f"Herramienta no encontrada: {e}")


def generate_terrain_tiles(raster_path, output_dir):
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling

    # El resto de tu función queda igual
    output_dir = Path(output_dir)
    for level, cfg in LOD_CONFIG.items():
        folder = output_dir / f"lod{level}"
        folder.mkdir(parents=True, exist_ok=True)
        for f in folder.glob("*.bin"): f.unlink()

    with rasterio.open(raster_path) as src:
        if not src.crs or src.crs.to_epsg() != 4326:
            raise ValueError(f"CRS inválido: {src.crs}")

        for level, cfg in LOD_CONFIG.items():
            size, res = cfg["tile_size"], cfg["resolution"]
            for y in range(120 // size):
                for x in range(360 // size):
                    lon, lat = -180 + x * size, -60 + y * size
                    transform = from_origin(lon, lat + size, size / res, size / res)
                    data = np.full((res, res), NODATA, dtype=np.float32)
                    reproject(source=rasterio.band(src, 1), destination=data, src_transform=src.transform,
                        src_crs=src.crs, src_nodata=0, dst_transform=transform, dst_crs="EPSG:4326",
                        dst_nodata=NODATA, resampling=Resampling.bilinear, init_dest_nodata=True)
                    valid = np.isfinite(data) & (data != NODATA)
                    tile = np.full((res, res), NODATA, dtype=np.int16)
                    tile[valid] = np.clip(np.rint(data[valid]), -32767, 32767).astype(np.int16)
                    tile.astype("<i2").tofile(output_dir / f"lod{level}" / f"{x}_{y}.bin")

    metadata = {"crs": "EPSG:4326", "dtype": "int16", "byte_order": "little",
        "nodata": NODATA, "layout": "row-major", "row_order": "north-to-south",
        "column_order": "west-to-east", "levels": {
            str(l): {"tile_size_degrees": c["tile_size"], "width": c["resolution"],
                "height": c["resolution"], "max_x": 360 // c["tile_size"],
                "max_y": 120 // c["tile_size"], "directory": f"lod{l}"}
            for l, c in LOD_CONFIG.items()}}
    (output_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def import_raster(raster_path, table, db, cleanup_sql):
    raster_path, cleanup_sql = Path(raster_path), Path(cleanup_sql)
    if not raster_path.exists(): raise HTTPException(404, f"No existe el raster: {raster_path}")
    if not cleanup_sql.exists(): raise HTTPException(500, f"No existe el SQL: {cleanup_sql}")

    env = {**os.environ, "PGPASSWORD": str(db["password"])}
    psql = ["psql", "-v", "ON_ERROR_STOP=1", "-h", db["host"], "-p", str(db["port"]),
            "-U", db["user"], "-d", db["database"]]

    with tempfile.TemporaryDirectory() as tmp:
        filtered, dump = Path(tmp) / "filtered.tif", Path(tmp) / "import.sql"
        run(["gdal_translate", "-a_nodata", "0", "-co", "TILED=YES",
            "-co", "COMPRESS=DEFLATE", str(raster_path), str(filtered)], env)
        with open(dump, "w") as f:
            run(["raster2pgsql", "-c", "-s", "4326", "-I", "-C", "-M", "-F",
                "-t", "256x256", str(filtered), table], env, stdout=f)
        run(psql + ["-f", str(dump), "-f", str(cleanup_sql)], env)
        terrain_dir = raster_path.parent / "terrain"
        try: generate_terrain_tiles(raster_path, terrain_dir)
        except Exception as e: raise HTTPException(500, f"Error generando teselas: {e}")

    return {"message": "Raster importado y teselas generadas correctamente",
            "terrain_directory": str(terrain_dir), "levels": list(LOD_CONFIG)}
