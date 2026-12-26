
from osgeo import gdal
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox

# Seleccionar COG original
input_path, _ = QFileDialog.getOpenFileName(
    None,
    "Seleccionar COG original",
    "",
    "GeoTIFF (*.tif *.tiff)"
)

if not input_path:
    print("Operación cancelada.")
else:

    # Seleccionar destino
    output_path, _ = QFileDialog.getSaveFileName(
        None,
        "Guardar COG con CRS asignado",
        input_path.replace(".tif", "_EPSG4326.tif"),
        "GeoTIFF (*.tif)"
    )

    if not output_path:
        print("Operación cancelada.")
    else:

        # Abrir original en modo lectura
        src = gdal.Open(input_path, gdal.GA_ReadOnly)

        if src is None:
            raise Exception("No se pudo abrir el archivo original.")

        # Crear nuevo COG asignando EPSG:4326
        options = gdal.TranslateOptions(
            format="COG",
            outputSRS="EPSG:4326",
            creationOptions=[
                "COMPRESS=ZSTD",
                "PREDICTOR=YES",
                "BLOCKSIZE=512",
                "BIGTIFF=IF_SAFER",
                "NUM_THREADS=2",
                "OVERVIEWS=FORCE_USE_EXISTING"
            ],
            callback=gdal.TermProgress
        )

        result = gdal.Translate(
            output_path,
            src,
            options=options
        )

        src = None

        if result is None:
            raise Exception("Error creando el nuevo COG.")

        result = None

        QMessageBox.information(
            None,
            "Proceso terminado",
            "Nuevo COG creado correctamente:\n\n" + output_path
        )

        print("Archivo creado:", output_path)
