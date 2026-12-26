from osgeo import gdal
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox
import os

# 1. Seleccionar el archivo VRT
vrt, _ = QFileDialog.getOpenFileName(
    None,
    "Selecciona el archivo VRT",
    "",
    "Archivos VRT (*.vrt)"
)

if not vrt:
    print("Operación cancelada.")
else:

    # 2. Seleccionar la carpeta de destino
    carpeta = QFileDialog.getExistingDirectory(
        None,
        "Selecciona la carpeta de destino"
    )

    if not carpeta:
        print("Operación cancelada.")
    else:

        # 3. Nombre del archivo de salida
        salida = os.path.join(carpeta, "world_global.tif")

        if os.path.exists(salida):
            respuesta = QMessageBox.question(
                None,
                "Archivo existente",
                "world_global.tif ya existe. ¿Quieres sustituirlo?"
            )

            if respuesta != QMessageBox.Yes:
                salida = None

        # 4. Crear el GeoTIFF
        if salida:
            print("Iniciando creación de world_global.tif...")

            opciones = gdal.TranslateOptions(
                format="GTiff",
                creationOptions=[
                    "TILED=YES",
                    "COMPRESS=ZSTD",
                    "PREDICTOR=2",
                    "BIGTIFF=YES",
                    "NUM_THREADS=2"
                ]
            )

            ds = gdal.Translate(
                salida,
                vrt,
                options=opciones
            )

            if ds:
                ds = None
                print("¡GeoTIFF global creado correctamente!")
                print(salida)
            else:
                print("Error durante la creación.")