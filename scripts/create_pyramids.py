from osgeo import gdal
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox

# Seleccionar GeoTIFF
archivo, _ = QFileDialog.getOpenFileName(
    None,
    "Selecciona world_global.tif",
    "",
    "GeoTIFF (*.tif *.tiff)"
)

if not archivo:
    print("Operación cancelada.")
else:
    print("Abriendo archivo...")

    ds = gdal.Open(archivo, gdal.GA_Update)

    if ds is None:
        QMessageBox.critical(
            None, "Error", "No se pudo abrir el GeoTIFF."
        )
    else:
        print("Creando pirámides. Este proceso puede tardar...")

        resultado = ds.BuildOverviews(
            "AVERAGE",
            [2, 4, 8, 16, 32, 64]
        )

        ds = None

        if resultado == 0:
            QMessageBox.information(
                None,
                "Finalizado",
                "¡Pirámides creadas correctamente!"
            )
            print("Proceso terminado correctamente.")
        else:
            QMessageBox.critical(
                None,
                "Error",
                "No se pudieron crear las pirámides."
            )