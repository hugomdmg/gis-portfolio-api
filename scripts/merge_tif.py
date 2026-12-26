
from osgeo import gdal
from qgis.PyQt.QtWidgets import (
    QFileDialog, QMessageBox, QProgressDialog
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QApplication
import os

gdal.UseExceptions()

# 1. Seleccionar archivos
archivos, _ = QFileDialog.getOpenFileNames(
    None,
    "Selecciona los GeoTIFF",
    "",
    "GeoTIFF (*.tif *.tiff)"
)

if not archivos:
    print("No se seleccionaron archivos.")
else:

    # 2. Seleccionar carpeta de salida
    carpeta = QFileDialog.getExistingDirectory(
        None, "Selecciona la carpeta de salida"
    )

    if carpeta:

        salida = os.path.join(carpeta, "world.vrt")

        # 3. Comprobar archivos
        print("Comprobando archivos...")

        referencia = None
        errores = []

        for archivo in archivos:
            ds = gdal.Open(archivo)

            if ds is None:
                errores.append(f"No se puede abrir: {archivo}")
                continue

            info = {
                "crs": ds.GetProjection(),
                "tipo": ds.GetRasterBand(1).DataType,
                "xres": ds.GetGeoTransform()[1],
                "yres": ds.GetGeoTransform()[5]
            }

            if referencia is None:
                referencia = info
            else:
                if info["crs"] != referencia["crs"]:
                    errores.append(
                        f"CRS diferente: {os.path.basename(archivo)}"
                    )

                if info["tipo"] != referencia["tipo"]:
                    errores.append(
                        f"Tipo de dato diferente: {os.path.basename(archivo)}"
                    )

                if (info["xres"] != referencia["xres"] or
                    info["yres"] != referencia["yres"]):
                    errores.append(
                        f"Resolución diferente: {os.path.basename(archivo)}"
                    )

            ds = None

        if errores:
            QMessageBox.warning(
                None,
                "Problemas encontrados",
                "\n".join(errores)
            )
        else:

            # 4. Crear VRT
            progreso = QProgressDialog(
                "Construyendo mosaico virtual...",
                "Cancelar",
                0,
                100
            )
            progreso.setWindowModality(Qt.WindowModal)
            progreso.show()

            def callback(pct, msg, data):
                progreso.setValue(int(pct * 100))
                QApplication.processEvents()
                return 0 if progreso.wasCanceled() else 1

            try:
                vrt = gdal.BuildVRT(
                    salida,
                    archivos,
                    callback=callback
                )

                if vrt is None:
                    raise Exception("No se pudo crear el VRT.")

                vrt.FlushCache()
                vrt = None

                progreso.setValue(100)

                QMessageBox.information(
                    None,
                    "Proceso terminado",
                    f"Mosaico creado correctamente:\n{salida}"
                )

                print("VRT creado:", salida)

            except Exception as e:
                if os.path.exists(salida):
                    os.remove(salida)

                QMessageBox.critical(
                    None, "Error", str(e)
                )
