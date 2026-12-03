
WITH grid AS (
    SELECT
        row_idx,
        col_idx,
        %(min_lon)s + (col_idx + 0.5) *
        (%(max_lon)s - %(min_lon)s) / %(width)s AS lon,
        %(max_lat)s - (row_idx + 0.5) *
        (%(max_lat)s - %(min_lat)s) / %(height)s AS lat
    FROM generate_series(0, %(height)s - 1) AS row_idx
    CROSS JOIN generate_series(0, %(width)s - 1) AS col_idx
),
pts AS (
    SELECT
        row_idx,
        col_idx,
        ST_SetSRID(ST_MakePoint(lon, lat), 4326) AS geom
    FROM grid
)
SELECT
    p.row_idx,
    p.col_idx,
    ROUND(v.elevation)::int AS elevation
FROM pts p
LEFT JOIN LATERAL (
    SELECT ST_Value(r.rast, 1, p.geom, true) AS elevation
    FROM public.mapa_raster r
    WHERE ST_ConvexHull(r.rast) && p.geom
    LIMIT 1
) v ON TRUE
ORDER BY p.row_idx, p.col_idx;
