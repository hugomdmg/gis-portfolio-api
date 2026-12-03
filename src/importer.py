import os
import subprocess
import tempfile
from pathlib import Path

from fastapi import HTTPException


def run(cmd, env, stdout=subprocess.PIPE):
    try:
        r = subprocess.run(cmd, stdout=stdout, stderr=subprocess.PIPE, text=True, env=env)
    except FileNotFoundError as e:
        raise HTTPException(500, f"No se encuentra una herramienta necesaria: {e}")
    if r.returncode:
        raise HTTPException(500, {"message": f"Error ejecutando {cmd[0]}", "stderr": r.stderr})


def import_raster(raster_path, table, db, cleanup_sql):
    env = {**os.environ, "PGPASSWORD": str(db["password"])}
    psql = ["psql", "-v", "ON_ERROR_STOP=1", "-h", db["host"], "-p", str(db["port"]),
            "-U", db["user"], "-d", db["database"]]
    with tempfile.TemporaryDirectory() as tmp:
        tif, dump = Path(tmp) / "filtered.tif", Path(tmp) / "import.sql"
        # 1. Valores 0 -> NoData
        run(["gdal_translate", "-a_nodata", "0", "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE",
             str(raster_path), str(tif)], env)
        # 2. Generar SQL con raster2pgsql (directo a disco)
        with open(dump, "w") as f:
            run(["raster2pgsql", "-c", "-s", "4326", "-I", "-C", "-M", "-F", "-t", "256x256",
                 str(tif), table], env, stdout=f)
        # 3. Importar + borrar teselas NoData + ANALYZE
        run(psql + ["-f", str(dump), "-f", str(cleanup_sql)], env)