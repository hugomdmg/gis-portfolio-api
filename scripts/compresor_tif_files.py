
import os
from osgeo import gdal
from qgis.PyQt.QtWidgets import (
    QFileDialog, QProgressDialog, QMessageBox
)
from qgis.PyQt.QtCore import Qt

# 1. Seleccionar archivos TIFF
archivos, _ = QFileDialog.getOpenFileNames(
    None,
    "Seleccionar TIFF para comprimir",
    "",
    "Archivos TIFF (*.tif *.tiff)"
)

if not archivos:
    print("No se han seleccionado archivos.")

else:

    # 2. Seleccionar carpeta de destino
    carpeta_salida = QFileDialog.getExistingDirectory(
        None,
        "Seleccionar carpeta de destino"
    )

    if carpeta_salida:

        total = len(archivos)

        progreso = QProgressDialog(
            "Comprimiendo archivos TIFF...",
            "Cancelar",
            0,
            total
        )

        progreso.setWindowTitle("Compresión de TIFF")
        progreso.setWindowModality(Qt.WindowModal)
        progreso.show()

        espacio_original = 0
        espacio_final = 0
        errores = []
        procesados = 0

        for i, entrada in enumerate(archivos):

            if progreso.wasCanceled():
                break

            nombre = os.path.basename(entrada)

            salida = os.path.join(
                carpeta_salida,
                os.path.splitext(nombre)[0] + "_comprimido.tif"
            )

            progreso.setLabelText(
                f"Procesando {i+1}/{total}:\n{nombre}"
            )
            progreso.setValue(i)

            try:
                espacio_original += os.path.getsize(entrada)

                ds = gdal.Open(entrada)

                if ds is None:
                    raise Exception("No se pudo abrir el TIFF")

                # Detectar automáticamente el tipo de dato
                tipo = ds.GetRasterBand(1).DataType

                # Elegir predictor según el tipo de dato
                if tipo in (
                    gdal.GDT_Float32,
                    gdal.GDT_Float64
                ):
                    predictor = "3"
                else:
                    predictor = "2"

                # Comprimir sin pérdida de información
                resultado = gdal.Translate(
                    salida,
                    ds,
                    creationOptions=[
                        "COMPRESS=ZSTD",
                        f"PREDICTOR={predictor}",
                        "TILED=YES",
                        "BIGTIFF=YES"
                    ]
                )

                ds = None

                if resultado is None:
                    raise Exception("GDAL no pudo generar el archivo")

                resultado = None

                espacio_final += os.path.getsize(salida)
                procesados += 1

                print(
                    f"Correcto: {nombre} | Predictor: {predictor}"
                )

            except Exception as e:
                errores.append(f"{nombre}: {e}")

            progreso.setValue(i + 1)

        progreso.close()

        # 3. Informe final
        ahorro = espacio_original - espacio_final

        mensaje = (
            f"Archivos seleccionados: {total}\n"
            f"Archivos procesados: {procesados}\n"
            f"Errores: {len(errores)}\n\n"
            f"Espacio original procesado: "
            f"{espacio_original / 1024**3:.2f} GB\n"
            f"Espacio comprimido: "
            f"{espacio_final / 1024**3:.2f} GB\n"
            f"Espacio ahorrado: "
            f"{ahorro / 1024**3:.2f} GB"
        )

        if errores:
            mensaje += "\n\nErrores:\n" + "\n".join(errores)

        QMessageBox.information(
            None,
            "Resultado de la compresión",
            mensaje
        )

        print(mensaje)
