WITH mosaic AS (
    SELECT ST_Union(rast) AS rast
    FROM public.mapa_raster
    WHERE ST_ConvexHull(rast) && ST_MakeEnvelope(
        %(min_lon)s, %(min_lat)s, %(max_lon)s, %(max_lat)s, 4326
    )
),
grid AS (
    SELECT
        row_idx,
        col_idx,
        %(min_lon)s + (col_idx + 0.5) * (%(max_lon)s - %(min_lon)s) / %(width)s  AS lon,
        %(max_lat)s - (row_idx + 0.5) * (%(max_lat)s - %(min_lat)s) / %(height)s AS lat
    FROM generate_series(0, %(height)s - 1) AS row_idx,
         generate_series(0, %(width)s - 1)  AS col_idx
)
SELECT
    g.row_idx,
    g.col_idx,
    ST_Value(m.rast, 1, ST_SetSRID(ST_MakePoint(g.lon, g.lat), 4326), true) AS elevation
FROM mosaic m
CROSS JOIN grid g
ORDER BY g.row_idx, g.col_idx;