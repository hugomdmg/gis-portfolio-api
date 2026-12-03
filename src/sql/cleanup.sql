DELETE FROM public.mapa_raster WHERE ST_BandIsNoData(rast, 1, TRUE);
ANALYZE public.mapa_raster;