from osgeo import gdal
from qgis.PyQt.QtWidgets import (
    QFileDialog, QMessageBox, QProgressDialog, QApplication
)
from qgis.PyQt.QtCore import Qt
import os

# Comprobar que GDAL dispone del controlador COG
if gdal.GetDriverByName("COG") is None:
    raise Exception("Tu instalación de GDAL no dispone del controlador COG.")

# Seleccionar TIFF original
entrada, _ = QFileDialog.getOpenFileName(
    None,
    "Selecciona world_global.tif",
    "",
    "GeoTIFF (*.tif *.tiff)"
)

if entrada:

    # Seleccionar carpeta de destino
    carpeta = QFileDialog.getExistingDirectory(
        None,
        "Selecciona dónde guardar el COG"
    )

    if carpeta:

        salida = os.path.join(carpeta, "world_global_cog.tif")

        if os.path.exists(salida):
            respuesta = QMessageBox.question(
                None,
                "Archivo existente",
                "world_global_cog.tif ya existe. ¿Quieres sustituirlo?"
            )
            if respuesta != QMessageBox.Yes:
                salida = None

        if salida:

            progreso = QProgressDialog(
                "Convirtiendo a COG...",
                "",
                0,
                100
            )
            progreso.setWindowTitle("Creando GeoTIFF optimizado")
            progreso.setCancelButton(None)
            progreso.setWindowModality(Qt.WindowModal)
            progreso.setMinimumDuration(0)
            progreso.show()

            def actualizar(pct, mensaje, datos):
                progreso.setValue(int(pct * 100))
                QApplication.processEvents()
                return 1

            print("Iniciando conversión a COG...")

            opciones = gdal.TranslateOptions(
                format="COG",
                creationOptions=[
                    "COMPRESS=ZSTD",
                    "PREDICTOR=YES",
                    "BLOCKSIZE=512",
                    "BIGTIFF=IF_SAFER",
                    "NUM_THREADS=2",
                    "OVERVIEWS=FORCE_USE_EXISTING"
                ]
            )

            try:
                ds = gdal.Translate(
                    salida,
                    entrada,
                    options=opciones,
                    callback=actualizar
                )

                ds = None
                progreso.close()

                if os.path.exists(salida):
                    QMessageBox.information(
                        None,
                        "Proceso terminado",
                        "¡COG creado correctamente!\n\n" + salida
                    )
                    print("COG creado:", salida)
                else:
                    print("No se ha generado el archivo.")

            except Exception as e:
                progreso.close()
                QMessageBox.critical(
                    None,
                    "Error de conversión",
                    str(e)
                )
                print("Error:", e)