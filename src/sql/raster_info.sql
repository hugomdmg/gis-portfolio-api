SELECT
    COUNT(*) AS total_tiles,
    COUNT(DISTINCT ST_SRID(rast)) AS srid_count,
    MIN(ST_SRID(rast)) AS min_srid,
    MAX(ST_SRID(rast)) AS max_srid,
    SUM(ST_Width(rast) * ST_Height(rast)) AS total_pixels,
    MIN(ST_UpperLeftX(rast)) AS min_lon,
    MAX(ST_UpperLeftX(rast) + ST_Width(rast) * ST_ScaleX(rast)) AS max_lon,
    MIN(ST_UpperLeftY(rast) + ST_Height(rast) * ST_ScaleY(rast)) AS min_lat,
    MAX(ST_UpperLeftY(rast)) AS max_lat,
    MIN(ST_ScaleX(rast)) AS pixel_size_x,
    MIN(ST_ScaleY(rast)) AS pixel_size_y,
    MIN(stats.min) AS min_elevation,
    MAX(stats.max) AS max_elevation,
    SUM(stats.sum) / NULLIF(SUM(stats.count), 0) AS mean_elevation,
    SUM(stats.count) AS valid_pixels
FROM public.mapa_raster r
CROSS JOIN LATERAL (
    SELECT (ST_SummaryStats(r.rast, 1, true)).*
) AS stats;